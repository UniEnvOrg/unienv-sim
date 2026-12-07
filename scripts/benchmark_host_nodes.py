"""Compare the same generic action and observations on task CPU vs MuJoCo host CPU."""
import argparse
from collections import Counter
import json
from statistics import median
from time import perf_counter_ns

import numpy as np

from unienv_sim import HostConfig, HostNode, make_env, make_world
from unienv_sim.conformance.scenes import arm_scene
from unienv_sim.nodes import ActuatorTargetNode, JointStateNode, LinkPoseNode


def measure(n, hosted, steps, trials, threads):
    world = make_world(arm_scene(), physics='mujoco', physics_host=HostConfig(), num_envs=n,
                       options={'timestep': .02, 'threads': threads}, seed=42)
    env = None
    try:
        if hosted:
            nodes = [HostNode('actuator_target', 'act', {'entity': 'arm', 'mode': 'delta'}),
                     HostNode('joint_state', 'joints', {'entity': 'arm'}),
                     HostNode('link_pose', 'link', {'entity': 'arm', 'links': ['lower']})]
        else:
            nodes = [ActuatorTargetNode(world, 'act', 'arm', mode='delta', impl='generic'),
                     JointStateNode(world, 'joints', 'arm', impl='generic'),
                     LinkPoseNode(world, 'link', 'arm', ['lower'], impl='generic')]
        env = make_env(world, nodes)
        calls = Counter()
        call = world._session.call

        def counted(op, *args, **kwargs):
            calls[op] += 1
            return call(op, *args, **kwargs)

        world._session.call = counted
        action = np.zeros((n, 2), dtype=np.float32)
        samples = []
        for _ in range(trials):
            env.reset()
            for _ in range(8):
                env.step(action)
            calls.clear()
            start = perf_counter_ns()
            for _ in range(steps):
                env.step(action)
            samples.append((perf_counter_ns() - start) / (steps * 1e6))
        return dict(median_ms=median(samples), trial_ms=samples,
                    calls_per_step={op: count / steps for op, count in sorted(calls.items())})
    finally:
        (env or world).close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--steps', type=int, default=80)
    parser.add_argument('--trials', type=int, default=3)
    parser.add_argument('--threads', type=int, default=4)
    args = parser.parse_args()
    from importlib.metadata import version

    print(json.dumps({'backend': 'mujoco', 'mujoco': version('mujoco'), 'steps': args.steps,
        'threads': args.threads, 'rows': {n: {label: measure(n, hosted, args.steps, args.trials, args.threads)
                    for label, hosted in [('client', False), ('host', True)]} for n in (1, 1024)}}, indent=2))


if __name__ == '__main__':
    main()
