"""The browser viewer (viser): a grid of envs, a camera panel and an observation plot."""

import numpy as np

from unienv_sim import Asset, CameraSpec, Intrinsics, Pose, RobotSpec, SceneSpec, make_env, make_world
from unienv_sim.nodes import ActuatorTargetNode, CameraNode, JointStateNode
from unienv_sim.viz import Viewer

from _paths import ASSETS

camera = CameraSpec("front", resolution=(160, 120), intrinsics=Intrinsics(140, 140, 80, 60),
                    pose=Pose((0.2, -1.2, 0.7), (0.7071068, -0.7071068, 0, 0)))
scene = SceneSpec(0.02, robots=[RobotSpec("arm", Asset.load(ASSETS / "arm.xml"), base_pose=Pose((0, 0, 0.5)))],
                  cameras=[camera])
world = make_world(scene, physics="mujoco", num_envs=4, seed=0)
env = make_env(world, [JointStateNode(world, "q", "arm"), ActuatorTargetNode(world, "targets", "arm"),
                       CameraNode(world, "cam", camera="front")])
env.reset(seed=0)

with Viewer(world, env, layout="grid", cameras=["front"],
            plots={"elbow": ("q", "joint_position", 1)}) as viewer:
    print(viewer.url)                            # http://127.0.0.1:<port>; forward it over SSH if remote
    for t in range(100):
        phase = np.sin(t / 10 + np.arange(4))[:, None]
        # tick() steps the env (handling the viewer's reset / pause / step buttons) and updates it.
        world.viz.arrow((0, -0.3, 0.6), (0.3, -0.3, 0.6 + 0.2 * float(phase[0, 0])), mask=np.eye(4, dtype=bool)[0])
        viewer.tick(np.concatenate([phase, -phase], axis=1).astype(np.float32))
