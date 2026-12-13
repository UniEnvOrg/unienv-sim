"""A USD scene origin is not an extra body of a loose articulated object."""
from contextlib import closing
from dataclasses import replace
import os

import numpy as np
import pytest

from unienv_sim import Asset, ObjectSpec, Pose, RobotSpec, SceneSpec, make_world
from unienv_sim.assets import AssetIR, Inertial, Joint, JointLimits, Link
from unienv_sim.conformance.scenes import host, initialize
from unienv_sim.errors import UnsupportedError


def wrapped():
    inertia = Inertial(1., inertia=(.01, .01, .01, 0., 0., 0.))
    return AssetIR('pot', 'world', (Link('world'), Link('base', inertia), Link('lid', inertia)), (
        Joint('place', 'floating', 'world', 'base'),
        Joint('hinge', 'revolute', 'base', 'lid', limits=JointLimits(-1., 0.), damping=.1),
    ), scene_base='place')


@pytest.mark.parametrize('fixed_first', [False, True])
def test_free_placement_only_once(fixed_first):
    ir = wrapped()
    source = Asset(ir)
    objects = [ObjectSpec('loose', source), ObjectSpec('fixed', source, fixed=True)]
    scene = SceneSpec(.01, objects=objects[::-1] if fixed_first else objects)
    with closing(make_world(scene, physics='reference', render=False)) as world:
        initialize(world)
        assert world.asset_ir('loose') == replace(ir, root='base', links=ir.links[1:], joints=ir.joints[1:], scene_base=None)
        assert world.asset_ir('fixed') == source.ir == ir
        assert not world.scene.robots
        state = world.state()['loose']
        assert state['joint_pos'].shape == state['joint_vel'].shape == (1, 1)
        world.write_state({'loose': {'joint_pos': [[-.2]]}})
        np.testing.assert_allclose(world.state()['loose']['joint_pos'], [[-.2]])


@pytest.mark.parametrize('case', ['offset', 'rotated', 'scene', 'robot'])
def test_free_placement_preserves_scene_refusals(case):
    ir = wrapped()
    if case == 'scene':
        ir = replace(ir, links=(*ir.links, Link('floor')),
                     joints=(*ir.joints, Joint('anchor', 'fixed', 'world', 'floor')))
    elif case != 'robot':
        pose = Pose((.01, 0., 0.)) if case == 'offset' else Pose(quat=(0., 0., 0., 1.))
        ir = replace(ir, joints=(replace(ir.joints[0], origin=pose), ir.joints[1]))
    scene = (SceneSpec(.01, robots=[RobotSpec('pot', Asset(ir), fixed_base=False)]) if case == 'robot'
             else SceneSpec(.01, objects=[ObjectSpec('pot', Asset(ir))]))
    with closing(make_world(scene, physics='reference', render=False)) as world:
        with pytest.raises(UnsupportedError, match='anchored world root') as exc:
            world.freeze_scene()
        assert exc.value.items[0].rule_id == 'asset.joint_type.unsupported'


def test_simready_free_kettle(monkeypatch):
    """Opt-in: prime the pinned public package and run once per backend interpreter."""
    backend = os.getenv('UNIENV_TEST_SIMREADY_BACKEND')
    if not backend:
        pytest.skip('Set UNIENV_TEST_SIMREADY_BACKEND with the kettle cached')
    monkeypatch.setenv('HF_HUB_OFFLINE', '1')
    ref = ('hf://UniEnvOrg/unienv-sim-assets/objects/simready/kitchenware_kettle_n01@0.1.0'
           '#sha256:cc91d3ac3966535d0761ab326aee6c8bbc64d58c7a1d27e38b341016b0c549d3')
    scene = SceneSpec(.005, objects=[ObjectSpec('pot', ref, pose=Pose((0., 0., 1.))),
                                    ObjectSpec('fixed', ref, pose=Pose((.5, 0., 1.)), fixed=True)])
    device = 'cpu' if backend in ('mujoco', 'mjx') else 'cuda'
    with closing(make_world(scene, physics=backend, num_envs=2, device=device, render=False)) as world:
        initialize(world)
        ir = world.asset_ir('pot')
        assert ir.scene_base is None and not ir.actuators and not world.scene.robots
        # Observe the physical kettle, not the (always stationary) scene origin.
        fixed = world.asset_ir('fixed')
        assert fixed.standalone_scene_base is None
        assert fixed.movable_joints == ir.movable_joints
        body = next(i for i, link in enumerate(fixed.links) if link.name == ir.root)
        before = host(world.body_poses('fixed'))[:, body].copy()
        state = world.state()['pot']
        assert state['joint_pos'].shape == state['joint_vel'].shape == (2, 3)
        q = host(state['joint_pos']).copy()
        lid = next(i for i, j in enumerate(ir.movable_joints) if '_lid_' in j.name)
        q[:, lid] = [-.1, -.2]
        world.write_state({'pot': {'joint_pos': q}})
        np.testing.assert_allclose(host(world.state()['pot']['joint_pos']), q, atol=1e-6)
        for _ in range(20):
            world.step()
        state = world.state()['pot']
        assert np.all(host(state['root_pose'])[:, 2] < .999)
        assert np.all(host(state['root_twist'])[:, 2] < 0.)
        assert np.isfinite(host(state['joint_pos'])).all()
        np.testing.assert_allclose(host(world.body_poses('fixed'))[:, body], before, atol=1e-5)
