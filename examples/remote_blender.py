"""Render one selected row using MuJoCo locally and Blender in Python 3.13. Set BLENDER_PYTHON to its executable."""
import os
from pathlib import Path

import numpy as np
from unienv_sim import (
    CameraSpec,
    HostConfig,
    Intrinsics,
    ObjectSpec,
    Pose,
    SceneSpec,
    make_world,
)

scene = SceneSpec(
    .02,
    objects=[ObjectSpec("cube", Path(__file__).parent / "assets/cube.urdf", fixed=True,
                        pose=Pose((0., 0., 1.4)))],
    cameras=[CameraSpec("front", (96, 72), Intrinsics(90., 90., 47.5, 35.5),
                        outputs={"rgb": "blender.cycles", "depth": None, "seg_link": None})],
)
mask = np.array([True, False, False])
world = make_world(scene, physics="mujoco", render="blender", num_envs=3, render_mask=mask,
                   render_host=HostConfig(interpreter=os.environ["BLENDER_PYTHON"]))
try:
    world.reload()
    world.reload_stage2()
    world.after_reload()
    frame = world.render_pipeline.render(["front"])["front"]
    for key in ("rgb", "depth", "seg_link"):
        print(f"{key}: {frame[key].shape} {frame[key].dtype}")
    print("Rendered rows:", world.render_pipeline.output_metadata("front", "rgb")["render_env_ids"])
finally:
    world.close()
