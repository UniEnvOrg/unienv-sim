"""A first scene on MuJoCo: a Franka FR3 from MuJoCo Menagerie, a floor and a falling cube.

Run headless with MUJOCO_GL=egl (set it before MuJoCo is imported).
"""

import numpy as np

from unienv_sim import (Asset, CameraSpec, Intrinsics, ObjectSpec, Pose, RobotSpec, SceneSpec, Uniform,
                        make_env, make_world)
from unienv_sim.nodes import ActuatorTargetNode, CameraNode, JointStateNode, RootPoseNode, TaskNode, TaskSignals

from _paths import ASSETS, MENAGERIE

fr3 = Asset.load(MENAGERIE / "franka_fr3" / "fr3.xml")
print(fr3.name, [j.name for j in fr3.ir.movable_joints])

scene = SceneSpec(
    control_dt=0.02,
    robots=[RobotSpec("fr3", fr3)],
    objects=[
        ObjectSpec("floor", Asset.load(ASSETS / "floor.xml"), fixed=True),
        # A new cube position per environment, redrawn on every reset. A pose distribution
        # draws flat (x, y, z, qw, qx, qy, qz) rows; here only x and y vary.
        ObjectSpec("cube", Asset.load(ASSETS / "cube.urdf"),
                   pose=Uniform(low=(0.4, -0.2, 0.3, 1, 0, 0, 0), high=(0.6, 0.2, 0.3, 1, 0, 0, 0)),
                   resample_on="reset"),
    ],
    cameras=[CameraSpec("front", resolution=(320, 240), intrinsics=Intrinsics(250, 250, 160, 120),
                        # OpenCV frame (x right, y down, z forward), here looking along -x.
                        pose=Pose((1.8, 0.0, 0.6), (0.5, -0.5, -0.5, 0.5)),
                        outputs={"rgb": None, "depth": None, "seg_link": None})],
)


class CubeOnFloor(TaskNode):
    """Success once the cube has come to rest on the floor.

    Written against the world's array backend (self.backend: NumPy here, PyTorch on Genesis),
    so the same task runs on every backend.
    """

    def evaluate(self, state):
        xp, cube = self.backend, state["cube"]
        resting = (cube["root_pose"][:, 2] < 0.03) & (xp.linalg.vector_norm(cube["root_twist"], axis=1) < 0.05)
        return TaskSignals(reward=xp.astype(resting, xp.default_floating_dtype),
                           terminated=xp.zeros_like(resting), success=resting)


world = make_world(scene, physics="mujoco", num_envs=2, seed=0)   # render defaults to MuJoCo (fused)
env = make_env(world, [
    JointStateNode(world, "fr3_state", entity="fr3"),
    RootPoseNode(world, "cube_pose", entity="cube"),
    ActuatorTargetNode(world, "fr3_targets", entity="fr3", mode="delta"),
    CameraNode(world, "front_cam", camera="front"),
    CubeOnFloor(world, success_terminates=False, max_episode_steps=200),
])

context, obs, info = env.reset(seed=0)               # a seeded first reset rebuilds with that seed
# make_env built the world, so the spaces already exist before the reset.
print(env.action_space.shape, env.action_space.metadata["actuator_names"])
print("cube start:", obs["cube_pose"]["pose"][:, :3])
for _ in range(50):                                   # one second: hold the arm, let the cube fall
    obs, reward, terminated, truncated, info = env.step(np.zeros(env.action_space.shape, np.float32))
print("cube end:  ", obs["cube_pose"]["pose"][:, :3].round(3))
print("success:   ", info["success"])

rgb, depth = obs["front_cam"]["rgb"], obs["front_cam"]["depth"]
print(rgb.shape, rgb.dtype, "depth range (m):", float(depth[np.isfinite(depth)].min()), "..",
      float(depth[np.isfinite(depth)].max()))

from PIL import Image                                  # noqa: E402  (only to save the frame)
Image.fromarray(rgb[0]).save("first_scene_mujoco.png")
env.close()
