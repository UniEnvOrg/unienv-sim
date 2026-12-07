#!/usr/bin/env python3
"""Measure warm cuRobo requests with results materialized on the client."""
import argparse
from statistics import median
from time import perf_counter

import numpy as np
from _timing import emit_json_line

from unienv_sim import HostConfig, make_env, make_world
from unienv_sim.conformance.planning_case import planning_case
from unienv_sim.planning import CuRoboPlanner


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--envs", type=int, nargs="+", default=[1, 8, 32, 128])
    p.add_argument("--requests", type=int, default=7)
    p.add_argument("--host-python", help="Use this interpreter for separate-process planning")
    p.add_argument("--method", choices=("plan", "mpc"), nargs="+", default=["plan", "mpc"])
    p.add_argument("--no-cuda-graph", action="store_true")
    args = p.parse_args()
    if min(args.requests, *args.envs) < 1:
        p.error("environment and request counts must be positive")
    config = HostConfig(interpreter=args.host_python, call_timeout=300.) if args.host_python else None
    for count in args.envs:
        world = make_world(planning_case(), physics="mujoco", num_envs=count)
        env = make_env(world, [])
        try:
            env.reset()
            with CuRoboPlanner(world, "robot", "tcp", host=config, cuda_graph=not args.no_cuda_graph) as service:
                for mode in args.method:
                    goal = np.tile([.42 if mode == "plan" else -.42, .12], (count, 1)).astype(np.float32)
                    goal[1::2, 1] *= -1
                    solve = getattr(service, mode)
                    for _ in range(2):
                        solve(goal, frame="joint")
                    times, successes = [], []
                    for _ in range(args.requests):
                        start = perf_counter()
                        out = solve(goal, frame="joint")
                        times.append((perf_counter() - start) * 1000)
                        successes.append(float(out.success.mean()))
                    emit_json_line({"envs": count, "method": mode, "hosted": bool(config),
                                      "median_ms": median(times), "success_fraction": min(successes)})
        finally:
            env.close()


if __name__ == "__main__":
    main()
