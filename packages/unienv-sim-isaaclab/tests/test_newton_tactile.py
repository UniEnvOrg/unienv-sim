"""Portable pressure from the last solved Newton/MJWarp contacts."""
from dataclasses import replace

import numpy as np
import pytest
from unienv_sim import (
    Asset,
    ClothGrid,
    DeformableSpec,
    Pose,
    UnsupportedError,
    make_env,
)
from unienv_sim.assets.ir import CollisionGeom, Joint, Link, Plane, Sphere
from unienv_sim.conformance.helpers import MASS, G, sensor_case
from unienv_sim.conformance.scenes import host
from unienv_sim.nodes import TactileNode


@pytest.mark.parametrize('physics, options', [
    ('isaaclab-newton', {'newton_contact_pipeline': 'newton'}),
    ('isaaclab-newton', {'solver': {'use_mujoco_contacts': False}}),
    ('isaaclab-newton', {'solver': {'disable_contacts': True}}),
    ('ovphysx', {}),
])
def test_tactile_requires_mujoco(isaac_world, physics, options):
    scene, params = sensor_case('Tactile')
    world = isaac_world(scene, physics=physics, render=False, options=options)
    assert 'Tactile' not in world.capabilities.derived_sensors
    with pytest.raises(UnsupportedError, match='Tactile'):
        TactileNode(world, 'pad', **params)


def test_tactile_requires_rigid_scene(isaac_world):
    scene, params = sensor_case('Tactile')
    cloth = DeformableSpec('sheet', 'cloth', ClothGrid((.2, .2), (3, 3)))
    scene = replace(scene, deformables=(cloth,))
    world = isaac_world(scene, physics='isaaclab-newton', render=False)
    node = TactileNode(world, 'pad', **params)
    with pytest.raises(ValueError, match='tactile requires rigid-rigid contacts'):
        node.validate_sensor_scene(scene, {o.name: o.asset for o in scene.objects})


@pytest.mark.gpu
@pytest.mark.newton
@pytest.mark.parametrize('sphere', [False, True], ids=['box', 'sphere'])
def test_tactile_last_solve(isaac_backend, isaac_world, sphere):
    scene, params = sensor_case('Tactile')
    if sphere:
        pad, box = scene.objects
        ir = box.asset.ir
        ball = replace(ir.links[0], collisions=(CollisionGeom('ball', Sphere(.07)),))
        scene = replace(scene, objects=(pad, replace(box, asset=Asset(replace(ir, links=(ball,))))))
    w = isaac_world(scene, physics=isaac_backend, render=False, num_envs=2, options={'timestep': .002})
    lower = TactileNode(w, 'lower', **params)
    upper = TactileNode(w, 'upper', mount=('box', 'box'), pose=Pose((0., 0., -.07), (0., 1., 0., 0.)),
                        size=(.4, .4), shape=(1, 1), depth=.03)

    def sample(node=lower):
        return host(node.get_observation()['pressure'])

    with make_env(w, [lower, upper]) as env:
        env.reset()
        assert w.native.cfg.physics.use_cuda_graph
        assert np.isnan(sample()).all()
        for _ in range(100):
            env.step(None)  # five 2 ms solves; not an accumulated load
        held = lower.get_observation()['pressure']
        expected = host(held).copy()
        np.testing.assert_allclose(expected[:, 1, 1], MASS * G / .16, rtol=0, atol=2.5)
        assert not expected[:, 0].any() and not expected[:, 1, 0].any()
        np.testing.assert_allclose(sample(upper)[:, 0, 0], expected[:, 1, 1], atol=.001)

        # Register a different grid after the first projection, on this same solve.
        late = w.bind_tactile_reader(*lower.mount, lower.pose, lower.size, (1, 1), lower.depth)
        np.testing.assert_allclose(host(late())[:, 0, 0] * 4, expected[:, 1, 1], atol=.001)
        second = np.array([False, True])
        checkpoint = w.native_state(second)
        env.reset(mask=second)
        np.testing.assert_array_equal(sample()[0], expected[0])
        assert np.isnan(sample()[1]).all()
        w.write_state({'box': {'root_pose': [[.18, .18, .3, 1., 0., 0., 0.]]}}, mask=second)
        env.step(None)
        assert not sample()[1].any() and sample()[0, 1, 1] > 0
        w.write_native_state(checkpoint, second)
        np.testing.assert_array_equal(sample()[1], expected[1])
        w.write_state({'box': {'root_pose': [[-.18, -.18, .122, 1., 0., 0., 0.]]}}, mask=second)
        assert np.isnan(sample()[1]).all()
        for _ in range(30):
            env.step(None)
        assert sample()[1, 0, 0] > 0 and sample()[1, 1, 1] == 0
        np.testing.assert_array_equal(host(held), expected)  # never return the reusable output buffer


@pytest.mark.gpu
@pytest.mark.newton
def test_welded_tactile_uses_link_identity_and_frame(isaac_backend, isaac_world):
    scene, params = sensor_case('Tactile')
    pad, box = scene.objects
    ir = pad.asset.ir
    # A second plate, upside down in XY, collapsed into the same solver body.
    face = replace(ir.links[0], name='face')
    joint = Joint('weld', 'fixed', 'pad', 'face', Pose((0., 0., .15), (0., 0., 0., 1.)))
    plate = replace(pad, asset=Asset(replace(ir, links=(*ir.links, face), joints=(joint,))))
    scene = replace(scene, objects=(plate, replace(box, pose=Pose((.18, .18, .272)))))
    w = isaac_world(scene, physics=isaac_backend, render=False, num_envs=2, options={'timestep': .002})
    child = TactileNode(w, 'child', **dict(params, mount=('pad', 'face')))
    parent = TactileNode(w, 'parent', **dict(params, pose=Pose((0., 0., .20))))
    with make_env(w, [child, parent]) as env:
        env.reset()
        for _ in range(100):
            env.step(None)
        assert not host(parent.get_observation()['pressure']).any()
        np.testing.assert_allclose(host(child.get_observation()['pressure'])[:, 0, 0], MASS * G / .16,
                                   rtol=0, atol=2.5)


@pytest.mark.gpu
@pytest.mark.newton
def test_tactile_on_static_articulation_plane(isaac_backend, isaac_world):
    scene, params = sensor_case('Tactile')
    pad, box = scene.objects
    ir = pad.asset.ir
    # Newton moves this plane to the world body. Neither the offset of
    # the base nor the second row's clone offset is in body zero's pose.
    base = replace(ir.links[0], collisions=(CollisionGeom('ground', Plane()),))
    hinge = Joint('hinge', 'continuous', 'pad', 'child', Pose((0., 0., .2)))
    asset = Asset(replace(ir, links=(base, Link('child', base.inertial)), joints=(hinge,)))
    scene = replace(scene, objects=(replace(pad, asset=asset, pose=Pose((.12, .12, .05))),
                                    replace(box, pose=Pose((.30, .30, .122)))))
    w = isaac_world(scene, physics=isaac_backend, render=False, num_envs=2, options={'timestep': .002})
    node = TactileNode(w, 'grid', **dict(params, pose=Pose()))
    with make_env(w, [node]) as env:
        env.reset()
        for _ in range(100):
            env.step(None)
        np.testing.assert_allclose(host(node.get_observation()['pressure'])[:, 1, 1], MASS * G / .16,
                                   rtol=0, atol=2.5)
