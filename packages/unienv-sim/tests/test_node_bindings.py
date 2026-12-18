from dataclasses import FrozenInstanceError
from weakref import ref

import numpy as np
import pytest

from unienv_sim import make_env, make_world
from unienv_sim.conformance.scenes import arm_scene as _arm_scene
from unienv_sim.nodes import ActuatorTargetNode, JointStateNode, LinkPoseNode
from unienv_sim.nodes.bindings import NotBoundError
from unienv_sim.state import fields as f


def arm_scene():
    pytest.importorskip('mujoco', reason='arm_scene uses an MJCF fixture')
    return _arm_scene()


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
            # Mutate the live mapper's range, not the snapshot's copied range.
            action._target_layout.mapper.keywords["act_high"][:] = 1234.
            np.testing.assert_array_equal(snapshot.physical_target(command, lambda: state), expected)
    finally:
        world.close()


@pytest.mark.parametrize("mode", ["absolute", "delta"])
def test_target_speed_caps_previous_l1_command_and_replays(mode):
    from unienv_sim.conformance.scenes import initialize

    world = make_world(arm_scene(), physics="reference", num_envs=2)
    try:
        initialize(world)
        node = ActuatorTargetNode(world, "command", "arm", mode=mode, max_joint_speed={"elbow": .4})
        node.after_reload()
        assert dict(node.action_space.metadata["max_joint_speed"]) == {"elbow": .4}
        state = world.state()["arm"]
        previous = np.array([[.7, .2], [-.7, -.2]], dtype=np.float32)
        world.write_state({"arm": {f.ACTUATOR_TARGET_POS: previous}})
        action = np.array([[-1., -.1], [1., .1]], dtype=np.float32)

        def command():
            node.set_next_action(action)
            node.pre_environment_step(world.scene.control_dt)
            return world.state()["arm"][f.ACTUATOR_TARGET_POS].copy()

        first = command()
        cap = .4 * world.scene.control_dt
        moved = np.abs(first[:, 0].astype(np.float64) - previous[:, 0])
        assert np.all(moved <= cap) and np.all(moved > .99 * cap)
        assert first[0, 0] < previous[0, 0] and first[1, 0] > previous[1, 0]
        np.testing.assert_allclose(first[:, 1], action[:, 1] + (state[f.JOINT_POS][:, 0] if mode == "delta" else 0))
        expected = command()
        world.write_state({"arm": {f.ACTUATOR_TARGET_POS: first}})
        np.testing.assert_array_equal(command(), expected)

        unlimited = ActuatorTargetNode(world, "unlimited", "arm", max_joint_speed=None)
        unlimited.after_reload()
        assert "max_joint_speed" not in unlimited.action_space.metadata
        unlimited.set_next_action(action)
        unlimited.pre_environment_step(world.scene.control_dt)
        np.testing.assert_array_equal(world.state()["arm"][f.ACTUATOR_TARGET_POS], action)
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


@pytest.mark.parametrize("previous_load", [False, True])
def test_failed_actuator_reload_cannot_publish_a_partial_binding(previous_load):
    from unienv_sim.conformance.scenes import initialize

    world = make_world(arm_scene(), physics="reference")
    try:
        initialize(world)
        action = ActuatorTargetNode(world, "target", "arm", kind="position" if previous_load else "velocity")
        if previous_load:
            action.after_reload()
            before = action.binding()
            space = action.action_space
            action.kind = "velocity"
        with pytest.raises(ValueError, match="no matching velocity actuators"):
            action.after_reload()
        if previous_load:
            actual = action.binding()
            assert actual == before
            assert action.action_space is space
            assert (actual.kind, actual.command_field, actual.reference_field) == (
                "position", f.ACTUATOR_TARGET_POS, f.JOINT_POS)
            state = world.state()["arm"]
            np.testing.assert_array_equal(actual.physical_target(None, lambda: state),
                                          before.physical_target(None, lambda: state))
        else:
            assert action.action_space is None
            with pytest.raises(NotBoundError, match="needs after_reload"):
                action.binding()
    finally:
        world.close()


def test_link_nodes_share_selected_fk_for_one_observation():
    import cProfile

    world = make_world(arm_scene(), physics='reference', num_envs=2)
    upper = LinkPoseNode(world, 'upper', 'arm', 'upper')
    tip = LinkPoseNode(world, 'tip', 'arm', ['tcp', 'lower'], frame='base')
    with make_env(world, [upper, tip], direct_return=False) as env:
        env.reset()
        for angle in (.15, -.42):
            world.write_state({'arm': {f.JOINT_POS: [[angle, .2], [-.1, angle]]}})
            profile = cProfile.Profile()
            obs, *_ = profile.runcall(env.step, None)
            state = world.state()
            assert f.BODY_POSE not in state['arm']
            assert upper._fk is tip._fk
            read, = tip._fk.readers
            assert sum(s.callcount for s in profile.getstats() if s.code is read.__code__) == 1
            assert tip._fk.cache is None
            poses = world.body_poses('arm', state)
            for node in (upper, tip):
                expected = node.observe_link_poses(poses, lambda: state['arm'][f.ROOT_POSE])
                for field, value in expected.items():
                    assert obs[node.name][field].tobytes() == value.tobytes()
