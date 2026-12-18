"""Data-only keep-outs. Geometry is resolved only by the optional CPU search/report."""

from dataclasses import dataclass, field
from math import hypot, isfinite

from unienv_sim import Pose
from unienv_sim_assets.ref import parse_ref

_Vec3 = tuple[float, float, float]
_Quat = tuple[float, float, float, float]
_IDENTITY = (1., 0., 0., 0.)


def _validate(values, size, name, positive=False):
    if (not isinstance(values, tuple) or len(values) != size
            or any(type(x) not in (float, int) or not isfinite(x) or positive and x <= 0 for x in values)):
        raise ValueError(f'Invalid keep-out {name}: {values!r}')


def _pose(center, quat):
    _validate(center, 3, 'center')
    _validate(quat, 4, 'quat')
    if abs(hypot(*quat) - 1.) > 1e-6:
        raise ValueError('Expected unit keep-out quaternion (wxyz)')


@dataclass(frozen=True)
class Box:
    center: _Vec3
    half: _Vec3
    quat: _Quat = _IDENTITY
    kind: str = field(default='box', init=False)

    def __post_init__(self):
        _pose(self.center, self.quat)
        _validate(self.half, 3, 'half extents', positive=True)


@dataclass(frozen=True)
class _Axial:
    center: _Vec3
    radius: float
    half_length: float
    quat: _Quat = _IDENTITY

    def __post_init__(self):
        _pose(self.center, self.quat)
        _validate((self.radius, self.half_length), 2, 'radius / half_length', positive=True)


@dataclass(frozen=True)
class Cylinder(_Axial):
    """Cylinder along local +Z."""

    kind: str = field(default='cylinder', init=False)


@dataclass(frozen=True)
class Capsule(_Axial):
    """Half-length along local +Z excludes the hemispherical ends."""

    kind: str = field(default='capsule', init=False)


@dataclass(frozen=True)
class PartKeepOut:
    ref: str
    pose: Pose
    kind: str = field(default='part', init=False)

    def __post_init__(self):
        parse_ref(self.ref)
        if not isinstance(self.pose, Pose):
            raise ValueError('Expected a keep-out Pose')
        _pose(self.pose.position, self.pose.quat)


KeepOut = Box | Cylinder | Capsule | PartKeepOut


def decode(kind, **params):
    if kind == 'part':
        pose = params.pop('pose')
        return PartKeepOut(pose=Pose(**{k: tuple(v) for k, v in pose.items()}), **params)
    types = {'box': Box, 'cylinder': Cylinder, 'capsule': Capsule}
    if kind not in types:
        raise ValueError(f'Unknown keep-out kind {kind!r}')
    return types[kind](**{k: tuple(v) if k in ('center', 'half', 'quat') else v for k, v in params.items()})


def ucma_zed_rail(station: str) -> tuple[KeepOut, ...]:
    """UCMA ZED 2i housing, vertical rod and rail in the dual pair frame (m)."""
    positions = {
        'ur5e': (.19628, .18428, .15077), 'xarm7': (.02128, .00928, -.02423),
        'iiwa14': (.02128, .00928, -.02423), 'gen3': (.09628, .08428, .05077),
    }
    if station not in positions:
        raise ValueError(f'No UCMA dual fixture for {station!r}')
    housing, rod, rail = positions[station]
    return (
        PartKeepOut('robots/parts/cameras/zed_2i@0.1.0', Pose((housing, 0, .64351), (.939693, 0, .342020, 0))),
        Cylinder((rod, 0, 1.00504), .012, .72306 / 2),
        Box((rail, 0, 1.38657), (.04, .9, .02)),
    )


# (station, left EEF, right EEF) -> (signed gap in metres, measurement reference).
DUAL_HOME_CONFLICTS = {
    ('xarm7', 'leap_v2_adv_right', 'leap_v2_adv_right'): (-.0043143, 'docs/guides/keep-outs.md#home-conflicts'),
}


def check_dual_eefs(station: str, left: str, right: str) -> None:
    """Reject measured packaged-home conflicts. Absence is not a safety certificate."""
    if conflict := DUAL_HOME_CONFLICTS.get((station, left, right)):
        raise ValueError(f'{station} with ({left}, {right}): hand intersection at the station’s packaged home '
                         f'({conflict[0]*1000:.2f} mm). Use a different pair or independently validate custom '
                         'eef_poses or home before mounting.')
