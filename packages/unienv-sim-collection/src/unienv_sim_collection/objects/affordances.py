"""Object-local placement and functional metadata, independent of a simulator."""
from math import isclose, isfinite
from typing import Mapping

from unienv_sim.scene.spec import Pose, QuatWXYZ, Vec3

__all__ = ["OrientedBounds", "standing_poses", "functional_poses", "oriented_bounds"]

# Center, full extents, and local orientation (metres and wxyz).
OrientedBounds = tuple[Vec3, Vec3, QuatWXYZ]


def _vector(value, n):
    if not isinstance(value, (list, tuple)) or len(value) != n or any(
            type(x) not in (int, float) or not isfinite(x) for x in value):
        raise ValueError(f"Expected {n} finite coordinates, got {value!r}")
    return tuple(map(float, value))


def _quat(value):
    q = _vector(value, 4)
    if not isclose(sum(x*x for x in q), 1., abs_tol=1e-6):
        raise ValueError(f"Expected a unit wxyz quaternion, got {value!r}")
    return q


def _pose(value):
    if isinstance(value, Mapping):
        if value.keys() - {"position", "quat"}:
            raise ValueError(f"Unexpected object pose fields: {value.keys() - {'position', 'quat'}}")
        return Pose(_vector(value.get("position", (0, 0, 0)), 3), _quat(value.get("quat", (1, 0, 0, 0))))
    values = _vector(value, 7)
    return Pose(values[:3], _quat(values[3:]))


def standing_poses(metadata: Mapping) -> tuple[Pose, ...]:
    """Authored standing poses; legacy's missing upright hint means identity."""
    if "standing" in metadata:
        return tuple(_pose(pose) for pose in metadata["standing"])
    q = metadata.get("standing_quaternion")
    return (Pose(),) if q is None else (Pose(quat=_quat(q)),)


def functional_poses(metadata: Mapping) -> dict[str, Pose]:
    """Only authored named tool frames; a tool tag does not imply a frame."""
    return {name: _pose(pose) for name, pose in metadata.get("functional", {}).items()}


def oriented_bounds(metadata: Mapping) -> OrientedBounds | None:
    """Return an authored local bounding box, or None when none is supplied."""
    value = metadata.get("obb")
    if value is None:
        return None
    center, size, rotation = value
    extents = _vector(size, 3)
    if any(x < 0 for x in extents):
        raise ValueError("Object bounding-box extents cannot be negative")
    return _vector(center, 3), extents, _quat(rotation)
