"""Independent PID recurrence and short-horizon native MuJoCo readback."""

from dataclasses import dataclass
from math import isfinite

import numpy as np

from ..state import fields as f
from ._probe_configurations import (CanonicalContacts, ProbeUnavailable, active_limits, active_pairs,
                                    select_configuration)
from ._soft_equality_probe import SourceChanged, _verify_leaf
from .ir import Actuator
from .overrides import AssetOverrides


@dataclass
class PIDState:
    integral: float = 0.
    previous: float | None = None

    def advance(self, drive, command, length, velocity, dt):
        """Advance the authored actuator law, independent of native force and activation."""
        law = drive.pid
        u = float(np.clip(command, *drive.ctrl_range)) if drive.ctrl_range else command
        slew_limited = False
        if law.slewmax is not None and self.previous is not None:
            delta = law.slewmax * dt
            value = float(np.clip(u, self.previous - delta, self.previous + delta))
            slew_limited = value != u
            u = value
        self.previous = u
        error = u - length
        integral_limited = False
        if law.ki:
            self.integral += dt * error
            if law.imax is not None:
                limit = law.imax / law.ki
                value = float(np.clip(self.integral, -limit, limit))
                integral_limited = value != self.integral
                self.integral = value
        force = law.kp * error + law.ki * self.integral - law.kd * velocity
        limited = float(np.clip(force, *law.force_range)) if law.force_range else force
        activation = ([self.integral] if law.ki else []) + ([u] if law.slewmax is not None else [])
        return limited, activation, (integral_limited, slew_limited, force != limited)


def _screen(mj, model, data):
    mj.mj_fwdPosition(model, data)
    return {'active_pairs': len(active_pairs(data)), 'active_limits': active_limits(mj, model, data)}


def _compact_commands(q, drives, joints):
    cols = np.asarray([joints.index(d.joint) for d in drives])
    centre = q[cols]
    yield centre
    delta = []
    for i, d in enumerate(drives):
        # Stay near the screened pose; maintain a finite excitation even for
        # low-authority drives. Force is always subject to its exact clamps.
        authority = min(map(abs, d.pid.force_range)) if d.pid.force_range else np.inf
        cap = .003 if d.joint_type == 'prismatic' else .03
        delta.append(min(cap, authority / (4 * d.pid.kp) / abs(d.gear)) if d.pid.kp and authority else cap)
    for sign in (1., -1.):
        for _ in range(5):
            yield centre + sign * np.asarray(delta)


@dataclass(frozen=True)
class Drive:
    ir: Actuator
    aid: int
    qadr: int
    dadr: int
    joint_type: str

    @property
    def name(self):
        return self.ir.name

    @property
    def joint(self):
        return self.ir.joint

    @property
    def gear(self):
        return self.ir.gear

    @property
    def pid(self):
        return self.ir.pid


def replay(mj, model, data, authored_model, reference_data, drives, expected_drives, commands, step):
    """Compare the actual plugin with analytical forces on a separate, unactuated plant."""
    dt = float(model.opt.timestep)
    if not isfinite(dt) or dt <= 0 or dt != authored_model.opt.timestep:
        raise ProbeUnavailable('PID substep does not match the independent plant timestep')
    states = [PIDState() for _ in expected_drives]
    clips = np.zeros((len(drives), 3), dtype=int)
    max_force, max_activation = np.zeros(len(drives)), np.zeros(len(drives))
    max_q, max_v = np.zeros(len(drives)), np.zeros(len(drives))
    for sample, command in enumerate(commands):
        screens = (_screen(mj, model, data), _screen(mj, authored_model, reference_data))
        if any(obs['active_pairs'] or obs['active_limits'] for obs in screens):
            raise ProbeUnavailable(f'PID trajectory contact/limit at step {sample}: {screens}')
        # Convert using the public adapter's command channel. Its contract is
        # float32 joint-space targets, while the replay uses float64 dynamics.
        command = np.asarray(command, dtype=np.float32)
        reference_data.qfrc_applied.fill(0)
        predicted = []
        for j, (state, drive) in enumerate(zip(states, expected_drives, strict=True)):
            value, activation, clamped = state.advance(drive.ir, drive.gear * float(command[j]),
                                                        drive.gear * reference_data.qpos[drive.qadr],
                                                        drive.gear * reference_data.qvel[drive.dadr], dt)
            reference_data.qfrc_applied[drive.dadr] += value * drive.gear
            predicted.append((value, activation))
            clips[j] += clamped
        elapsed = step(command)
        if not np.isclose(dt, elapsed, rtol=0., atol=1e-12):
            raise ProbeUnavailable('PID oracle requires one native substep per sample')
        mj.mj_step(authored_model, reference_data)
        for j, (drive, expected, (force, activation)) in enumerate(zip(drives, expected_drives, predicted, strict=True)):
            out, adr = model.actuator_outadr[drive.aid], model.actuator_actadr[drive.aid]
            values = (abs(force - data.actuator_force[out]),
                      np.max(np.abs(np.asarray(activation) - data.act[adr:adr+len(activation)]), initial=0.),
                      abs(reference_data.qpos[expected.qadr] - data.qpos[drive.qadr]),
                      abs(reference_data.qvel[expected.dadr] - data.qvel[drive.dadr]))
            for scores, value in zip((max_force, max_activation, max_q, max_v), values, strict=True):
                scores[j] = max(scores[j], value) if np.isfinite(value) else np.inf
    if any(obs['active_pairs'] or obs['active_limits'] for obs in (
            _screen(mj, model, data), _screen(mj, authored_model, reference_data))):
        raise ProbeUnavailable('PID trajectory ended in contact or an active limit')
    return dict(force=max_force.tolist(), activation=max_activation.tolist(),
                position=max_q.tolist(), velocity=max_v.tolist(), clips=clips.tolist())


