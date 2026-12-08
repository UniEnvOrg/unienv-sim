"""Batched task predicates. All array work stays on the caller's XBArray backend."""
from math import cos

__all__ = ["dist", "within", "upright", "at_rest", "grasped", "open_fraction", "facing"]


def _squared(xp, value):
    return xp.sum(value * value, axis=-1)


def dist(xp, position, goal):
    """Euclidean distance over the last axis."""
    return xp.sqrt(_squared(xp, position - goal))


def within(xp, position, goal, tol):
    """Position is strictly within the legacy spherical success threshold."""
    return _squared(xp, position - goal) < tol * tol


def upright(xp, quat, max_tilt):
    """Object +Z is within max_tilt radians of world +Z (unit wxyz)."""
    return 1 - 2 * (quat[..., 1] ** 2 + quat[..., 2] ** 2) >= cos(max_tilt)


def at_rest(xp, twist, linear_tol, angular_tol):
    """Both linear and angular speeds are below their own thresholds."""
    return (_squared(xp, twist[..., :3]) < linear_tol * linear_tol) & (
        _squared(xp, twist[..., 3:]) < angular_tol * angular_tol)


def grasped(xp, pair_force, min_force):
    """Any selected pad has contact force with the requested partner.

    Input is (N, pads, 3); unknown contacts (NaNs) do not establish a grasp.
    """
    return xp.any(_squared(xp, pair_force) > min_force * min_force, axis=-1)


def open_fraction(xp, position, closed, opened):
    """Map the authored closed–open travel to [0, 1], allowing reversed travel."""
    return xp.clip((position - closed) / (opened - closed), 0., 1.)


def facing(xp, direction, target, max_angle):
    """Unsigned angular comparison of nonzero directions (radians)."""
    length = xp.sqrt(_squared(xp, direction) * _squared(xp, target))
    return (length > 0) & (xp.sum(direction * target, axis=-1) >= length * cos(max_angle))
