"""No-contact, gravity-loaded PID A/B for the exact native backend subsets.

Run from the checkout with CUDA_VISIBLE_DEVICES=1 and the backend's Python.
This runs physics only and makes no package or release changes.
"""
import argparse
from pathlib import Path
from tempfile import TemporaryDirectory
import os

import numpy as np

from unienv_sim import Asset, PhysicsSpec, RobotSpec, SceneSpec, make_world
from unienv_sim.assets._loaded_model import array
from unienv_sim.conformance.scenes import initialize
from unienv_sim.errors import UnsupportedError
from unienv_sim.state import fields as f

FIXTURE = Path(__file__).resolve().parents[2] / 'library/tests/pid_reference/pid_reference.xml'
COMMANDS = [(0.32, .006)] * 5 + [(-.65, -.039)] * 18 + [(.7, .039)] * 24 + [(.045, .005)] * 12


def run(backend):
    import mujoco as mj
    import warp as wp

    assert os.environ.get('CUDA_VISIBLE_DEVICES') == '1', 'The audit must use only physical GPU1'
    print('Native CUDA device:', wp.get_device('cuda:0').name)
    assert '3080' in wp.get_device('cuda:0').name
    original = FIXTURE.read_text()
    # The full reference must fail (not approximate) for both backends.
    gravity = PhysicsSpec(gravity=(0., 0., -9.81))

    def build(asset):
        options = ({'timestep': .002, 'option': {'integrator': 'EULER'}} if backend == 'mjwarp'
                   else {'solver': {'integrator': 'euler'}})
        return make_world(SceneSpec(.002, robots=[RobotSpec('asset', asset, fixed_base=True)], physics=gravity),
                          physics=backend, render=False, device='cuda:0', options=options)

    from unienv_sim.plugins import get_backend
    from unienv_sim.world._asset_plan import _check_physics_assets

    authored = Asset.load(FIXTURE)
    scene = SceneSpec(.002, robots=[RobotSpec('asset', authored, fixed_base=True)], physics=gravity)
    physics = get_backend(backend)
    handles = {'asset': authored.handle(backend, 'physics')}
    _check_physics_assets(physics, {backend: (handles, {})}, scene)
    module, name = physics.physics.validate_scene.split(':', 1)
    from importlib import import_module

    try:
        getattr(import_module(module), name)(scene, handles)
    except UnsupportedError as exc:
        print('Expected full-model refusal:', exc, flush=True)
        assert 'hinge_pid' in str(exc) and 'slew' in str(exc)
    else:
        raise AssertionError('Full plugin semantics must not be accepted')

    xml = original.replace('<config key="slewmax" value="1.2"/>', '').replace('joint="hinge" actdim="2"', 'joint="hinge" actdim="1"')
    if backend == 'isaaclab-newton':
        xml = xml.replace('forcerange="-.18 .29"', 'forcerange="-.29 .29"')
    with TemporaryDirectory(prefix='unienv-native-pid-ab-') as tmp:
        path = Path(tmp) / 'drive.xml'
        path.write_text(xml)
        model = mj.MjModel.from_xml_path(str(path))
        data = mj.MjData(model)
        world = build(Asset.load(path))
        try:
            initialize(world, seed=0)
            adapter = world._composed_world
            if backend == 'mjwarp':
                native_model, native_data = adapter.native

                def read():
                    return native_data.actuator_force.numpy()[0], native_data.act.numpy()[0], int(native_data.nacon.numpy()[0])
            else:
                from isaaclab_newton.physics.newton_manager import NewtonManager

                native = world._composed_world.native_assets['asset']
                group = native.actuators['native_pid']
                assert type(group.drive).__name__ == 'DrivePID'

                def read():
                    pid = NewtonManager._adapter._states_a[0].drive_state.integral.numpy()
                    force = NewtonManager.get_control().joint_f.numpy()
                    solver = NewtonManager._solver
                    return force, pid, int(solver.mjw_data.nacon.numpy()[0])

            print('Mapped:', [m.to_metadata() for m in adapter.physics_adapter_decisions()
                              if m.feature == 'actuator.pid'], flush=True)
            residual, output = [], []
            for reset in range(2):
                if reset:
                    world.reset(seed=0)
                    mj.mj_resetData(model, data)
                assert not np.any(read()[1]), 'Native integral did not reset'
                forces = []
                for u in COMMANDS:
                    u = np.asarray(u, dtype=np.float32)
                    data.ctrl[:] = u
                    mj.mj_step(model, data)
                    world.set_actuator_targets('asset', 'position', u[None])
                    world.step()
                    state = world.state()['asset']
                    q = array(state[f.JOINT_POS])[0]
                    v = array(state[f.JOINT_VEL])[0]
                    force, integral, contacts = read()
                    assert not contacts and data.ncon == 0
                    residual.append(np.abs([data.qpos - q, data.qvel - v, data.actuator_force - force, data.act - integral]))
                    forces.append(force.copy())
                output.append(np.asarray(forces))
            worst = np.max(residual, axis=0)
            print('Max deviations [q, qvel, applied force, integral], columns [hinge, slide]:', worst.tolist())
            print('Reset-run force repeat error:', float(np.max(np.abs(output[0] - output[1]))))
            assert np.all(worst < np.array([[2e-6], [1e-5], [1e-5], [1e-8]]))
            assert np.max(np.abs(output[0] - output[1])) < 1e-6
        finally:
            world.close()


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('backend', choices=('mjwarp', 'isaaclab-newton'))
    run(cli.parse_args().backend)
