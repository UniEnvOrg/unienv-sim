"""Always batched: a one-env simulation is N = 1, bridged to unbatched (real-robot) code with UniEnv wrappers."""

import numpy as np

from unienv_interface.wrapper import UnBatchifyWrapper
from unienv_sim import Asset, Pose, RobotSpec, SceneSpec, make_env, make_world
from unienv_sim.nodes import ActuatorTargetNode, JointStateNode

from _paths import ASSETS

scene = SceneSpec(0.02, robots=[RobotSpec("arm", Asset.load(ASSETS / "arm.xml"), base_pose=Pose((0, 0, 0.5)))])


def make(num_envs):
    world = make_world(scene, physics="mujoco", num_envs=num_envs, seed=0)
    return make_env(world, [JointStateNode(world, "q", "arm"), ActuatorTargetNode(world, "targets", "arm")])


env = make(num_envs=1)
_, obs, _ = env.reset(seed=0)
print(env.batch_size, obs["joint_position"].shape, env.action_space.shape)   # 1 (1, 2) (1, 2)

# The same env without the batch axis: the shape real-robot adaptors in UniEnv use
# (batch_size=None), so a policy written for the robot runs on the simulation unchanged.
single = UnBatchifyWrapper(env)
_, obs, _ = single.reset(seed=0)
print(single.batch_size, obs["joint_position"].shape, single.action_space.shape)   # None (2,) (2,)
obs, reward, terminated, truncated, info = single.step(np.array([0.2, 0.1], np.float32))
print(type(reward).__name__, type(terminated).__name__)                           # float bool
single.close()

# Masked resets: a boolean (N,) mask resets only the selected envs.
env = make(num_envs=4)
env.reset(seed=0)
env.step(np.full((4, 2), 0.5, np.float32))
for _ in range(20):
    obs, *_ = env.step(None)                     # None holds the current targets
_, obs, _ = env.reset(mask=np.array([True, False, True, False]))
print(obs["joint_position"].shape)              # (2, 2): only the reset rows
print(env.world.state()["arm"]["joint_pos"].round(2))
env.close()
