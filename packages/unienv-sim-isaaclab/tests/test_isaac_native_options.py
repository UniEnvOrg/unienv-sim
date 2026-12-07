import os

import pytest

from unienv_sim import PhysicsSpec, make_world
from unienv_sim.conformance.scenes import arm_scene, initialize


def test_native_solver_values():
    backend = os.environ.get('UNIENV_ISAAC_BACKEND')
    if backend not in {'isaaclab', 'isaaclab-newton'}:
        pytest.skip('set UNIENV_ISAAC_BACKEND to the installed Isaac runtime')
    scene = arm_scene()
    group, values = (('physx', {'solver_type': 'PGS', 'min_position_iteration_count': 4}) if backend == 'isaaclab'
                     else ('solver', {'iterations': 21, 'cone': 'elliptic'}))
    scene.physics = PhysicsSpec(backends={backend: {group: values}})
    world = make_world(scene, physics=backend)
    try:
        initialize(world)
        world.step()
        native = world.native.cfg.physics
        if backend == 'isaaclab':
            path = world.native.cfg.physics_prim_path
            prim = world.native.stage.GetPrimAtPath(path)
            assert prim.GetAttribute('physxScene:solverType').Get() == 'PGS'
            assert native.min_position_iteration_count == 4
            expected = {**values, 'solver_type': 0}
        else:
            assert native.solver_cfg.iterations == 21 and native.solver_cfg.cone == 'elliptic'
            expected = values
        report = world.build_report()['native_options']['physics']['effective'][group]
        assert {key: report[key] for key in expected} == expected
    finally:
        world.close()


@pytest.mark.parametrize('interval', [0, 2])
def test_newton_requires_per_step_state_sync(interval):
    scene = arm_scene()
    scene.physics = PhysicsSpec(backends={'isaaclab-newton': {'solver': {'update_data_interval': interval}}})
    world = make_world(scene, physics='isaaclab-newton')
    with pytest.raises(ValueError, match=r'update_data_interval.*expected one of \[1\]'):
        world.freeze_scene()


@pytest.mark.parametrize('kind', ['imu', 'joint_wrench'])
def test_newton_disabled_sensors_conflict_before_solver_launch(kind, monkeypatch):
    from unienv_sim import NativeElement
    from unienv_sim_isaaclab import world as adapter

    def unexpected_launch(**options):
        pytest.fail('must reject incompatible sensor options before launching Newton')

    monkeypatch.setattr(adapter, 'launch', unexpected_launch)
    scene = arm_scene()
    scene.physics = PhysicsSpec(backends={'isaaclab-newton': {'solver': {'disable_sensors': True}}})
    world = make_world(scene, physics='isaaclab-newton')
    try:
        world.scene.add_native_element(NativeElement('sensor', 'isaaclab-newton:physics', 'sensor',
                                                      {'type': kind, 'mount': ['arm', 'link1']}))
        with pytest.raises(ValueError, match=rf'disable_sensors conflicts with native {kind}'):
            world.reload()
    finally:
        world.close()
