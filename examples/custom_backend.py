"""Register the teleport backend at runtime and use it like any other backend."""

import numpy as np

from unienv_sim import Asset, Pose, RobotSpec, SceneSpec, make_env, make_world
from unienv_sim.nodes import ActuatorTargetNode, JointStateNode, LinkPoseNode
from unienv_sim.plugins import backends, register
from unienv_sim.state import check_compatible

from _paths import ASSETS
from teleport_backend import BACKEND

register(BACKEND)                       # for experiments; packages use an entry point instead
status = backends()["teleport"]
print(status.distribution, status.enabled)     # unregistered True

scene = SceneSpec(0.02, robots=[RobotSpec("arm", Asset.load(ASSETS / "arm.xml"), base_pose=Pose((0, 0, 0.5)))])
world = make_world(scene, physics="teleport", num_envs=2)

# Every generic node works on top of the World. The backend does not fill body_pose,
# so LinkPoseNode gets link poses from the core's forward kinematics.
env = make_env(world, [JointStateNode(world, "q", "arm"), ActuatorTargetNode(world, "targets", "arm"),
                       LinkPoseNode(world, "tcp", "arm", "tcp")])
_, obs, _ = env.reset(seed=0)
print("tcp at reset:", obs["tcp"]["position"][0, 0].round(3))
obs, *_ = env.step(np.array([[0.0, 0.0], [0.5, -0.5]], np.float32))   # actuator order: bend, raise
print("joints:", obs["q"]["joint_position"].round(3).tolist())
print("tcp:   ", obs["tcp"]["position"][:, 0].round(3).tolist())

# Its state space agrees with MuJoCo's, so states transfer both ways.
mujoco = make_world(scene, physics="mujoco", num_envs=2)
mujoco.reload(); mujoco.reload_stage2(); mujoco.after_reload()
print("teleport -> mujoco:", check_compatible(world.state_space, mujoco.state_space).ok)
env.close()
mujoco.close()
