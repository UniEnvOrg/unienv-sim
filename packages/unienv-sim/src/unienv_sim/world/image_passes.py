"""Device-local post-processing for renderers that supply optical depth only."""

from unienv_interface.backends import get_backend_from_tensor

from ..state.kinematics import rotate


def position_from_depth(depth, camera, camera_to_world):
    """Unproject (B,H,W) optical-axis depth to (B,H,W,3) world metres.

    ``camera_to_world`` is the per-row OpenCV camera pose in xyz/wxyz order.
    Background, non-finite values and samples outside [near, far) are NaN.
    """
    xp = get_backend_from_tensor(depth)
    device = getattr(depth, "device", None)
    depth = xp.asarray(depth, dtype=xp.float32, device=device)
    pose = xp.asarray(camera_to_world, dtype=depth.dtype, device=device)[:, None, None, :]
    _, h, w = depth.shape
    k = camera.intrinsics
    x = (xp.arange(w, dtype=depth.dtype, device=device) - k.cx) / k.fx
    y = (xp.arange(h, dtype=depth.dtype, device=device) - k.cy) / k.fy
    valid = xp.isfinite(depth) & (depth >= camera.near) & (depth < camera.far)
    z = xp.where(valid, depth, 0.)
    points = xp.stack((z * x, z * y[:, None], z), axis=-1)
    return xp.where(valid[..., None], pose[..., :3] + rotate(pose[..., 3:], points, xp), float("nan"))


def normals_from_depth(depth, camera):
    """Batched OpenCV-frame, camera-facing normals; background/discontinuities are NaN."""
    xp = get_backend_from_tensor(depth)
    _, h, w = depth.shape
    if min(h, w) < 2:
        return xp.full_like(xp.stack((depth, depth, depth), axis=-1), float("nan"))
    device = getattr(depth, "device", None)
    k = camera.intrinsics
    x = (xp.arange(w, dtype=depth.dtype, device=device) - k.cx) / k.fx
    y = (xp.arange(h, dtype=depth.dtype, device=device) - k.cy) / k.fy
    valid = xp.isfinite(depth) & (depth >= camera.near) & (depth < camera.far)
    z = xp.where(valid, depth, 0.)
    pts = xp.stack((z * x, z * y[:, None], z), axis=-1)
    tol = xp.maximum(z * (6. / min(k.fx, k.fy)), 1e-4)

    def derivative(axis):
        im = xp.moveaxis(pts, axis, 0)
        live = xp.moveaxis(valid, axis, 0)
        t = xp.moveaxis(tol, axis, 0)
        diff = im[1:] - im[:-1]
        dz = xp.abs(diff[..., 2])
        cost = xp.where(live[1:] & live[:-1] & (dz <= xp.minimum(t[1:], t[:-1])), dz, float("inf"))
        pad = xp.full_like(cost[:1], float("inf"))
        prev = xp.concat((pad, cost), axis=0)
        nxt = xp.concat((cost, pad), axis=0)
        zero = xp.zeros_like(diff[:1])
        d = xp.where(((prev <= nxt) & xp.isfinite(prev))[..., None], xp.concat((zero, diff), axis=0),
                     xp.where(xp.isfinite(nxt)[..., None], xp.concat((diff, zero), axis=0), 0.))
        return xp.moveaxis(d, 0, axis)

    normal = xp.cross(derivative(1), derivative(2), axis=-1)
    length = xp.sqrt(xp.sum(normal * normal, axis=-1, keepdims=True))
    return xp.where(length > 0, normal / xp.where(length > 0, length, 1.), float("nan"))
