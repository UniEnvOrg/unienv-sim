#!/usr/bin/env python3
"""Time one visual-to-link gather on each renderer's actual int32 output array.

Build and render once per case, then time only the warmed gather (including its
output allocation, excluding renderer readback, state sync and LUT creation).
Run each renderer in a fresh process with CUDA_VISIBLE_DEVICES and MUJOCO_GL set.
"""
import argparse
from statistics import median
from time import perf_counter_ns

import numpy as np

from _timing import emit_json_line

from unienv_sim import CameraSpec, Intrinsics, ObjectSpec, Pose, SceneSpec, make_world
from unienv_sim.conformance.scenes import asset, initialize
from unienv_sim.world.segmentation import gather_ids


def time_gather(image, lut, samples):
    if isinstance(image, np.ndarray):
        for _ in range(10):
            gather_ids(lut, image)
        us = []
        for _ in range(samples):
            start = perf_counter_ns()
            gather_ids(lut, image)
            us.append((perf_counter_ns() - start) / 1000)
        return median(us), "numpy/cpu"

    import torch

    lut = torch.as_tensor(lut, device=image.device)
    for _ in range(10):
        gather_ids(lut, image)
    torch.cuda.synchronize(image.device)
    intervals = [(torch.cuda.Event(enable_timing=True), torch.cuda.Event(enable_timing=True)) for _ in range(samples)]
    for start, end in intervals:
        start.record()
        gather_ids(lut, image)
        end.record()
    intervals[-1][1].synchronize()
    return median(1000 * start.elapsed_time(end) for start, end in intervals), torch.cuda.get_device_name(image.device)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("renderer", choices=("mujoco.gl", "mujoco.filament", "mjwarp.raytrace", "genesis.raster", "genesis.batch"))
    parser.add_argument("--samples", type=int, default=60)
    args = parser.parse_args()
    if args.samples < 1:
        parser.error("--samples must be positive")
    backend, _ = args.renderer.split(".")
    for n in (1, 64):
        for w, h in ((320, 240), (640, 480)):
            scene = SceneSpec(.02, objects=[ObjectSpec("box", asset("box.urdf"), fixed=True, pose=Pose((0., 0., 1.8)))],
                              cameras=[CameraSpec("camera", (w, h), Intrinsics(h, h, w / 2, h / 2),
                                                  outputs={"seg_visual": args.renderer})])
            world = make_world(scene, physics=backend, num_envs=n)
            try:
                initialize(world)
                image = world.render_pipeline.render(["camera"])["camera"]["seg_visual"]
                lut = world.segmentation.lookups["visual", "link"]
                elapsed, device = time_gather(image, lut, args.samples)
                emit_json_line(dict(renderer=args.renderer, device=device, envs=n, width=w, height=h,
                                      median_us=round(elapsed, 2), samples=args.samples))
            finally:
                world.close()


if __name__ == "__main__":
    main()
