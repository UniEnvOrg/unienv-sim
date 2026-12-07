"""Physics and render roles: fused (one backend), paired (two backends), and per-output renderers."""

import numpy as np

from unienv_sim import Asset, CameraSpec, Intrinsics, Pose, RobotSpec, SceneSpec, make_env, make_world
from unienv_sim.nodes import CameraNode

from _paths import ASSETS

front = Pose((0.2, -1.2, 0.7), (0.7071068, -0.7071068, 0, 0))
camera = CameraSpec("front", resolution=(96, 64), intrinsics=Intrinsics(80, 80, 48, 32), pose=front,
                    outputs={"rgb": None, "depth": None, "seg_link": None})
scene = SceneSpec(0.02, robots=[RobotSpec("arm", Asset.load(ASSETS / "arm.xml"), base_pose=Pose((0, 0, 0.5)))],
                  cameras=[camera])


def first_frame(world):
    env = make_env(world, [CameraNode(world, "cam", camera="front")])
    _, obs, _ = env.reset(seed=0)
    # With a single observation node, obs is that node's observation (no "cam" level).
    meta = {key: env.observation_space[key].metadata["renderer"] for key in obs}
    env.close()
    return obs, meta


# Fused: MuJoCo simulates and renders its own scene; no state is copied.
frames, meta = first_frame(make_world(scene, physics="mujoco", num_envs=2))
print("fused:", meta)

# Paired: MuJoCo physics, rendered by a separate render-only backend. The renderer gets
# link poses through sync() only when a camera is due, and only for render_mask envs.
world = make_world(scene, physics="mujoco", render="reference-camera", num_envs=2,
                   render_mask=np.array([True, False]))
frames, meta = first_frame(world)
print("paired:", meta, frames["depth"].shape)

# Per output: each camera output can name its own renderer, "<backend>" or "<backend>.<variant>".
mixed = CameraSpec("front", resolution=(96, 64), intrinsics=Intrinsics(80, 80, 48, 32), pose=front,
                   outputs={"rgb": "mujoco.gl", "depth": "mujoco.gl", "seg_link": "reference-camera"})
scene.cameras = [mixed]
frames, meta = first_frame(make_world(scene, physics="mujoco", num_envs=2))
print("mixed:", meta)

# Roles are checked from the declarations before any simulator is imported.
for physics, options in (("reference-camera", None), ("mujoco", {"timestep": 0.003})):
    try:
        make_world(scene, physics=physics, num_envs=2, options=options).freeze_scene()
    except ValueError as error:
        print("ValueError:", error)
