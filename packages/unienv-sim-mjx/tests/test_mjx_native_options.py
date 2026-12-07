import pytest

from unienv_sim import PhysicsSpec, make_world
from unienv_sim.conformance.scenes import arm_scene, initialize


def test_option_reaches_compiled_jax_model():
    pytest.importorskip('mujoco.mjx')
    scene = arm_scene()
    scene.physics = PhysicsSpec(backends={'mujoco': {'option': {'iterations': 17}},
                                         'mjx': {'option': {'solver': 'cg', 'ls_iterations': 7},
                                                 'adapter': {'timestep': .001}}})
    world = make_world(scene, physics='mjx', device='cpu')
    try:
        initialize(world)
        world.step()
        option = world.native[0].opt
        assert option.solver.name == 'CG'
        assert option.iterations == 17 and option.ls_iterations == 7
        assert float(option.timestep) == pytest.approx(.001)
        report = world.build_report()['native_options']['physics']
        assert report['sections'] == {'mujoco': 'applied', 'mjx': 'applied'}
        assert report['effective']['option']['solver'] == 'cg'
    finally:
        world.close()
