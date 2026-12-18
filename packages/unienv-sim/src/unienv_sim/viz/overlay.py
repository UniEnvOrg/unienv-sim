"""Project and rasterize debug triangles against optical-axis scene depth (OpenCV camera frame)."""

from __future__ import annotations

import os
from functools import lru_cache

import numpy as np
from unienv_interface.backends import get_backend_from_tensor

from ..state.kinematics import rotate
from ._geometry import surfaces
from ..state.arrays import to_numpy


def _clip(poly, z, near):
    result = []
    for a, b in zip(poly, np.roll(poly, -1, axis=0)):
        a_inside = (a[2] >= z) if near else (a[2] <= z)
        b_inside = (b[2] >= z) if near else (b[2] <= z)
        if a_inside:
            result.append(a)
        if a_inside != b_inside:
            cut = a + (b - a) * ((z - a[2]) / (b[2] - a[2]))
            cut[2] = z
            result.append(cut)
    return np.asarray(result)


_MAX_CACHED_GLYPHS = 128


@lru_cache(maxsize=_MAX_CACHED_GLYPHS)
def _glyphs(text):
    """Rasterize to coverage runs; triangulate rectangles with the same coverage."""
    from PIL import Image, ImageDraw, ImageFont

    font = ImageFont.load_default()
    left, top, right, bottom = ImageDraw.Draw(Image.new("L", (1, 1))).multiline_textbbox((0, 0), text, font=font)
    bitmap = Image.new("L", (max(1, right - left), max(1, bottom - top)))
    ImageDraw.Draw(bitmap).text((-left, -top), text, font=font, fill=255)
    width, height = bitmap.size
    triangles, coverage = [], []
    for y, row in enumerate(np.asarray(bitmap)):
        changes = np.flatnonzero(np.diff(np.pad(row, 1)))
        for x0, x1 in zip(changes, changes[1:]):
            if row[x0] == 0:
                continue
            opacity = row[x0] / 255
            x0, x1 = x0 - width // 2 - .5, x1 - width // 2 - .5
            y0 = y - height // 2 - .5
            a, b, c, d = (x0, y0), (x1, y0), (x1, y0 + 1), (x0, y0 + 1)
            triangles.extend(((a, b, c), (a, c, d)))
            coverage.extend([opacity] * 2)
    return np.asarray(triangles).reshape(-1, 3, 2), np.asarray(coverage)


