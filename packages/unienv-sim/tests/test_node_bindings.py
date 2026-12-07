from dataclasses import FrozenInstanceError
from weakref import ref

import numpy as np
import pytest

from unienv_sim import make_env, make_world
from unienv_sim.conformance.scenes import arm_scene
from unienv_sim.nodes import ActuatorTargetNode, JointStateNode, LinkPoseNode
from unienv_sim.nodes.bindings import NotBoundError
from unienv_sim.state import fields as f


def test_portable_bindings_are_read_only_snapshots():
    world = make_world(arm_scene(), physics='reference')
    joint = JointStateNode(world, 'joints', 'arm', ['shoulder'])
    link = LinkPoseNode(world, 'tip', 'arm', 'tcp')
    action = ActuatorTargetNode(world, 'command', 'arm', normalized=True)
    for node in (joint, link, action):
        with pytest.raises(NotBoundError, match='needs after_reload'):
            node.binding()
    try:
        with make_env(world, [joint, link, action]):
            original = joint.binding()
            assert original.fields[0].columns == (0,)
            joint.joints = ['elbow']
            joint.after_reload()
            assert joint.binding().fields[0].columns == (1,)
            assert original.fields[0].columns == (0,)
            with pytest.raises(FrozenInstanceError):
                link.binding().frame = 'base'
            state = world.state()['arm']
            command = np.zeros(action.action_space.shape, action.action_space.dtype)
            snapshot = action.binding()
            expected = snapshot.physical_target(command, lambda: state)
            action._act_high[:] = 1234.
            np.testing.assert_array_equal(snapshot.physical_target(command, lambda: state), expected)
    finally:
        world.close()


def test_action_binding_does_not_keep_a_live_node():
    world = make_world(arm_scene(), physics='reference')
    try:
        world.reload(); world.reload_stage2(); world.after_reload()
        action = ActuatorTargetNode(world, 'command', 'arm')
        action.after_reload()
        weak = ref(action)
        binding = action.binding()
        del action
        assert weak() is None
        assert binding.columns
    finally:
        world.close()


def test_native_readers_use_bound_joint_and_mount_layouts():
    world = make_world(arm_scene(), physics='reference', num_envs=2)
    joints = JointStateNode(world, 'joints', 'arm', ['elbow'])
    tip = LinkPoseNode(world, 'tip', 'arm', 'tcp', frame='base')
    try:
        with make_env(world, [joints, tip]):
            state = world.state()
            fields = []

            def read_field(field):
                fields.append(field)
                return state['arm'][field]

            for name, actual in joints.read_joint_observations(read_field).items():
                np.testing.assert_array_equal(actual, joints.get_observation()[name])
            assert fields == [f.JOINT_POS, f.JOINT_VEL]
            poses = world.body_poses('arm', state)
            for name, actual in tip.observe_link_poses(poses, lambda: state['arm'][f.ROOT_POSE]).items():
                np.testing.assert_array_equal(actual, tip.get_observation()[name])
    finally:
        world.close()
