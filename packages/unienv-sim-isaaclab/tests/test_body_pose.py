"""Lab's public actor poses are owned snapshots, not views of the next FK."""
import numpy as np
import pytest

from unienv_sim.conformance.scenes import arm_scene, host, initialize
from unienv_sim.nodes import LinkPoseNode
from unienv_sim.state import fields as f
from unienv_sim.state.kinematics import body_poses_from_joints


@pytest.mark.gpu
def test_body_pose_matches_joints_and_survives_state_write(isaac_backend, isaac_world):
    world = initialize(isaac_world(arm_scene(), physics=isaac_backend, render=False, num_envs=2))
    assert world.capabilities.body_pose_in_state
    assert f.BODY_POSE in world.state_space['arm'].keys()

    def check(state):
        arm = state['arm']
        fk = body_poses_from_joints(world.asset_ir('arm'), host(arm[f.ROOT_POSE]), host(arm[f.JOINT_POS]))
        np.testing.assert_allclose(host(arm[f.BODY_POSE]), fk, rtol=0, atol=1e-6)
        return host(world.body_poses('arm', state)).copy()

    world.step()
    saved = world.state()
    before = check(saved)
    world.write_state({'arm': {f.JOINT_POS: [[.75, -.5]]}}, mask=[False, True])
    # Read immediately, without calling forward() or advancing time.
    after = check(world.state())
    assert np.max(abs(before[1, :, :3] - after[1, :, :3])) > .01
    np.testing.assert_array_equal(check(world.state(mask=[False, True])), after[1:])
    np.testing.assert_array_equal(check(saved), before)

    # A user-supplied snapshot may omit derived fields. The selected FK
    # path must exactly match the original full portable computation.
    tip = LinkPoseNode(world, 'tip', 'arm', 'tcp', impl='generic')
    tip.after_reload()
    partial = {'arm': {key: saved['arm'][key] for key in (f.ROOT_POSE, f.JOINT_POS)}}
    full = world.body_poses('arm', partial)
    expected = tip.observe_link_poses(full, lambda: partial['arm'][f.ROOT_POSE])
    for key, value in tip._observation_from_state(partial).items():
        assert host(value).tobytes() == host(expected[key]).tobytes()
