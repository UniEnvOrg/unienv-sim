"""A task brings its own camera, without editing the caller's SceneSpec."""

from unienv_sim import CameraSpec, Intrinsics, SceneSpec, make_env, make_world
from unienv_sim.nodes import CameraNode


class TaskCamera(CameraNode):
    def __init__(self, world, name):
        super().__init__(world, name, "survey")
        world.scene.add_camera(CameraSpec("survey", (16, 12), Intrinsics(12, 12, 8, 6)), owner=self)


base = SceneSpec(.02)
world = make_world(base, physics="reference")
env = make_env(world, [TaskCamera(world, "task_camera")])
try:
    _, observation, _ = env.reset()
    print("camera:", observation["rgb"].shape)
    print("owner:", world.scene.owners["survey"])
    assert not base.cameras
finally:
    env.close()
