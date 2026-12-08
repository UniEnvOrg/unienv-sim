"""Batched pose math; poses are xyz + unit wxyz, angles are in radians."""

from xbarray import ComputeBackend

from unienv_sim.state.kinematics import quaternion_product


def norm(xp: ComputeBackend, x):
    return xp.sqrt(xp.sum(x * x, axis=-1))


def canonical_quat(xp: ComputeBackend, q):
    return xp.where(q[..., :1] < 0, -q, q)


def rotation_delta(xp: ComputeBackend, start, end):
    """Shortest-arc orientation increment, composed on the left."""
    q = quaternion_product(end, xp.concat((start[..., :1], -start[..., 1:]), axis=-1), xp)
    return canonical_quat(xp, q)


def _angle(xp, q):
    s = norm(xp, q[..., 1:])
    return 2 * xp.atan2(s, q[..., 0]), s


def rotation_vector(xp: ComputeBackend, q):
    angle, s = _angle(xp, q)
    return q[..., 1:] * (angle / xp.where(s > 0, s, 1))[..., None]


def pose_error(xp: ComputeBackend, measured, target):
    return (norm(xp, target[..., :3] - measured[..., :3]),
            _angle(xp, rotation_delta(xp, measured[..., 3:], target[..., 3:]))[0])


def step_toward(xp: ComputeBackend, start, target, linear, angular):
    """Clip translation to ``linear`` and rotate at most ``angular`` on the shortest arc."""
    d = target[..., :3] - start[..., :3]
    length = norm(xp, d)
    pos = xp.where((length <= linear)[..., None], target[..., :3],
                   start[..., :3] + d * (xp.minimum(length, linear) / xp.where(length > 0, length, 1))[..., None])
    q = rotation_delta(xp, start[..., 3:], target[..., 3:])
    angle, s = _angle(xp, q)
    half = xp.minimum(angle, angular) * 0.5
    dq = xp.concat((xp.cos(half)[..., None],
                    q[..., 1:] * (xp.sin(half) / xp.where(s > 0, s, 1))[..., None]), axis=-1)
    rot = xp.where((angle <= angular)[..., None], target[..., 3:],
                   quaternion_product(dq, start[..., 3:], xp))
    return xp.concat((pos, canonical_quat(xp, rot)), axis=-1)
