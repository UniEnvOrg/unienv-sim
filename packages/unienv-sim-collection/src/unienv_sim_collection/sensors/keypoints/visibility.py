"""Batched OpenCV projection and metric depth / link-ID visibility."""
from unienv_sim.state.kinematics import rotate


def transform(pose, points, xp):
    return pose[..., :3] + rotate(pose[..., 3:], points, xp)


def inverse_transform(pose, points, xp):
    q = xp.concat((pose[..., 3:4], -pose[..., 4:]), axis=-1)
    return rotate(q, points - pose[..., :3], xp)


def unproject(x, y, depth, k, xp):
    return xp.stack(((x - k.cx) * depth / k.fx, (y - k.cy) * depth / k.fy, depth), axis=-1)


def projection(points, camera, depth, seg, link_id, rows, k, near, far, tolerance, xp):
    points = inverse_transform(camera[:, None, :], points, xp)
    z = points[..., 2]
    front = xp.isfinite(z) & (z >= near) & (z <= far)
    divisor = xp.where(front, z, 1.)
    x = k.fx * points[..., 0] / divisor + k.cx
    y = k.fy * points[..., 1] / divisor + k.cy
    h, w = depth.shape[1:]
    in_frame = front & (x >= -.5) & (x < w - .5) & (y >= -.5) & (y < h - .5)
    xi = xp.astype(xp.floor(xp.where(in_frame, x + .5, 0.)), xp.default_index_dtype)
    yi = xp.astype(xp.floor(xp.where(in_frame, y + .5, 0.)), xp.default_index_dtype)
    measured = depth[rows, yi, xi]
    visible = in_frame & (seg[rows, yi, xi] == link_id) & (xp.abs(measured - z) <= tolerance)
    return xp.stack((x, y), axis=-1), visible
