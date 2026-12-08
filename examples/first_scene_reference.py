"""A first scene on the in-memory reference backend: no simulator needed."""

import numpy as np

from unienv_sim import Asset, CameraSpec, Intrinsics, Pose, RobotSpec, SceneSpec, make_env, make_world
from unienv_sim.assets import Actuator, AssetIR, Box, Frame, Inertial, Joint, JointLimits, Link, VisualGeom
from unienv_sim.nodes import ActuatorTargetNode, CameraNode, JointStateNode, TaskNode, TaskSignals

# A two-link arm authored directly as asset IR. Files work too: Asset.load("arm.urdf").
bar = Box((0.28, 0.05, 0.05))
arm_ir = AssetIR(
    name="arm", root="base",
    links=(
        Link("base", visuals=(VisualGeom("pedestal", Box((0.16, 0.16, 0.16))),)),
        Link("upper", Inertial(0.5), (VisualGeom("upper_bar", bar, Pose((0.14, 0, 0))),)),
        Link("lower", Inertial(0.3), (VisualGeom("lower_bar", bar, Pose((0.14, 0, 0))),)),
    ),
    joints=(
        Joint("shoulder", "revolute", "base", "upper", Pose((0, 0, 0.15)), axis=(0, 1, 0),
              limits=JointLimits(-1.0, 1.0)),
        Joint("elbow", "revolute", "upper", "lower", Pose((0.28, 0, 0)), axis=(0, 1, 0),
              limits=JointLimits(-1.4, 1.4)),
    ),
    frames=(Frame("tcp", "lower", Pose((0.28, 0, 0))),),
    actuators=(
        Actuator("raise", "shoulder", "position", kp=50.0, kd=3.0),
        Actuator("bend", "elbow", "position", kp=14.0, kd=1.5),
    ),
)

scene = SceneSpec(
    control_dt=0.02,
    robots=[RobotSpec("arm", Asset(arm_ir), base_pose=Pose((0, 0, 0.5)))],
    cameras=[CameraSpec("front", resolution=(64, 48), intrinsics=Intrinsics(60, 60, 32, 24),
                        # OpenCV camera frame: looking along +y at the arm, x right, y down.
                        pose=Pose((0.2, -1.2, 0.7), (0.7071068, -0.7071068, 0, 0)),
                        outputs={"rgb": None, "depth": None, "seg_link": None})],
)


class ElbowBent(TaskNode):
    """Success once the elbow is bent past 0.5 rad."""

    def evaluate(self, state):
        bent = state["arm"]["joint_pos"][:, 1] > 0.5
        return TaskSignals(reward=bent.astype(np.float32), terminated=np.zeros_like(bent), success=bent)


world = make_world(scene, physics="reference", num_envs=4, seed=0)
env = make_env(world, [
    JointStateNode(world, "arm_state", entity="arm"),
    ActuatorTargetNode(world, "arm_targets", entity="arm"),   # absolute joint position targets
    CameraNode(world, "front_cam", camera="front"),
    ElbowBent(world, max_episode_steps=50),
])

context, obs, info = env.reset(seed=0)
print(sorted(obs))                                  # ['arm_state', 'front_cam']
print(obs["arm_state"]["joint_position"].shape)     # (4, 2): always batched
print(obs["front_cam"]["rgb"].shape, obs["front_cam"]["depth"].dtype)

action = np.array([[0.3, 0.8]] * 4, dtype=np.float32)   # shoulder, elbow targets in rad
obs, reward, terminated, truncated, info = env.step(action)
print(obs["arm_state"]["joint_position"][0])        # the reference backend reaches targets in one step
print(info["success"])                              # promoted from the task node: [ True  True  True  True]
# Segmentation ids map to entity / link names through the observation space metadata.
labels = env.observation_space["front_cam"]["seg_link"].metadata["labels"]
seen = np.unique(obs["front_cam"]["seg_link"][0])
print({int(i): labels[int(i)] for i in seen})    # {0: 'background', 1: 'arm/base', ...}
env.close()
