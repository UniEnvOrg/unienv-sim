"""Stateful PID is never inferred from a stateless drive or silently lowered."""

from pathlib import Path

import numpy as np
import pytest

from unienv_sim import Asset, PhysicsSpec, RobotSpec, SceneSpec, make_world
from unienv_sim.assets.convert import AssetError
from unienv_sim.assets.ir import AssetIR
from unienv_sim.assets.loaded_parity import run_loaded
from unienv_sim.conformance.scenes import initialize


FIXTURE = Path(__file__).resolve().parents[3] / 'library/tests/pid_reference/pid_reference.xml'


def test_pid_ir_roundtrip_native_route_and_export_refusal(tmp_path):
    mj = pytest.importorskip('mujoco')
    a = Asset.load(FIXTURE)
    assert a.ir == AssetIR.from_dict(a.ir.to_dict())
    assert not a._imports[a._canonical].loss.entries
    assert [d.command_kind for d in a.ir.actuators] == ['position', 'position']
    hinge, slide = a.ir.actuators
    assert hinge.kind == slide.kind == 'pid'
    assert (hinge.pid.kp, hinge.pid.ki, hinge.pid.kd, hinge.pid.imax, hinge.pid.slewmax) == (5, 4, .3, .0006, 1.2)
    assert hinge.pid.force_range == (-.18, .29) and hinge.ctrl_range == (-.85, .93)
    assert slide.pid.force_range == (-2.3, 2.3) and slide.pid.slewmax is None
    assert len([d for d in a.diagnostics if d.code == 'MJCF_TORQUE_SENSOR_METADATA']) == 1
    for fmt in ('usd', 'mjcf', 'urdf+glb'):
        with pytest.raises(AssetError, match='cannot preserve the PID actuators'):
            a.export(fmt, tmp_path / fmt, role='physics')
    world = make_world(SceneSpec(.002, robots=[RobotSpec('asset', a, fixed_base=True)],
                                 physics=PhysicsSpec(gravity=(0., 0., -9.81))),
                       physics='mujoco', render=False, device='cpu')
    try:
        initialize(world, seed=0)
        model, (data,) = world._composed_world.native
        assert np.all(model.actuator_plugin >= 0)
        assert np.all(data.act == 0.)
        with pytest.raises(ValueError, match='invalid velocity actuator IDs'):
            world.set_actuator_targets('asset', 'velocity', np.asarray([[.4]]), actuator_ids=[0])
        world.set_actuator_targets('asset', 'position', np.asarray([[.4, .02]]))
        world.step()
        assert np.any(data.act != 0.) and data.time > 0.
        world.reset_envs()
        _, (reset,) = world._composed_world.native
        assert np.all(reset.act == 0.) and reset.time == 0.
        assert model.opt.integrator == int(mj.mjtIntegrator.mjINT_IMPLICITFAST)
    finally:
        world.close()


@pytest.mark.parametrize('fault', [None, 'force', 'activation'])
def test_native_pid_g7_has_strict_force_and_activation_checks(monkeypatch, fault):
    pytest.importorskip('mujoco')
    from unienv_sim_mujoco.world import MujocoWorld

    step = MujocoWorld.step

    def broken(self):
        elapsed = step(self)
        if fault == 'force':
            self.native[1][0].actuator_force[0] += .01
        else:
            self.native[1][0].act[0] += .0002
        return elapsed

    if fault:
        monkeypatch.setattr(MujocoWorld, 'step', broken)
    report = run_loaded(Asset.load(FIXTURE), 'mujoco', device='cpu', samples=2)
    assert report['status'] == ('failed' if fault else 'passed'), report['items']
    evidence = report['evidence']['pid_oracle']
    assert evidence['steps'] == 11 and evidence['clamp_columns'] == ['integral', 'slew', 'force']
    if fault:
        check = 'force' if fault == 'force' else 'activation'
        assert report['checks'][f'actuator_pid.{check}'].get('failed', 0) >= 1
    else:
        assert all(report['checks'][f'actuator_pid.{k}'] == {'passed': 2}
                   for k in ('force', 'activation', 'position', 'velocity'))


def test_native_pid_analytic_replay_slew_imax_force_and_gravity():
    mj = pytest.importorskip('mujoco')
    from unienv_sim.assets._pid_probe import Drive, replay

    asset = Asset.load(FIXTURE)
    native = mj.MjModel.from_xml_path(str(FIXTURE))
    reference = mj.MjModel.from_xml_path(str(FIXTURE))
    reference.opt.disableflags |= int(mj.mjtDisableBit.mjDSBL_ACTUATION)
    got, want = mj.MjData(native), mj.MjData(reference)
    assert native.opt.gravity[2] == -9.81
    drives = [Drive(d, i, int(native.jnt_qposadr[i]), int(native.jnt_dofadr[i]), j.type)
              for i, (d, j) in enumerate(zip(asset.ir.actuators, asset.ir.movable_joints, strict=True))]
    # Warm neutral, reverse, then force the positive limit. The hinge slew and
    # integrator are active; the slide has no slew and clamps in both directions.
    commands = [(0., 0.)] + [(-.65, -.039)]*18 + [(.7, .039)]*24

    def step(values):
        got.ctrl[:] = values
        mj.mj_step(native, got)
        return native.opt.timestep

    results = replay(mj, native, got, reference, want, drives, drives, commands, step)
    assert all(max(results[key]) < 1e-10 for key in ('force', 'activation', 'position', 'velocity'))
    assert min(results['clips'][0]) > 0
    assert results['clips'][1][0] > 0 and results['clips'][1][1] == 0 and results['clips'][1][2] > 0
    assert np.max(np.abs(got.qpos)) > .001


def test_pid_with_unrepresented_activation_dynamics_is_refused(tmp_path):
    pytest.importorskip('mujoco')
    p = tmp_path/'filtered.xml'
    p.write_text(FIXTURE.read_text().replace('joint="hinge" actdim="2"', 'joint="hinge" actdim="3" dyntype="filter"'))
    a = Asset.load(p)
    assert [d.name for d in a.ir.actuators] == ['slide_pid']
    assert any('extra activation/passive dynamics' in e.detail for e in a._imports[a._canonical].loss.entries)
    report = run_loaded(a, 'mujoco', device='cpu', samples=1)
    assert report['status'] != 'passed'
