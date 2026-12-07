#!/usr/bin/env python3
"""Benchmark deformables with and without a fresh canonical state read (no CPU copies)."""
import argparse
import json
from pathlib import Path
from statistics import median
from time import perf_counter

import torch

from unienv_sim import ClothGrid, DeformableMaterial, DeformableSpec, ParticleBlock
from unienv_sim import PhysicsSpec, Pose, SceneSpec, VolumeGrid, make_world
from unienv_sim.conformance.scenes import initialize


FIXTURES = {
    "cloth": "5x5 (25 vertices) PBD or flex cloth",
    "volume": "2x2x2 (8 vertices) FEM or flex volume",
    "liquid": "64 fixed slots, all active; SPH liquid",
    "granular": "64 fixed slots, all active; MPM sand, 10 cells/m, 1.0 m cubic domain",
}


def benchmark(batch, steps, repetitions, backend="mjwarp", fixture="cloth", device="cuda"):
    opts = {}
    mat = DeformableMaterial(radius=.003, thickness=.004, youngs_modulus=2e4)
    pose = Pose((0, 0, 1))
    if fixture == "cloth":
        soft = DeformableSpec("soft", "cloth", ClothGrid((.28, .28), (5, 5)), mat, pose)
    elif fixture == "volume":
        soft = DeformableSpec("soft", "volume", VolumeGrid((.14, .14, .14), (2, 2, 2)), mat, pose)
    else:
        mat = DeformableMaterial(radius=.02, youngs_modulus=1e4)
        soft = DeformableSpec("soft", "particles", ParticleBlock((.14, .14, .14)), mat, pose,
                              max_particles=64, particle_kind=fixture)
        if fixture == "granular":
            opts["mpm"] = {"grid_density": 10, "lower_bound": (-.5, -.5, .5), "upper_bound": (.5, .5, 1.5)}
    scene = SceneSpec(.002, physics=PhysicsSpec(gravity=(0, 0, 0)), deformables=[soft])
    world = make_world(scene, physics=backend, options=opts, device=device, num_envs=batch, seed=0)
    try:
        initialize(world)
        for _ in range(10):
            world.step()
            world.state()

        def run(read):
            world.reset()
            torch.cuda.synchronize(world.device)
            start = perf_counter()
            dispatch = 0.
            for _ in range(steps):
                world.step()
                if read:
                    before = perf_counter()
                    world.state()
                    dispatch += perf_counter() - before
            torch.cuda.synchronize(world.device)
            return (perf_counter() - start) / steps, dispatch / steps

        timings = [tuple(run(read) for read in (False, True)) for _ in range(repetitions)]
        step = median(before[0] for before, _ in timings)
        step_read = median(after[0] for _, after in timings)
        return {"environments": batch, "batch_steps_s": 1/step, "env_steps_s": batch/step,
                "step_us": step*1e6, "step_and_state_us": step_read*1e6,
                "incremental_state_us": median(b[0]-a[0] for a, b in timings)*1e6,
                "state_host_dispatch_us": median(b[1] for _, b in timings)*1e6,
                "gpu": torch.cuda.get_device_name(world.device)}

    finally:
        world.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--backend", choices=("genesis", "mjwarp"), default="mjwarp")
    parser.add_argument("--fixture", choices=FIXTURES, default="cloth")
    parser.add_argument("--device", default="cuda", help="CUDA device for this probe")
    parser.add_argument("--batch", type=int, nargs="+", default=[1, 64, 1024])
    parser.add_argument("--steps", type=int, default=500)
    parser.add_argument("--repetitions", type=int, default=5)
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()
    if min(*args.batch, args.steps, args.repetitions) < 1:
        parser.error("batch, steps and repetitions must be positive")
    if args.backend == "mjwarp" and args.fixture in {"liquid", "granular"}:
        parser.error("MJWarp does not simulate particles")
    rows = []
    for batch in args.batch:
        row = benchmark(batch, args.steps, args.repetitions, args.backend, args.fixture, args.device)
        print(row, flush=True)
        rows.append(row)
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps({"backend": args.backend, "fixture": FIXTURES[args.fixture],
                                      "conditions": "zero gravity; no rigid obstacles, renderer or CPU copies",
                                      "steps": args.steps, "repetitions": args.repetitions, "results": rows}, indent=2)+"\n")


if __name__ == "__main__":
    main()