def _project(camera, poses, primitives, env_ids):
    """Batch env transforms/projection; only triangles crossing a clip plane need clipping."""
    from unienv_interface.backends import NumpyComputeBackend

    w, h = camera.resolution
    k = camera.intrinsics
    scale, offset = np.array([k.fx, k.fy]), np.array([k.cx, k.cy])
    pos = poses[:, None, None, :3]
    quat = poses[:, 3:] * np.array([1, -1, -1, -1])
    all_tris, all_colors, all_rows = [], [], []

    def store(tris, rgba, rows):
        if len(tris):
            all_tris.append(tris)
            all_colors.append(np.broadcast_to(rgba, (len(tris), 4)))
            all_rows.append(rows)

    def pinhole(tris):
        tris[..., 2] = 1 / tris[..., 2]
        tris[..., :2] = tris[..., :2] * tris[..., 2:] * scale + offset
        return tris

    for p in primitives:
        if not p.color[3]:
            continue
        wanted = np.intersect1d(env_ids, tuple(p.env_rows), assume_unique=True)
        if not len(wanted):
            continue
        rows = np.searchsorted(env_ids, wanted)
        packed = [p.env_rows[i] for i in wanted] if p.batched else ()
        data = {key: value[packed] if key in p.batched else value[None] if isinstance(value, np.ndarray) else value
                for key, value in p.data.items()}
        if not p.batched and len(rows) > 1:
            # Most fixed cameras have identical sampled poses in all envs. Project
            # unbatched drawings once for each distinct pose in that camera batch.
            _, unique, inverse = np.unique(poses[rows], axis=0, return_index=True, return_inverse=True)
            project_rows = rows[unique]
            counts = np.bincount(inverse)
            starts = np.cumsum(counts) - counts
            ordered_rows = rows[np.argsort(inverse, kind="stable")]
        else:
            project_rows = rows
            counts = starts = ordered_rows = None

        def store_projected(tris, rgba, local_rows):
            if counts is None or len(project_rows) == len(rows):
                store(tris, rgba, project_rows[local_rows])
            elif len(tris):
                reps = counts[local_rows]
                take = np.repeat(np.arange(len(tris)), reps)
                offset = np.arange(len(take)) - np.repeat(np.cumsum(reps) - reps, reps)
                submit_rows = ordered_rows[np.repeat(starts[local_rows], reps) + offset]
                store(tris[take], rgba if np.ndim(rgba) == 1 else rgba[take], submit_rows)
        if p.kind == "text":
            glyphs, coverage = _glyphs(data["text"])
            point = rotate(quat[project_rows], data["position"] - poses[project_rows, :3], NumpyComputeBackend)
            keep = np.isfinite(point).all(1) & (point[:, 2] >= camera.near) & (point[:, 2] <= camera.far)
            point = pinhole(point[keep])
            tris = np.empty((len(point), len(glyphs), 3, 3))
            tris[..., :2] = np.floor(point[:, None, None, :2] + .5) + glyphs
            tris[..., 2] = point[:, None, None, 2]
            rgba = np.tile(p.color, (len(point) * len(glyphs), 1))
            rgba[:, 3] *= np.tile(coverage, len(point))
            store_projected(tris.reshape(-1, 3, 3), rgba, np.repeat(np.flatnonzero(keep), len(glyphs)))
            continue
        for tris, rgba in surfaces(p.kind, data, p.color):
            tris = rotate(quat[project_rows, None, None], tris - pos[project_rows], NumpyComputeBackend)
            tri_rows = np.repeat(np.arange(len(project_rows)), tris.shape[1])
            tris = tris.reshape(-1, 3, 3)
            z = tris[..., 2]
            valid = np.isfinite(tris).all(axis=(1, 2)) & (z >= camera.near).any(1) & (z <= camera.far).any(1)
            inside = ((z >= camera.near) & (z <= camera.far)).all(1)
            store_projected(pinhole(tris[valid & inside]), rgba, tri_rows[valid & inside])
            clipped, clip_rows = [], []
            for row, tri in zip(tri_rows[valid & ~inside], tris[valid & ~inside]):
                poly = _clip(_clip(tri, camera.near, True), camera.far, False)
                clipped.extend(poly[[0, i - 1, i]] for i in range(2, len(poly)))
                clip_rows.extend([row] * max(0, len(poly) - 2))
            if clipped:
                store_projected(pinhole(np.asarray(clipped)), rgba, np.asarray(clip_rows))
    if not all_tris:
        return (np.empty((0, 3, 3), np.float32), np.empty((0, 4), np.float32),
                np.empty((0, 4), np.int32), np.empty(0, np.int32))
    tris = np.concatenate(all_tris).astype(np.float32)
    lo = np.maximum(np.ceil(tris[..., :2].min(1) - .25), [0, 0])
    hi = np.minimum(np.floor(tris[..., :2].max(1) + .25), [w - 1, h - 1])
    visible = (lo <= hi).all(1) & np.isfinite(tris).all(axis=(1, 2))
    bounds = np.concatenate((lo[visible], hi[visible]), axis=1).astype(np.int32)
    return tris[visible], np.concatenate(all_colors).astype(np.float32)[visible], bounds, np.concatenate(all_rows)[visible]


