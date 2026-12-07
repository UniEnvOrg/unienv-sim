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


def test_mjx_warp_requires_cuda_and_scopes_capacity_to_impl():
    pytest.importorskip('mujoco.mjx')
    for options, match in (({'impl': 'warp'}, 'does not support device'),
                           ({'impl': 'jax', 'naconmax': 64}, 'only for impl'),
                           ({'impl': 'auto'}, 'impl must be')):
        world = make_world(arm_scene(), physics='mjx', device='cpu', options=options)
        try:
            with pytest.raises(ValueError, match=match):
                world.freeze_scene()
        finally:
            world.close()
