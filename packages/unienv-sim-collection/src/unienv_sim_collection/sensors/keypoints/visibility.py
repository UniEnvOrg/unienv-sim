"""Pure batched rigid tracking and OpenCV projection, shared by live and replay paths."""
from unienv_interface.backends import get_backend_from_tensor
from unienv_sim.state.kinematics import rotate


def transform(pose, points, xp):
    return pose[..., :3] + rotate(pose[..., 3:], points, xp)


def inverse_transform(pose, points, xp):
    q = xp.concat((pose[..., 3:4], -pose[..., 4:]), axis=-1)
    return rotate(q, points - pose[..., :3], xp)


def unproject(x, y, depth, k, xp):
    return xp.stack(((x - k.cx) * depth / k.fx, (y - k.cy) * depth / k.fy, depth), axis=-1)


def _rows(array, xp):
    return xp.arange(array.shape[0], dtype=xp.default_index_dtype, device=getattr(array, "device", None))[:, None]


def update_keypoints(bindings, link_poses, active):
    """Return ``(points_world, valid)`` from catalogue-ordered pose and activity tables.

    ``link_poses`` is (n,L,7) world-from-link xyz/wxyz, ``active`` is (n,L)
    bool. L includes the unused column zero. Invalid points return zero XYZ.
    No renderer or simulator is required.
    """
    xp = get_backend_from_tensor(link_poses)
    if link_poses.shape != (bindings.link.shape[0], len(bindings.keys), 7) or active.shape != link_poses.shape[:2]:
        raise ValueError("Expected (n,L,7) link poses and (n,L) activity including the unbound column")
    device = getattr(link_poses, "device", None)
    ids = xp.asarray(bindings.link, dtype=xp.default_index_dtype, device=device)
    local = xp.asarray(bindings.local, dtype=link_poses.dtype, device=device)
    rows = _rows(link_poses, xp)
    bound = (ids > 0) & (ids < len(bindings.keys))
    ids = xp.where(bound, ids, 0)
    valid = bound & active[rows, ids]
    points = transform(link_poses[rows, ids], local, xp)
    return xp.where(valid[..., None], points, 0.), valid


def map_labels(seg, lookup, xp):
    known = (seg > 0) & (seg < lookup.shape[0])
    return lookup[xp.where(known, seg, 0)]


def project_keypoints(points_world, camera_pose, intrinsics, *, valid, depth=None, link_ids=None,
                      seg_link=None, seg_lookup=None, near, far, tolerance, mode):
    """Return xy pixels and boolean visibility, without accessing a live camera.

    Input points are (n,P,3) metres; camera poses are (n,7) **world from
    camera**, xyz and unit quaternion wxyz. ``Intrinsics`` follows OpenCV
    (+x right, +y down, +z forward). Depth is optical z in metres, (n,H,W).
    ``valid`` is required, (n,P) bool. ``depth`` mode matches the legacy
    positive-z, nearest-even pixel and strict tolerance test; clipping planes
    apply only to ``seg_depth``, which retains the original half-up rounding
    and inclusive tolerance. ``none`` projects without asserting visibility.
    """
    if mode not in ("seg_depth", "depth", "none"):
        raise ValueError(f"Unknown visibility mode {mode!r}")
    if points_world.ndim != 3 or points_world.shape[2] != 3:
        raise ValueError("Expected (n,P,3) world points")
    xp = get_backend_from_tensor(points_world)
    device = getattr(points_world, "device", None)
    if valid is None or valid.shape != points_world.shape[:2] or valid.dtype != xp.bool:
        raise ValueError("Expected (n,P) boolean validity")
    camera = xp.asarray(camera_pose, dtype=points_world.dtype, device=device)
    if camera.shape != (points_world.shape[0], 7):
        raise ValueError("Expected (n,7) camera poses")
    points = inverse_transform(camera[:, None], points_world, xp)
    z = points[..., 2]
    front = xp.isfinite(z) & (z > 0)
    if mode == "seg_depth":
        front = front & (z >= near) & (z <= far)
    divisor = xp.where(front, z, 1.)
    x = intrinsics.fx * points[..., 0] / divisor + intrinsics.cx
    y = intrinsics.fy * points[..., 1] / divisor + intrinsics.cy
    projected = valid if mode == "seg_depth" else valid & front
    pixels = xp.where(projected[..., None], xp.stack((x, y), axis=-1), 0.)
    if mode == "none":
        return pixels, xp.zeros_like(valid)
    if depth is None or depth.ndim != 3 or depth.shape[0] != points_world.shape[0]:
        raise ValueError(f"{mode} visibility requires (n,H,W) depth")
    h, w = depth.shape[1:]
    # Round before checking bounds: e.g. 2.5 -> 2 for legacy torch.round.
    if mode == "depth":
        x, y = xp.round(x), xp.round(y)
    else:
        x, y = xp.floor(x + .5), xp.floor(y + .5)
    inside = valid & front & (x >= 0) & (x < w) & (y >= 0) & (y < h)
    xi = xp.astype(xp.where(inside, x, 0.), xp.default_index_dtype)
    yi = xp.astype(xp.where(inside, y, 0.), xp.default_index_dtype)
    index = _rows(points_world, xp), yi, xi
    measured = depth[index]
    delta = xp.abs(measured - z)
    if mode == "depth":
        return pixels, inside & (measured > 0) & (delta < tolerance)
    if link_ids is None or seg_link is None or seg_lookup is None:
        raise ValueError("seg_depth requires link_ids, seg_link and seg_lookup")
    if link_ids.shape != valid.shape or seg_link.shape != depth.shape:
        raise ValueError("Expected (n,P) link IDs and (n,H,W) segmentation")
    lookup = xp.asarray(seg_lookup, dtype=xp.int32, device=device)
    link_ids = xp.asarray(link_ids, dtype=xp.int32, device=device)
    label = map_labels(seg_link[index], lookup, xp)
    return pixels, inside & (label > 0) & (label == link_ids) & (delta <= tolerance)
