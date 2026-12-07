"""End-effector control of a Franka FR3 on MuJoCo with the standard EEF controller."""

import numpy as np

from unienv_sim import Asset, RobotSpec, SceneSpec, make_env, make_world
from unienv_sim.controllers import EEFPoseController, NumpyDampedLeastSquaresIK
from unienv_sim.nodes import LinkPoseNode

from _paths import MENAGERIE

ready = dict(zip([f"fr3_joint{i}" for i in range(1, 8)], [0, -0.785, 0, -2.356, 0, 1.571, 0.785]))
scene = SceneSpec(0.02, robots=[RobotSpec("fr3", Asset.load(MENAGERIE / "franka_fr3" / "fr3.xml"),
                                          initial_joint_positions=ready)])
world = make_world(scene, physics="mujoco", num_envs=2, seed=0)

# Absolute poses of the Menagerie attachment site in the robot's base frame, as xyz + wxyz.
# MuJoCo has no built-in IK, so the portable solver is the default (PyRoki if installed,
# else NumPy damped least squares). The NumPy solver is passed here to skip JAX compilation.
eef = EEFPoseController(world, "eef", "fr3", "attachment_site", mode="absolute", frame="base",
                        rotation="quat_wxyz", solver=NumpyDampedLeastSquaresIK())
tcp = LinkPoseNode(world, "tcp", "fr3", "attachment_site", frame="base")
env = make_env(world, [eef, tcp])          # one action node: env.step takes the EEF array

_, obs, _ = env.reset(seed=0)
print(env.action_space.shape)              # (2, 7): xyz + wxyz per env
meta = env.action_space.metadata
print({key: meta[key] for key in ("control", "mode", "frame", "rotation", "solver")})

start = np.concatenate([obs["position"][:, 0], obs["orientation"][:, 0]], axis=1)
target = start.copy()
target[0, 0] += 0.10                       # env 0: 10 cm forward
target[1, 2] -= 0.10                       # env 1: 10 cm down
for _ in range(100):                       # two seconds at 50 Hz
    obs, reward, terminated, truncated, info = env.step(target.astype(np.float32))

error = np.linalg.norm(obs["position"][:, 0] - target[:, :3], axis=1)
print("tracking error (mm):", (1000 * error).round(1))   # the PD servos sag a few mm under gravity
residual = info["eef"]["position_error"].max()
print(f"IK residual (m): {residual:.0e}", "unreachable:", info["eef"]["unreachable"])
env.close()
