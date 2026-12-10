"""Authored drive discovery: command coordinates, not a backend capability claim."""
from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from math import inf, isfinite

from ..state.layout import joint_units
from .convert import Diagnostic
from .ir import SCALAR_JOINT_TYPES, SourceLocation, SpatialTendonWrap


@dataclass(frozen=True)
class ActuatorField:
    name: str
    kind: str
    transmission: str
    target: str
    units: str
    gear: float
    physical_range: tuple[float, float] | None
    native_control_range: tuple[float, float] | None
    joints: tuple[tuple[str, float], ...]
    tendon: str | None = None
    policy_range: tuple[float, float] | None = None
    source: SourceLocation | None = None
    route: tuple[SpatialTendonWrap, ...] = ()


@dataclass(frozen=True)
class ActuatorDiscovery(Sequence):
    """Represented drives and available importer diagnostics about missing information."""

    drives: tuple[ActuatorField, ...]
    omissions: tuple[Diagnostic, ...] = ()

    def __len__(self):
        return len(self.drives)

    def __getitem__(self, key):
        return self.drives[key]


def joint_command_scale(drive):
    """From existing canonical joint target units to authored actuator ctrl."""
    if drive.kind == 'effort':
        return 1. / (drive.gear * drive.effort_gain)
    return drive.gear / drive.control_scale


def joint_command_range(drive, joint, *, authored_coordinates=False):
    kind = drive.command_kind
    limits = joint.limits if joint.type in SCALAR_JOINT_TYPES else None
    lo, hi = -inf, inf
    if limits is not None:
        bound = limits.velocity if kind == 'velocity' else limits.effort
        if kind == 'position':
            lo, hi = limits.lower, limits.upper
        elif bound is not None:
            lo, hi = -bound, bound
    if kind != 'position':
        bound = drive.velocity_limit if kind == 'velocity' else drive.effort_limit
        if bound is not None:
            lo, hi = max(lo, -bound), min(hi, bound)
    if drive.ctrl_range is not None:
        native = drive.ctrl_range
        if authored_coordinates:
            try:
                g = joint_command_scale(drive)
            except ZeroDivisionError:
                return None
            if not isfinite(g) or g == 0.:
                return None
            native = sorted(v / g for v in native)
        lo, hi = max(lo, native[0]), min(hi, native[1])
    return None if lo > hi else (lo, hi)


def joint_actuator_field(drive, joint, *, source_range=None):
    kind = drive.command_kind
    units = dict(zip(('position', 'velocity', 'effort'), joint_units(joint.type)))[kind]
    if isinstance(units, list):
        units = units[0] if len(units) == 1 else 'unknown'
    tendon = drive.tendon
    return ActuatorField(drive.name, kind, 'reduced_fixed_tendon' if tendon else 'joint',
                         f'joint_{kind}', units, drive.gear,
                         joint_command_range(drive, joint, authored_coordinates=True) if source_range is None else source_range,
                         drive.ctrl_range, ((drive.joint, 1.),), tendon=tendon, source=drive.source)


def fixed_sum_field(drive, joints):
    units = {joint_units(joints[name].type)[0][0] for name, _ in drive.terms}
    unit = next(iter(units)) if len(units) == 1 else 'mixed'
    return ActuatorField(drive.name, 'position', 'fixed_sum', 'actuator_length', unit, drive.gear,
                         drive.ctrl_range, drive.ctrl_range, drive.terms, tendon=drive.tendon, source=drive.source)


def spatial_tendon_field(drive):
    return ActuatorField(drive.name, 'position', 'spatial_tendon', 'actuator_length', 'm', drive.gear,
                         drive.ctrl_range, drive.ctrl_range, (), tendon=drive.tendon, source=drive.source,
                         route=drive.route)


def describe_actuators(ir):
    joints = {j.name: j for j in ir.movable_joints}
    return tuple(joint_actuator_field(a, joints[a.joint]) for a in ir.actuators) + tuple(
        fixed_sum_field(a, joints) for a in ir.fixed_sum_drives) + tuple(
        spatial_tendon_field(a) for a in ir.spatial_tendon_drives)
