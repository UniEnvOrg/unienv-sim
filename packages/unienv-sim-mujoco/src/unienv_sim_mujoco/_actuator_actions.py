"""Eligibility and exact coordinate binding for CPU MuJoCo named actions."""
from dataclasses import dataclass, replace
import math

import numpy as np
from unienv_sim.assets._actuator_input_mjcf import scalar_control_address
from unienv_sim.assets._fixed_sum_mjcf import read_tendon_position_servo
from unienv_sim.assets._mujoco_pid import compiled_ranges, read_pid
from unienv_sim.assets._spatial_tendon_mjcf import read_spatial_servo
from unienv_sim.assets.actuators import fixed_sum_field, joint_actuator_field, joint_command_range, spatial_tendon_field
from unienv_sim.assets.ir import SCALAR_JOINT_TYPES
from unienv_sim.state import fields as f
from unienv_sim.state.arrays import to_numpy
from unienv_sim.world.actuator_binding import ActuatorAdmission, refuse_actuator

from .model import mj


@dataclass(frozen=True)
class _Drive:
    report: ActuatorAdmission
    address: int
    scale: float = 1.
    canonical_id: int | None = None


def _direct_input(model, aid, jid, drive, scale):
    """Verify the command meaning and live affine law independently of its label."""
    adr = scalar_control_address(model, aid, drive.command_kind)
    if (model.actuator_trntype[aid] not in (int(mj.mjtTrn.mjTRN_JOINT), int(mj.mjtTrn.mjTRN_JOINTINPARENT))
            or model.actuator_trnid[aid, 0] != jid
            or model.jnt_type[jid] not in (int(mj.mjtJoint.mjJNT_SLIDE), int(mj.mjtJoint.mjJNT_HINGE))
            or not math.isfinite(scale) or not scale
            or model.opt.disableactuator & (1 << int(model.actuator_group[aid]))
            or model.opt.disableflags & int(mj.mjtDisableBit.mjDSBL_ACTUATION | mj.mjtDisableBit.mjDSBL_CLAMPCTRL)):
        raise ValueError('not an enabled single-input scalar joint drive with a finite target scale')
    if drive.kind == 'pid':
        gear, ctrl, pid = read_pid(model, aid, allow_packed_control=True)
        if (gear, ctrl, pid) != (drive.gear, drive.ctrl_range, drive.pid) or scale != gear:
            raise ValueError('native bundled PID law differs from the authored drive')
        return adr
    if (model.actuator_plugin[aid] >= 0 or model.actuator_actnum[aid]
            or model.actuator_dyntype[aid] != mj.mjtDyn.mjDYN_NONE
            or model.actuator_gaintype[aid] != mj.mjtGain.mjGAIN_FIXED
            or model.actuator_biastype[aid] not in (int(mj.mjtBias.mjBIAS_NONE), int(mj.mjtBias.mjBIAS_AFFINE))
            or model.actuator_delay[aid] or model.actuator_armature[aid] or model.actuator_damping[aid]
            or np.any(model.actuator_dampingpoly[aid]) or np.any(model.actuator_gear[aid, 1:])):
        raise ValueError('not a supported stateless fixed-gain joint servo/motor')
    gear = float(model.actuator_gear[aid, 0])
    gain = float(model.actuator_gainprm[aid, 0])
    bias = model.actuator_biasprm[aid, :3] if model.actuator_biastype[aid] == mj.mjtBias.mjBIAS_AFFINE else (0., 0., 0.)
    b0, b1, b2 = map(float, bias)
    if not all(map(math.isfinite, (gear, gain, b0, b1, b2))) or not gear or not gain:
        raise ValueError('nonfinite or zero native joint drive gain')
    kp, kd = -b1, -b2
    actual_kind = 'position' if kp else 'velocity' if kd else 'effort'
    expected_scale = {'position': gear * kp / gain, 'velocity': gear * kd / gain,
                      'effort': 1 / (gear * gain)}[actual_kind]
    if actual_kind != drive.kind or kp < 0 or kd < 0 or not math.isclose(expected_scale, scale, rel_tol=1e-12):
        raise ValueError('compiled affine law does not match the authored command kind/scale')
    return adr


def _ordinary(world, part, name, kind, model, i):
    drive = part.ir.actuators[i]
    joint = next(j for j in part.ir.movable_joints if j.name == drive.joint)
    if drive.command_kind != kind:
        refuse_actuator(world, part.entity, name, f'{name!r} requires its own {drive.command_kind!r} action group')
    if drive.tendon is not None or joint.type not in SCALAR_JOINT_TYPES:
        refuse_actuator(world, part.entity, name, 'named joint actions require a direct scalar joint; use the legacy interface for reduced drives')
    # The host model carries a template range, not the active per-row sampled
    # limits. Neither normalized mapping nor absolute bounds can use it truthfully.
    if any(b.scope == 'actuator' and b.target == drive.joint and b.field == 'ctrl_range'
           for b in world.physics_plan.override_bindings.get(part.key, ())):
        refuse_actuator(world, part.entity, name, 'sampled actuator ctrl_range has no static named action bounds; use the legacy joint target interface')
    aid, scale = part.control[i]
    jid = part.index.native_joint_ids[part.index.joint_names.index(drive.joint)]
    try:
        adr = _direct_input(model, aid, jid, drive, scale)
    except ValueError as exc:
        refuse_actuator(world, part.entity, name, str(exc))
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
    report = ActuatorAdmission(replace(field, native_control_range=ctrl, gear=float(model.actuator_gear[aid, 0])),
                               implementation)
    return _Drive(report, adr, scale, i)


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
        spec = read_tendon_position_servo(model, aid)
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
    report = ActuatorAdmission(field, 'native_fixed_sum_servo',
        ('absolute actuator-space position target; no per-joint split', 'native MuJoCo without scaled assets or slots'))
    return _Drive(report, int(model.actuator_ctrladr[aid]))


