"""Verify a portable physics world and a separately hosted Isaac RTX renderer."""
import argparse

import numpy as np

from unienv_sim import HostConfig, make_world
from unienv_sim.conformance.scenes import host, initialize
from unienv_sim.conformance.test_render import _projection_scene


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--kit-python", required=True, help="Python in the Isaac Sim / Kit environment")
    parser.add_argument("--physics", default="mujoco", choices=("mujoco", "isaaclab-newton"))
    args = parser.parse_args()
    scene = _projection_scene("isaaclab.rtx", ["depth", "seg_visual"])
    world = make_world(scene, physics=args.physics, render="isaaclab", num_envs=2,
                       render_host=HostConfig(interpreter=args.kit_python, startup_timeout=450.))
    try:
        initialize(world)
        for _ in range(3):
            world.step()
        mask = [False, True]
        pipe = world.render_pipeline
        frames = pipe.render(["camera"], mask=mask)["camera"]
        depth, labels = host(frames["depth"]), host(frames["seg_visual"])
        assert depth.shape == labels.shape == (1, 80, 112)
        assert np.isfinite(depth).any() and set(np.unique(labels)) >= {0, 1}
        pipe.set_camera_pose("camera", [[.05, 0., 0., 1., 0., 0., 0.]], mask)
        moved = pipe.render(["camera"], mask=mask)["camera"]["seg_visual"]
        assert np.any(host(moved) != labels)
        print(f"PASS {args.physics} + hosted Isaac RTX: masked depth, visual IDs and live camera pose")
    finally:
        world.close()


if __name__ == "__main__":
    main()
