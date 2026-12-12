"""Check pair selection and signed solved load, not just geometric proximity."""
import numpy as np
import pytest

from unienv_sim import (Asset, ClothGrid, DeformableMaterial, DeformableSpec, ObjectSpec,
                        Pose, SceneSpec, make_env, make_world)
from unienv_sim.assets import AssetIR, Box, CollisionGeom, Inertial, Link
from unienv_sim.nodes import ClothContactNode


def test_cloth_load_filters_another_sheet_and_restores_last_solve():
    pytest.importorskip('mujoco')
    table = Link('top', Inertial(1., inertia=(.01, .01, .01, 0., 0., 0.)),
                 collisions=(CollisionGeom('box', Box((.5, .5, .04))),))
    stand = ObjectSpec('stand', Asset(AssetIR('stand', 'top', (table,))), fixed=True)
    cloths = [DeformableSpec(name, 'cloth', ClothGrid((.10, .10), (4, 4)), pose=Pose((x, 0., .026)),
                             material=DeformableMaterial(density=rho, thickness=.002, contact_thickness=.01))
              for name, x, rho in [('towel', -.1, 500.), ('other', .1, 250.)]]
    world = make_world(SceneSpec(.002, objects=[stand], deformables=cloths), physics='mujoco', num_envs=2)
    sensor = ClothContactNode(world, 'load', cloth='towel', mount=('stand', 'top'))
    env = make_env(world, [sensor])
    try:
        env.reset()
        assert np.isnan(sensor.get_observation()['force']).all()
        env.step(None)
        assert not sensor.get_observation()['normal_load'].any()
        for _ in range(100):
            env.step(None)
        observed = sensor.get_observation()
        np.testing.assert_allclose(observed['normal_load'], .0981, rtol=.02)
        np.testing.assert_allclose(observed['force'][:, 2], -.0981, rtol=.02)
        assert np.allclose(world.state()['towel']['vertex_pos'][..., 2], .025, atol=.0005)
        saved = world.native_state()
        env.reset(mask=np.array([True, False]))
        force = sensor.get_observation()['force']
        assert np.isnan(force[0]).all()
        np.testing.assert_allclose(force[1], observed['force'][1])
        world.write_native_state(saved)
        np.testing.assert_allclose(sensor.get_observation()['force'], observed['force'])
    finally:
        env.close()


def test_cloth_thickness_rejects_conflicting_flex_radius():
    pytest.importorskip('mujoco')
    from unienv_sim.errors import UnsupportedError

    material = DeformableMaterial(contact_thickness=.008, overrides={'mujoco': {'radius': .002}})
    cloth = DeformableSpec('panel', 'cloth', ClothGrid((.10, .10), (3, 3)), material=material)
    world = make_world(SceneSpec(.002, deformables=[cloth]), physics='mujoco')
    try:
        with pytest.raises(UnsupportedError, match='contact_thickness'):
            world.reload()
    finally:
        world.close()