def _spatial(world, part, model, drive):
    def fail(message):
        refuse_actuator(world, part.entity, drive.name, message)

    if not part.canonical_spatial_source or part.generated_geom_names or part.scale != 1.:
        fail('spatial binding requires the unscaled canonical native MJCF of a standalone asset')
    try:
        aid = model.actuator(part.prefix + drive.name).id
        tid = model.tendon(part.prefix + drive.tendon).id
        spec = read_spatial_servo(model, aid, prefix=part.prefix)
    except (KeyError, ValueError) as exc:
        fail(f'native spatial actuator or tendon is missing or unsupported: {exc}')
    if (model.actuator_trnid[aid, 0] != tid
            or spec != (drive.route, drive.gear, drive.kp, drive.kd, drive.ctrl_range, drive.force_range)):
        fail('compiled native routing, servo gains, gear, ranges or tendon differ from authored metadata')
    report = ActuatorAdmission(spatial_tendon_field(drive), 'native_spatial_tendon_servo',
        ('absolute actuator-space setpoint in metres (signed gear times routed length)',
         'canonical native wrapping and tendon physics; no per-joint split or portable conversion'))
    return _Drive(report, int(model.actuator_ctrladr[aid]))


def bind_gravity_feedforward(world, entity, ids):
    """Sample g(q) at control rate without changing the actual servo target.

    Body gravcomp + actuatorgravcomp applies to all ancestors at solver rate
    and bypasses individual actuator force limits. Instead add the selected
    DOFs' load to the native affine bias *before* each actuator's force clamp.
    """
    model = world._host
    part = world._parts[entity]
    aids = np.array([part.control[i][0] for i in ids])
    joints = dict(zip(part.index.joint_names, part.index.native_joint_ids))
    for i in ids:
        drive = part.ir.actuators[i]
        aid, scale = part.control[i]
        try:
            _direct_input(model, aid, joints[drive.joint], drive, scale)
        except ValueError as exc:
            refuse_actuator(world, entity, drive.name, f"gravity_compensation: {exc}")
    dofs = model.jnt_dofadr[model.actuator_trnid[aids, 0]]
    gear = model.actuator_gear[aids, 0]
    if world._servo_bias is None:
        refuse_actuator(world, entity, part.ir.actuators[ids[0]].name,
                        "Declare gravity_compensation before building the world")
    nominal = world._servo_bias[aids]
    scratch = mj.MjData(model)
    result = np.empty(model.nv)

    def apply(scale, mask=None):
        rows = world.env_ids(mask)
        bias = np.tile(nominal, (len(rows), 1))
        if scale:
            # Zero velocity/acceleration RNE isolates gravity from Coriolis,
            # actuator, passive and externally applied forces. No live forward.
            for k, row in enumerate(rows):
                m = world._sim.model_at(row, scratch=True)
                scratch.qpos[:] = world._sim.field(row, "qpos")
                mj.mj_kinematics(m, scratch)
                mj.mj_comPos(m, scratch)
                mj.mj_comVel(m, scratch)
                mj.mj_rne(m, scratch, 0, result)
                bias[k] += scale * result[dofs] / gear
        world._sim.set_model_field("actuator_biasprm", rows, (aids, 0), bias)

    return apply


def bind(world, entity, kind, names):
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
    spatial = {a.name: a for a in part.ir.spatial_tendon_drives}
    rows = []
    for name in names:
        if name in fixed:
            if kind != 'position':
                refuse_actuator(world, entity, name, f'{name!r} requires its own position action group')
            rows.append(_fixed(world, part, model, fixed[name]))
        elif name in spatial:
            if kind != 'position':
                refuse_actuator(world, entity, name, f'{name!r} requires its own position action group')
            rows.append(_spatial(world, part, model, spatial[name]))
        elif name in ordinary:
            rows.append(_ordinary(world, part, name, kind, model, ordinary[name]))
        else:
            refuse_actuator(world, entity, name, 'no authored, supported drive of the requested name/kind')
    if len({row.address for row in rows}) != len(rows):
        refuse_actuator(world, entity, names[0], 'compiled drive controls overlap')
    return tuple(rows)


def write(world, entity, kind, names, values, mask):
    drives = bind(world, entity, kind, names)
    ids = world.env_ids(mask)
    with np.errstate(over='ignore', invalid='ignore'):
        values = to_numpy(values).astype(np.float32, copy=False)
    if values.shape != (len(ids), len(drives)) or not np.isfinite(values).all():
        raise ValueError('Expected finite actuator targets in the selected row and drive order')
    for i, drive in enumerate(drives):
        if bounds := drive.report.field.physical_range:
            lo, hi = bounds
            column = values[:, i].astype(np.float64)
            if np.any((column < lo) | (column > hi)):
                raise ValueError(f'{drive.report.field.name!r} target is outside the compiled physical bounds')
    controls = values * np.asarray([drive.scale for drive in drives])
    if not np.isfinite(controls).all():
        raise ValueError('Named actuator target cannot be represented as finite native control')
    world._sim.set_controls(ids, [drive.address for drive in drives], controls)
    columns = [(col, drive.canonical_id) for col, drive in enumerate(drives) if drive.canonical_id is not None]
    if columns:
        action_cols, cache_cols = zip(*columns)
        target = world._ordinary[entity].values[f.ACTUATOR_TARGET_FIELDS[kind]]
        target[np.ix_(ids, cache_cols)] = values[:, action_cols]
    world._cached = None
