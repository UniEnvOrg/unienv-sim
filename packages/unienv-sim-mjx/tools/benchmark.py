"""Synchronized MJX throughput, first dispatch and persistent compilation cache.

For cold/warm comparison, run twice as separate processes with the same initially
empty --cache directory. Do not run both processes concurrently.
"""
import argparse
import json
from pathlib import Path
from statistics import median
from time import perf_counter

import jax
import numpy as np

from unienv_sim import make_world
from unienv_sim.conformance.scenes import arm_scene, initialize
from unienv_sim.nodes import ActuatorTargetNode, JointStateNode
from unienv_sim_mjx.cache import configure_compilation_cache
from unienv_sim_mjx.nodes import FuncActuatorTargetNode, FuncJointStateNode


def timed(call):
    start = perf_counter()
    out = jax.block_until_ready(call())
    return out, perf_counter() - start


def bench(n, horizon, repeats):
    start = perf_counter()
    world = initialize(make_world(arm_scene(), physics="mjx", num_envs=n, seed=42))
    try:
        init = jax.block_until_ready(world.world_state)
        build = perf_counter() - start
        fw = world.func_world
        obs = JointStateNode(world, "q", "arm")
        targets = ActuatorTargetNode(world, "u", "arm")
        obs.after_reload()
        targets.after_reload()
        obs_fn = FuncJointStateNode(fw, "q", "arm")
        action_fn = FuncActuatorTargetNode(fw, "u", "arm")
        action = jax.device_put(np.broadcast_to(np.array([.2, .25], np.float32), (n, 2)), world.device)

        def stateful():
            world.world_state = init
            for _ in range(horizon):
                targets.set_next_action(action)
                targets.pre_environment_step(world.world_timestep)
                world.step()
                q = obs.get_observation()
            return q

        @jax.jit
        def rollout(state, action):
            def tick(i, carry):
                st, _ = carry
                st, _ = fw.step(action_fn.apply(st, action))
                return st, obs_fn.get_observation(st)
            _, q = jax.lax.fori_loop(0, horizon, tick, (state, obs_fn.get_observation(state)))
            return q

        _, first_step = timed(world.step)
        a, stateful_first = timed(stateful)
        start = perf_counter()
        compiled = rollout.lower(init, action).compile()
        pure_jit = perf_counter() - start
        b, pure_first = timed(lambda: compiled(init, action))
        for key in a:
            np.testing.assert_allclose(a[key], b[key], rtol=2e-4, atol=2e-5, err_msg=key)
        stateful_s, pure_s = [], []
        for _ in range(repeats):
            stateful_s.append(timed(stateful)[1])
            pure_s.append(timed(lambda: compiled(init, action))[1])
        return {"envs": n, "steps": horizon, "build_seconds": build,
                "first_step_seconds": first_step, "first_stateful_rollout_seconds": stateful_first,
                "pure_jit_seconds": pure_jit, "first_pure_execution_seconds": pure_first,
                "stateful_env_steps_per_s": n*horizon/median(stateful_s),
                "pure_env_steps_per_s": n*horizon/median(pure_s)}
    finally:
        world.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", type=Path)
    parser.add_argument("--envs", type=int, nargs="+", default=[1, 64, 1024, 4096])
    parser.add_argument("--steps", type=int, default=128)
    parser.add_argument("--repeats", type=int, default=5)
    args = parser.parse_args()
    if args.steps < 1 or args.repeats < 1 or min(args.envs) < 1:
        parser.error("steps, repeats and envs must be positive")
    print(f"JAX {jax.__version__}; cache: {configure_compilation_cache(args.cache)}; devices: {jax.devices()}", flush=True)
    for n in args.envs:
        print(json.dumps(bench(n, args.steps, args.repeats)), flush=True)
