"""Backend-parametrized contract cases; no assertions on a simulator's native objects."""

import numpy as np
import pytest
from unienv_interface.space.space_utils.metadata_utils import validate_metadata

from unienv_sim import CameraSpec, Fixed, Intrinsics, ObjectSlot, ObjectSpec, Pose, RobotSpec, SceneSpec, make_env, make_world
from unienv_sim.assets import Actuator, AssetIR, Joint, JointLimits, Link
from unienv_sim.nodes import CameraNode, JointStateNode, ActuatorTargetNode, LinkPoseNode, RootPoseNode, TaskNode, TaskSignals
from unienv_sim.plugins import get_backend
from unienv_sim.state import check_compatible, select


class Reach(TaskNode):
    def evaluate(self, state):
        success = state["arm"]["joint_pos"][:, -1] > .4
        return TaskSignals(success.astype(np.float32), success & False, success)


def _scene(asset_from_ir, cameras):
    ir = AssetIR("arm", "base", (Link("base"), Link("ball_link"), Link("tip")), (
        Joint("ball", "spherical", "base", "ball_link"),
        Joint("slide", "prismatic", "ball_link", "tip", axis=(1, 0, 0), limits=JointLimits(0, 1)),
    ), actuators=(Actuator("speed", "slide", "velocity"), Actuator("drive", "slide", "position")))
    arm = asset_from_ir(ir)
    box = asset_from_ir(AssetIR("box", "box", (Link("box"),)))
    return SceneSpec(.1, robots=[RobotSpec("arm", arm, base_pose=Pose((0, 0, 2)),
                                           initial_joint_positions={"ball": Fixed((1., 0, 0, 0))})],
                     slots=[ObjectSlot("variant", [ObjectSpec("box", box, pose=Pose((0, .2, 1))),
                                                   ObjectSpec("arm", arm, pose=Pose((0, -.2, 1)))], p=[1, 0], mode="park"),
                            ObjectSlot("shared", [ObjectSpec("box", box), ObjectSpec("duplicate", box)],
                                       p=[0, 1], mode="park")], cameras=cameras)


@pytest.mark.parametrize("pairing", ["fused", "split"])
def test_state_action_and_render_contract(sim_backend, pairing, asset_from_ir):
    if pairing == "fused" and get_backend(sim_backend).render is None:
        pytest.skip(f"{sim_backend} has no fused renderer")
    renderer = sim_backend if pairing == "fused" else "reference-camera"
    scene = _scene(asset_from_ir, cameras=[CameraSpec("front", (12, 10), Intrinsics(7, 7, 6, 5),
                                                        outputs={"rgb": None, "depth": None})])
    world = make_world(scene, physics=sim_backend, render=renderer, num_envs=3, seed=11)
    env = make_env(world, [JointStateNode(world, "joints", "arm"),
                           JointStateNode(world, "only_ball", "arm", joints=["ball"]),
                           ActuatorTargetNode(world, "act", "arm", joints=["slide"], normalized=True),
                           LinkPoseNode(world, "tip", "arm", links=["tip"]),
                           RootPoseNode(world, "slot", "variant"),
                           CameraNode(world, "front", "front"),
                           Reach(world, success_terminates=False, max_episode_steps=2)])
    _, obs, info = env.reset(seed=11)
    for space in (world.state_space, env.action_space, env.observation_space):
        validate_metadata(space)
    assert info["success"].tolist() == [False, False, False]
    assert obs["joints"]["joint_position"].shape == (3, 5)
    assert obs["joints"]["joint_velocity"].shape == (3, 4)
    assert obs["only_ball"]["joint_velocity"].shape == (3, 3)
    assert env.action_space.metadata["actuator_names"] == ("drive",)
    assert obs["front"]["rgb"].shape == (3, 10, 12, 3)
    assert obs["front"]["depth"].shape == (3, 10, 12)
    assert env.observation_space["front"]["depth"].metadata["renderer"].startswith(renderer + ".")
    assert world.roles == ({"physics", "render"} if pairing == "fused" else {"physics"})
    initial = world.state()
    assert set(initial["variant"]) == {"choice", "root_pose", "root_twist"}
    assert "shared.duplicate" not in initial and initial["shared"]["choice"].tolist() == [1, 1, 1]
    assert initial["variant.box"]["active"].tolist() == [True] * 3
    assert initial["variant.arm"]["active"].tolist() == [False] * 3
    mask = np.array([False, True, False])
    world.write_state({"variant.arm": {"active": np.array([True])}}, mask)
    state = world.state()
    assert state["variant"]["choice"].tolist() == [0, 1, 0]
    np.testing.assert_array_equal(state["variant"]["root_pose"][1], state["variant.arm"]["root_pose"][1])

    targets = np.array([[1.], [-1.], [.8]], dtype=np.float32)
    _, reward, terminated, truncated, info = env.step(targets)
    assert info["success"].tolist() == [True, False, True]
    assert reward.tolist() == [1, 0, 1]
    assert not terminated.any() and not truncated.any()
    _, _, _, truncated, _ = env.step(targets)
    assert truncated.all()
    saved = select(world.state())
    packed = select(world.state(mask=mask))
    world.write_state({"arm": {"joint_pos": np.array([[1, 0, 0, 0, .7]])}}, mask=mask)
    world.write_state(packed, mask=mask)
    for entity, fields in saved.items():
        for key, value in fields.items():
            np.testing.assert_array_equal(world.state()[entity][key], value)
    _, reset_obs, _ = env.reset(mask=mask, seed=31)
    assert reset_obs["joints"]["joint_position"].shape == (1, 5)
    np.testing.assert_array_equal(world.state()["arm"]["joint_pos"][~mask], saved["arm"]["joint_pos"][~mask])
    if world.capabilities.masked_reload:
        env.reload(mask=mask, seed=31)
    other = make_world(scene, physics=sim_backend, render=renderer, num_envs=3, seed=91)
    other_env = make_env(other, [])
    other_env.reset()
    assert check_compatible(world.state_space, other.state_space).ok
    other.write_state(saved)
    np.testing.assert_array_equal(other.state()["variant"]["choice"], saved["variant"]["choice"])
    np.testing.assert_array_equal(other.state()["arm"]["actuator_target_pos"], saved["arm"]["actuator_target_pos"])
    env.close()
    other_env.close()


def test_planar_initial_coordinates_through_world_and_nodes(sim_backend, asset_from_ir):
    ir = AssetIR("planar", "base", (Link("base"), Link("platform")), (
        Joint("plane", "planar", "base", "platform"),
    ))
    asset = asset_from_ir(ir)
    scene = SceneSpec(.1, robots=[RobotSpec("default", asset), RobotSpec("explicit", asset,
                                  initial_joint_positions={"plane": Fixed((2., 3., np.pi / 2))})])
    world = make_world(scene, physics=sim_backend, num_envs=2)
    env = make_env(world, [JointStateNode(world, "q", "explicit"),
                           LinkPoseNode(world, "link", "explicit", ["platform"])])
    try:
        _, obs, _ = env.reset()
        np.testing.assert_array_equal(world.state()["default"]["joint_pos"], np.zeros((2, 3)))
        np.testing.assert_allclose(obs["q"]["joint_position"], [[2, 3, np.pi / 2]] * 2)
        np.testing.assert_allclose(obs["link"]["position"], [[[-3, 2, 0]]] * 2, atol=1e-7)
    finally:
        env.close()