def _cpu(rgb, depth, projected):
    tris, colors, bounds, rows = projected
    total = np.zeros(rgb.shape, dtype=np.uint16)
    prepared = []
    _, height, width, _ = rgb.shape
    grid_x = np.arange(width, dtype=np.float32)[None, :]
    grid_y = np.arange(height, dtype=np.float32)[:, None]
    # Keep one set of pixel axes rather than allocating a grid per triangle.
    # Prepare constant terms once, but keep the same operation order and
    # float32 precision along edges as the per-sample implementation.
    for (a, b, c), color, (x0, y0, x1, y1), env in zip(tris, colors, bounds, rows):
        ab, ac = b - a, c - a
        det = ab[0] * ac[1] - ab[1] * ac[0]
        if det == 0:
            continue
        region = np.s_[env, y0:y1 + 1, x0:x1 + 1]
        _, ys, xs = region
        prepared.append((a, ab, ac, det, grid_x[:, xs], grid_y[ys], region, 1 - color[3], color[:3] * (255 * color[3])))
    with np.errstate(divide="ignore", invalid="ignore"):
        for dx, dy in ((-.25, -.25), (.25, -.25), (-.25, .25), (.25, .25)):
            image = rgb.copy()
            nearest = depth.copy()
            for a, ab, ac, det, px, py, region, transparency, foreground in prepared:
                x, y = px + dx - a[0], py + dy - a[1]
                u = (x * ac[1] - y * ac[0]) / det
                v = (ab[0] * y - ab[1] * x) / det
                inside = (u >= 0) & (v >= 0) & (u + v <= 1)
                if not inside.any():
                    continue
                # Reciprocal z interpolates optical axis depth for slanted surfaces.
                z = 1 / (a[2] + u * ab[2] + v * ac[2])
                write = inside & (z < nearest[region])
                if not write.any():
                    continue
                nearest[region][write] = z[write]
                base = rgb[region][write].astype(np.float32)
                image[region][write] = np.floor(base * transparency + foreground + .5)
            total += image
    return ((total + 2) // 4).astype(np.uint8)


def _cuda_device(array):
    kind, index = getattr(array, "__dlpack_device__", lambda: (1, 0))()
    return f"cuda:{index}" if kind == 2 else None


@lru_cache(maxsize=1)
def _cpu_rasterizer():
    try:
        from ._warp import rasterize
    except (ImportError, OSError):  # Optional installation, NumPy is always available.
        return None
    return rasterize


def composite(camera, poses, rgb, depth, primitives, env_ids, *, device=None):
    """Return a new RGB image batch. Depth is metres along +z (+inf for background).

    Poses and images are packed in ``env_ids`` order. Use Warp on the input CUDA
    device (or an explicitly selected CUDA device). On CPU, use tiled Warp for
    large draws when installed, and NumPy otherwise.
    The nearest debug surface alone blends over the original RGB using its alpha
    per 2x2 coverage sample. Samples share the original scene pixel's depth.
    """
    if camera.distortion.model != "none":
        raise ValueError("Debug overlay requires a pinhole camera")
    xp = get_backend_from_tensor(rgb)
    if not primitives or not len(env_ids):
        return xp.asarray(rgb, copy=True)
    projected = _project(camera, to_numpy(poses), primitives, np.asarray(env_ids))
    if not len(projected[0]):
        return xp.asarray(rgb, copy=True)
    device = device or _cuda_device(rgb) or _cuda_device(depth)
    if device and device != "cpu":
        try:
            from ._warp import rasterize
        except ImportError as exc:
            raise RuntimeError("CUDA debug overlay requires warp-lang (install unienv-sim[overlay])") from exc
        result = rasterize(rgb, depth, projected, device)
        if _cuda_device(rgb) == device:
            return xp.from_dlpack(result)
        result = result.numpy()
    else:
        host_rgb, host_depth = to_numpy(rgb), to_numpy(depth)
        # Small draws are faster without binning/launch, and should not trigger
        # Warp's first-use compilation. Large screen-filling draws that would
        # need an oversized tile index also fall back to the streaming loop.
        bounds = projected[2]
        rasterize = None
        if (len(bounds) >= 128 and host_depth.dtype == np.float32
                and os.environ.get("UNIENV_SIM_DISABLE_CPU_WARP_OVERLAY") != "1"):
            tiles = bounds // 16
            incidences = np.prod(tiles[:, 2:] - tiles[:, :2] + 1, axis=1, dtype=np.int64).sum()
            if incidences <= 1_000_000:
                rasterize = _cpu_rasterizer()
        result = (rasterize(host_rgb, host_depth, projected, "cpu").numpy() if rasterize is not None else
                  _cpu(host_rgb, host_depth, projected))
    return xp.asarray(result, device=getattr(rgb, "device", None))
