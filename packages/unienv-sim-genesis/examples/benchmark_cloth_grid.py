"""Measure one Genesis cloth scene in a fresh process, including engine VRAM.

    CUDA_VISIBLE_DEVICES=1 /usr/bin/time -v python benchmark_cloth_grid.py --envs 64

Repeat with --legacy-grid for the old fixed 0.32 m grid, and compare each batch
size in a separate process. Sample process VRAM externally if a peak, rather
than the warmed steady-state measurement printed here, is required.
"""
import argparse
import json
import os
import statistics
import subprocess
import time

import torch

from unienv_sim import ClothGrid, DeformableMaterial, DeformableSpec, PhysicsSpec, Pose, SceneSpec, make_world
from unienv_sim.conformance.scenes import initialize


def process_vram_mib():
    text = subprocess.check_output(["nvidia-smi", "--query-compute-apps=pid,used_memory",
                                    "--format=csv,noheader,nounits"], text=True)
    return sum(int(mem) for pid, mem in (line.split(",") for line in text.splitlines()) if int(pid) == os.getpid())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--envs", type=int, choices=(64, 256, 1024), default=64)
    parser.add_argument("--legacy-grid", action="store_true")
    args = parser.parse_args()
    cloth = DeformableSpec("cloth", "cloth", ClothGrid((.28, .28), (5, 5)),
                           DeformableMaterial(radius=.003, thickness=.004, youngs_modulus=2e4), Pose((0, 0, 1)))
    scene = SceneSpec(.002, physics=PhysicsSpec(gravity=(0, 0, 0)), deformables=[cloth])
    options = {"pbd": {"hash_grid_res": (.32,) * 3}} if args.legacy_grid else {}
    world = make_world(scene, physics="genesis", device="cuda", options=options, seed=3, num_envs=args.envs)
    try:
        initialize(world)
        for _ in range(4):
            world.step()
        torch.cuda.synchronize()
        times = []
        for _ in range(6):
            start = time.perf_counter()
            for _ in range(10):
                world.step()
            torch.cuda.synchronize()
            times.append((time.perf_counter() - start) * 100)
        pos = world.state()["cloth"]["vertex_pos"].clone()
        for _ in range(20):
            world.step()
        shift = (pos - world.state()["cloth"]["vertex_pos"]).abs().max().item()
        print(json.dumps({"envs": args.envs, "legacy_grid": args.legacy_grid, "step_ms": statistics.median(times),
                          "torch_peak_bytes": torch.cuda.max_memory_allocated(), "process_vram_mib": process_vram_mib(),
                          "zero_gravity_max_displacement_m": shift}), flush=True)
    finally:
        world.close()


if __name__ == "__main__":
    main()
