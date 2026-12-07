"""Opt-in debug drawing: MuJoCo's native separate pass, and the depth-aware overlay."""

import numpy as np
from PIL import Image

from unienv_sim import Asset, CameraSpec, Intrinsics, Pose, RobotSpec, SceneSpec, make_env, make_world
from unienv_sim.nodes import CameraNode

from _paths import ASSETS

front = Pose((0.2, -1.2, 0.7), (0.7071068, -0.7071068, 0, 0))


def scene(rgb_debug):
    camera = CameraSpec("front", resolution=(160, 120), intrinsics=Intrinsics(140, 140, 80, 60), pose=front,
                        outputs={"rgb": None, "depth": None, "rgb_debug": rgb_debug})
    return SceneSpec(0.02, robots=[RobotSpec("arm", Asset.load(ASSETS / "arm.xml"), base_pose=Pose((0, 0, 0.5)))],
                     cameras=[camera])


for physics, rgb_debug in (("mujoco", None), ("reference", "overlay")):
    # None: the default renderer's separate debug pass if it has one (MuJoCo), else the overlay.
    world = make_world(scene(rgb_debug), physics=physics, num_envs=2)
    env = make_env(world, [CameraNode(world, "cam", camera="front")])
    _, obs, _ = env.reset(seed=0)

    # Persistent drawings stay until cleared; masks select envs (here only env 0).
    goal = np.array([0.45, 0.0, 0.85])
    world.viz.sphere(goal, 0.03, color=(0, 0.8, 0.2, 1), mask=np.array([True, False]),
                     persistent=True, name="goal")
    world.viz.frame(Pose((0, 0, 0.5)), scale=0.2, persistent=True, name="base")
    world.viz.arrow((0, -0.3, 0.6), (0.4, -0.3, 0.6), color=(1, 0.2, 0.1, 1), width=0.01, persistent=True)

    obs, *_ = env.step(None)
    changed = (obs["rgb_debug"] != obs["rgb"]).any(axis=-1)
    print(physics, env.observation_space["rgb_debug"].metadata["renderer"],
          "debug pixels per env:", changed.reshape(2, -1).sum(axis=1))
    Image.fromarray(np.concatenate([obs["rgb"][0], obs["rgb_debug"][0]], axis=1)).save(f"debug_{physics}.png")
    world.viz.clear("goal")                 # remove one named drawing; clear() removes all
    env.close()

# Without a consumer (a viewer, an rgb_debug output or a subscription), viz calls do nothing.
world = make_world(SceneSpec(0.02), physics="reference")
print("enabled:", world.viz.enabled)
unsubscribe = world.viz.subscribe()         # e.g. a native window that reads world.viz.primitives()
world.viz.points(np.zeros((5, 3)), name="probe")
print("enabled:", world.viz.enabled, [p.kind for p in world.viz.primitives()])
world.viz.end_frame()                       # transient drawings last one control frame
unsubscribe()
print("enabled:", world.viz.enabled)