def observe(audit, asset, world, *, host, seed):
    import mujoco as mj

    from ._mujoco_pid import read_pid
    from ._loaded_model import contact_evidence

    try:
        path, handle = asset._canonical_path, world.physics_assets['asset']
        choice = handle.provenance
        if (audit.backend != 'mujoco' or host is not None or asset.composition is not None
                or asset.overrides != AssetOverrides() or not handle.native or choice is None
                or choice.target != 'mjcf' or choice.resolved_path.resolve() != path.resolve()):
            raise ProbeUnavailable('PID oracle needs the exact canonical native MJCF route')
        if (not all(d.kind == 'pid' for d in asset.ir.actuators) or asset.ir.couplings or asset.ir.loop_closures
                or asset.ir.tendons or asset.ir.scene_base is not None):
            raise ProbeUnavailable('PID oracle currently covers uncoupled scalar plants with only PID drives')
        files = _verify_leaf(asset, path)
        canonical = CanonicalContacts(asset, asset.ir)
        ref = canonical.model
        _verify_leaf(asset, path)
        adapter = world._composed_world
        model, (data,) = adapter.native
        part = adapter._parts['asset']
        if (not part.fixed or len(asset.ir.actuators) != model.nactuator or ref.nactuator != model.nactuator
                or set(part.v) != set(range(model.nv)) or ref.nv != model.nv):
            raise ProbeUnavailable('PID oracle needs an anchored plant with no unmatched native drives')
        if model.opt.integrator not in (int(mj.mjtIntegrator.mjINT_EULER), int(mj.mjtIntegrator.mjINT_IMPLICITFAST)):
            raise ProbeUnavailable('PID oracle requires a fixed Euler or implicit-fast native substep')
        joint_names = [j.name for j in asset.ir.movable_joints]
        joint_types = {j.name: j.type for j in asset.ir.movable_joints}
        drives, expected = [], []
        for d, (aid, _) in zip(asset.ir.actuators, part.control, strict=True):
            i = ref.actuator(d.name).id
            jid = ref.joint(d.joint).id
            if read_pid(ref, i) != (d.gear, d.ctrl_range, d.pid):
                raise SourceChanged(f'compiled canonical PID data differs from the imported IR: {d.name}')
            k = part.index.joint_names.index(d.joint)
            drives.append(Drive(d, aid, int(part.q[k]), int(part.v[k]), joint_types[d.joint]))
            expected.append(Drive(d, i, int(ref.jnt_qposadr[jid]), int(ref.jnt_dofadr[jid]), joint_types[d.joint]))
        sampling = {}

        def native(q):
            world.write_state({'asset': {f.JOINT_POS: q, f.JOINT_VEL: np.zeros_like(q)}})
            return contact_evidence(adapter, 'asset')

        q = select_configuration(asset.ir, seed, canonical, native, sampling)[0]
        dq = np.zeros_like(q)
        world.write_state({'asset': {f.JOINT_POS: q[None], f.JOINT_VEL: dq[None]}})
        # The fresh G7 world has not stepped. Kinematic screening uses forward
        # only; do not conceal an adapter that failed to reset native state.
        if data.time != 0. or np.any(data.act):
            raise SourceChanged('native PID integral and setpoint memory must start at zero')
        reference_data = mj.MjData(ref)
        reference_data.qpos[canonical.qadr] = data.qpos[part.q]
        reference_data.qvel[:] = 0.
        # Use the audited scene clock/options but the independently compiled
        # authored plant. Replace actuator output only, not the passive solve.
        ref.opt.timestep = model.opt.timestep
        ref.opt.integrator = model.opt.integrator
        ref.opt.gravity[:] = model.opt.gravity
        ref.opt.disableflags |= int(mj.mjtDisableBit.mjDSBL_ACTUATION)

        def step(u):
            world.set_actuator_targets('asset', 'position', u[None])
            return world.step()

        commands = list(_compact_commands(q, drives, joint_names))
        result = replay(mj, model, data, ref, reference_data, drives, expected, commands, step)
        audit.evidence['pid_oracle'] = {'mode': 'analytic_pid_sealed_native_plant', 'source_sha256': files[path.name],
                                        'steps': len(commands), 'dt_s': float(model.opt.timestep), 'sampling': sampling,
                                        'clamp_columns': ['integral', 'slew', 'force'], 'measurements': {}}
        for i, d in enumerate(drives):
            measurements = {key: row[i] for key, row in result.items()}
            audit.evidence['pid_oracle']['measurements'][d.name] = measurements
            for check, tolerance in (('force', 1e-7), ('activation', 1e-8), ('position', audit.tol.position_m),
                                     ('velocity', audit.tol.response_velocity)):
                audit.compare('actuator_pid.' + check, d.name, 0., measurements[check], atol=tolerance,
                              detail='maximum whole-trajectory deviation from the independently predicted PID drive')
    except SourceChanged as exc:
        audit.item('actuator_pid', audit.ir.name, 'failed', detail=str(exc))
    except ProbeUnavailable as exc:
        audit.item('actuator_pid', audit.ir.name, 'unavailable', cause='coverage', detail=str(exc))
