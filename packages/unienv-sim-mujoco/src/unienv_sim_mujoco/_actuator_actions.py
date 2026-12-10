"""Eligibility and exact coordinate binding for CPU MuJoCo named actions."""
from dataclasses import replace
import math

import numpy as np
from unienv_sim.assets._fixed_sum_mjcf import read_fixed_sum_servo
from unienv_sim.assets._mujoco_pid import compiled_ranges
from unienv_sim.assets.actuators import fixed_sum_field, joint_actuator_field, joint_command_range
from unienv_sim.assets.ir import SCALAR_JOINT_TYPES
from unienv_sim.world.actuator_binding import ActuatorAdmission, refuse_actuator

from .model import mj


def _ordinary(world, part, name, kind, model, i):
    drive = part.ir.actuators[i]
    joint = next(j for j in part.ir.movable_joints if j.name == drive.joint)
    if drive.command_kind != kind:
        refuse_actuator(world, part.entity, name, f'{name!r} requires its own {drive.command_kind!r} action group')
    if drive.tendon is not None or joint.type not in SCALAR_JOINT_TYPES:
        refuse_actuator(world, part.entity, name, 'named joint actions require a direct scalar joint; use the legacy interface for reduced drives')
    aid, scale = part.control[i]
    if (not math.isfinite(scale) or scale == 0 or model.opt.disableactuator & (1 << int(model.actuator_group[aid]))
            or model.opt.disableflags & int(mj.mjtDisableBit.mjDSBL_ACTUATION | mj.mjtDisableBit.mjDSBL_CLAMPCTRL)):
        refuse_actuator(world, part.entity, name, 'not an enabled native drive with a finite target scale')
    ctrl, _ = compiled_ranges(model, aid)
    bounds = joint_command_range(replace(drive, ctrl_range=None), joint)
    if bounds is None:
        refuse_actuator(world, part.entity, name, 'physical joint target bounds cannot be represented')
    lo, hi = bounds
    if ctrl is not None:
        v, w = sorted(x / scale for x in ctrl)
        lo, hi = max(lo, v), min(hi, w)
    if lo > hi:
        refuse_actuator(world, part.entity, name, 'native control and joint bounds do not intersect')
    field = joint_actuator_field(drive, joint, source_range=(lo, hi))
    implementation = {'effort': 'native_joint_effort', 'pid': 'native_joint_pid'}.get(drive.kind, 'native_joint_servo')
    limits = ()
    if any(b.scope == 'actuator' and b.target == drive.joint and b.field == 'ctrl_range'
           for b in world.physics_plan.override_bindings.get(part.key, ())):
        limits = ('row-local sampled clamps can narrow the static policy bounds',)
    return ActuatorAdmission(replace(field, native_control_range=ctrl, gear=float(model.actuator_gear[aid, 0])),
                             implementation, limits)


def _fixed(world, part, model, drive):
    def fail(message):
        refuse_actuator(world, part.entity, drive.name, message)

    if part.generated_geom_names or part.scale != 1.:
        fail('fixed-sum binding requires the unscaled authored native MJCF')
    ids = dict(zip(part.index.joint_names, part.index.native_joint_ids))
    joints = {j.name: j for j in part.ir.movable_joints}
    field = fixed_sum_field(drive, joints)
    if field.units == 'mixed' or any(joints[name].type not in SCALAR_JOINT_TYPES for name, _ in drive.terms):
        fail('fixed-sum binding requires same-unit scalar joint terms')
    try:
        aid = model.actuator(part.prefix + drive.name).id
        tid = model.tendon(part.prefix + drive.tendon).id
        spec = read_fixed_sum_servo(model, aid)
    except (KeyError, ValueError) as exc:
        fail(f'native actuator or tendon is missing or does not implement the authored position servo: {exc}')
    if model.actuator_trnid[aid, 0] != tid or spec != (drive.gear, drive.kp, drive.kd, drive.ctrl_range, drive.force_range):
        fail('compiled native servo gains, gearing, ranges or transmission differ from authored metadata')
    terms = {}
    start = model.tendon_adr[tid]
    for i in range(start, start + model.tendon_num[tid]):
        if model.wrap_type[i] != mj.mjtWrap.mjWRAP_JOINT:
            fail('compiled tendon is not a fixed joint sum')
        jid = int(model.wrap_objid[i])
        terms[jid] = terms.get(jid, 0.) + float(model.wrap_prm[i])
    if {j: c for j, c in terms.items() if c} != {ids[n]: c for n, c in drive.terms}:
        fail('compiled tendon terms do not match the authored joint names and coefficients')
    return ActuatorAdmission(field, 'native_fixed_sum_servo',
        ('absolute actuator-space position target; no per-joint split', 'native MuJoCo without scaled assets or slots')), int(model.actuator_ctrladr[aid])


def bind(world, entity, kind, names, *, fixed_only=False):
    names = tuple(names)
    if not names or len(set(names)) != len(names):
        raise ValueError('Expected unique ordered actuator names')
    if entity not in world._ordinary:
        refuse_actuator(world, entity, names[0], 'named action binding in this slice requires a non-slot entity')
    part, model = world._ordinary[entity], world._host
    if model is None or world._sim is None:
        raise RuntimeError('Compile the world before binding actuator actions')
    ordinary = {drive.name: i for i, drive in enumerate(part.ir.actuators)}
    fixed = {a.name: a for a in part.ir.fixed_sum_drives}
    rows, ctrl = [], []
    for name in names:
        if name in fixed:
            if kind != 'position':
                refuse_actuator(world, entity, name, f'{name!r} requires its own position action group')
            row, address = _fixed(world, part, model, fixed[name])
            rows.append(row)
            ctrl.append(address)
        elif name in ordinary and not fixed_only:
            rows.append(_ordinary(world, part, name, kind, model, ordinary[name]))
        else:
            refuse_actuator(world, entity, name, 'no authored, supported drive of the requested name/kind')
    return tuple(rows), tuple(ctrl)


def write(world, entity, names, values, mask):
    rows, ctrl = bind(world, entity, 'position', names, fixed_only=True)
    ids = world.env_ids(mask)
    from unienv_sim.state.arrays import to_numpy

    values = to_numpy(values).astype(np.float32, copy=False)
    if values.shape != (len(ids), len(ctrl)) or not np.isfinite(values).all():
        raise ValueError('Expected finite actuator targets in the selected row and drive order')
    for i, row in enumerate(rows):
        if row.field.physical_range is not None:
            lo, hi = row.field.physical_range
            column = values[:, i].astype(np.float64)
            if np.any((column < lo) | (column > hi)):
                raise ValueError(f'{row.field.name!r} target is outside the authored actuator bounds')
    world._sim.set_controls(ids, list(ctrl), values)
    world._cached = None
