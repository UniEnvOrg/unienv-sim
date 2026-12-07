#!/usr/bin/env python3
"""Time synchronized control steps with and without each sensor, in a dedicated process.

One invocation benchmarks one backend. Run in the sim environment with the same
worktree and GPU selectors as conformance. Results are JSON lines; times cover
physics, the node (if applicable), and observation assembly, but exclude build,
asset I/O, rendering, and warm-up. The baseline has the identical scene.
"""

import argparse
import statistics
import time

from _timing import emit_json_line

from unienv_sim import HostConfig, make_env, make_world
from unienv_sim.conformance.helpers import CASES, sensor_case
from unienv_sim.plugins import backends


def run(backend, count, sensor, impl, warmup, steps, repeats, *, hosted=False, read_state=False):
    scene, params = sensor_case(sensor, backend)
    world = make_world(scene, physics=backend, num_envs=count,
                       physics_host=HostConfig(call_timeout=300.) if hosted else None)
    nodes = [] if impl is None else [CASES[sensor](world, "sensor", impl=impl, **params)]
    env = make_env(world, nodes)
    try:
        env.reset()
        if getattr(world.device, "platform", None) in {"cpu", "gpu", "cuda"}:
            import jax

            def sync():
                jax.block_until_ready(world.world_state)
                jax.effects_barrier()
        elif str(world.device).startswith("cuda"):
            import torch

            def sync():
                torch.cuda.synchronize(world.device)
        else:
            def sync():
                pass
        for _ in range(warmup):
            env.step(None)
        samples = []
        for _ in range(repeats):
            sync()
            start = time.perf_counter_ns()
            for _ in range(steps):
                reading = env.step(None)[0]
                if read_state:
                    world.state()
            if getattr(world.device, "platform", None) in {"cpu", "gpu", "cuda"}:
                jax.block_until_ready(reading)
            sync()
            samples.append((time.perf_counter_ns() - start) / steps / 1000)
        return statistics.median(samples)
    finally:
        env.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("backend", choices=sorted(backends()))
    parser.add_argument("--envs", nargs="+", type=int, default=[1, 1024])
    parser.add_argument("--sensor", nargs="+", choices=CASES, default=list(CASES))
    parser.add_argument("--warmup", type=int, default=100)
    parser.add_argument("--steps", type=int, default=100)
    parser.add_argument("--repeats", type=int, default=5)
    parser.add_argument("--hosted", action="store_true", help="Use a local RPC physics host")
    parser.add_argument("--read-state", action="store_true", help="Also read state on each timed step")
    args = parser.parse_args()
    options = {"hosted": args.hosted, "read_state": args.read_state}
    status = backends()[args.backend]
    role = status.spec.physics
    if role is None or not status.enabled:
        parser.error("select an enabled physics backend")
    if min(args.steps, args.repeats, *args.envs) < 1 or args.warmup < 0:
        parser.error("envs, steps and repeats must be positive, and warmup nonnegative")
    for count in args.envs:
        for sensor in args.sensor:
            impls = {**({"native": status.distribution} if sensor in role.overrides else {}),
                     **({"derived": "generic"} if sensor in role.capabilities.derived_sensors else {})}
            if not impls:
                continue
            baseline = run(args.backend, count, sensor, None, args.warmup, args.steps, args.repeats, **options)
            for computed, impl in impls.items():
                total = run(args.backend, count, sensor, impl, args.warmup, args.steps, args.repeats, **options)
                emit_json_line({"backend": args.backend, "envs": count, "sensor": sensor, "computed": computed,
                                  **options, "baseline_us": baseline, "total_us": total, "delta_us": total - baseline})


if __name__ == "__main__":
    main()
