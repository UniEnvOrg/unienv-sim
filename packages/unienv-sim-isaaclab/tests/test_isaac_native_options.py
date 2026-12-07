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
