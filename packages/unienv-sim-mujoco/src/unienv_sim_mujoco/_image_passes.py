"""Metric depth, semantic segmentation and geometric camera-space normals."""

import numpy as np

from .model import mj


def classic_geometry(renderer, outputs, model, labels):
    """Read both geometric buffers from a single ID-color draw.

    Cache namespace wrappers once: ``scene.geoms`` constructs all maxgeom
    wrappers on each access (10,000 in a typical scene), which dominated the
    public Renderer's segmentation time even on a fast GPU.
    """
    scene = renderer.scene
    flags = scene.flags.copy()
    rect, context, geoms = renderer.rect, renderer.context, renderer.geoms
    color = np.empty((rect.height, rect.width, 3), np.uint8) if "seg" in outputs else None
    depth = np.empty((rect.height, rect.width), np.float32) if "depth" in outputs else None
    # Disabling GL_MULTISAMPLE alone doesn't stop per-sample depth tests
    # where surfaces intersect. Resolving blends their encoded IDs. Draw
    # directly into MuJoCo's single-sample resolve target instead, then
    # restore the multisample buffer for RGB and debug draws.
    samples, fbo = context.offSamples, context.offFBO
    try:
        if samples:
            context.offSamples, context.offFBO = 0, context.offFBO_r
            mj.mjr_setBuffer(mj.mjtFramebuffer.mjFB_OFFSCREEN, context)
        scene.flags[mj.mjtRndFlag.mjRND_SEGMENT] = True
        scene.flags[mj.mjtRndFlag.mjRND_IDCOLOR] = True
        mj.mjr_render(rect, scene, context)
        mj.mjr_readPixels(color, depth, rect, context)
    finally:
        scene.flags[:] = flags
        if samples:
            context.offSamples, context.offFBO = samples, fbo
            mj.mjr_setBuffer(mj.mjtFramebuffer.mjFB_OFFSCREEN, context)
    result = {}
    if depth is not None:
        n = np.float32(model.vis.map.znear * model.stat.extent)
        z = np.float32(model.vis.map.zfar * model.stat.extent)
        # Use the same float32 projection coefficients as the classic renderer.
        c0 = np.float32(.5) * ((z + n) / (z - n)) - np.float32(.5)
        d0 = z * n / (z - n)
        metric = (d0 / (depth.astype(np.float64) + c0)).astype(np.float32)
        metric[depth == 0] = np.inf
        result["depth"] = metric[::-1]
    if color is not None:
        palette = np.zeros(scene.ngeom + 1, np.int32)
        for geom in geoms[:scene.ngeom]:
            if geom.segid < 0:
                continue
            if geom.objtype == int(mj.mjtObj.mjOBJ_GEOM):
                palette[geom.segid + 1] = labels[geom.objid]
            elif geom.objtype == int(mj.mjtObj.mjOBJ_FLEX):
                palette[geom.segid + 1] = labels[model.ngeom + geom.objid]
        px = color.astype(np.int32)
        seg = palette[px[..., 0] | px[..., 1] << 8 | px[..., 2] << 16]
        result["seg"] = seg[::-1]
    return result


def normals_from_depth(depth, camera, segmentation=None):
    """Approximate unit surface normals in OpenCV axes, facing the camera.

    Use the nearer-depth neighbor per axis to avoid crossing silhouettes;
    mask changes of entity/link label and depth discontinuities. Unobservable
    derivatives (background, grazing/discontinuous edges) are NaN.
    """
    h, w = depth.shape
    if min(h, w) < 2:
        return np.full((h, w, 3), np.nan, np.float32)
    k = camera.intrinsics
    x = (np.arange(w, dtype=np.float32) - k.cx) / k.fx
    y = ((np.arange(h, dtype=np.float32) - k.cy) / k.fy)[:, None]
    valid = np.isfinite(depth) & (depth > 0)
    z = np.where(valid, depth, 0.)
    tolerance = np.maximum(z * (6 / min(k.fx, k.fy)), 1e-4)

    def slope(axis, focal):
        image = np.moveaxis(z, axis, 0)
        live = np.moveaxis(valid, axis, 0)
        tol = np.moveaxis(tolerance, axis, 0)
        dz = image[1:] - image[:-1]
        edge = np.abs(dz)
        pair = live[1:] & live[:-1] & (edge <= np.minimum(tol[1:], tol[:-1]))
        if segmentation is not None:
            seg = np.moveaxis(segmentation, axis, 0)
            pair &= seg[1:] == seg[:-1]
        prev, nxt = np.full_like(image, np.inf), np.full_like(image, np.inf)
        prev[1:] = nxt[:-1] = np.where(pair, edge, np.inf)
        use_prev = prev <= nxt
        deriv, neighbor = np.empty_like(image), np.empty_like(image)
        deriv[0], deriv[-1] = dz[0], dz[-1]
        neighbor[0], neighbor[-1] = image[1], image[-2]
        deriv[1:-1] = np.where(use_prev[1:-1], dz[:-1], dz[1:])
        neighbor[1:-1] = np.where(use_prev[1:-1], image[:-2], image[2:])
        live = np.isfinite(np.minimum(prev, nxt))
        np.divide(deriv * focal, neighbor, out=deriv, where=live)
        deriv[~live] = np.nan
        return np.moveaxis(deriv, 0, axis)

    # dP/du = (z_neighbor/fx, 0, 0) + (x, y, 1) dz/du, and similarly
    # for v. Divide each by its positive first term before the cross product.
    # This avoids materializing 3D positions and two vector image stencils.
    sx, sy = slope(1, k.fx), slope(0, k.fy)
    nz = -1 - x * sx - y * sy
    length = np.sqrt(sx * sx + sy * sy + nz * nz)
    out = np.empty((h, w, 3), np.float32)
    np.divide(sx, length, out=out[..., 0])
    np.divide(sy, length, out=out[..., 1])
    np.divide(nz, length, out=out[..., 2])
    return out
