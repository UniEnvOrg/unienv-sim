#!/usr/bin/env python3
"""Benchmark native-only capture versus portable reads; exclude compile and I/O."""
import argparse
import json
from dataclasses import replace
from statistics import median
from time import perf_counter_ns

import numpy as np
from unienv_sim import make_env, make_world
from unienv_sim.conformance.scenes import arm_scene, contact_scene
from unienv_sim.plugins import resolve_component


def nbytes(state):
    return sum(nbytes(v) if isinstance(v, dict) else int(np.prod(v.shape)) * v.dtype.itemsize
               for v in state.values())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('backend', choices=['mujoco', 'mjwarp', 'mjx', 'isaaclab-newton', 'genesis'])
    parser.add_argument('--native-contact', action='store_true', help='Use the MuJoCo opt-in dense contact sensor')
    parser.add_argument('--device', help='Override the backend physics device (for example cpu or cuda)')
    parser.add_argument('--num-envs', default=32, type=int)
    parser.add_argument('--steps', default=250, type=int)
    parser.add_argument('--repeats', default=3, type=int)
    args = parser.parse_args()
    scene = replace(contact_scene(), robots=arm_scene().robots)
    world = make_world(scene, physics=args.backend, num_envs=args.num_envs, device=args.device)
    if args.native_contact and args.backend != 'mujoco':
        parser.error('--native-contact is the MuJoCo opt-in')
    touch = resolve_component(args.backend, 'Contact')(world, 'touch', 'box',
                                                      **({'native_force': True} if args.native_contact else {}))
    env = make_env(world, [touch])

    def sync(last=None):
        if args.backend in {'mjwarp', 'isaaclab-newton', 'genesis'}:
            import torch
            if str(world.device).startswith("cuda"):
                torch.cuda.synchronize(world.device)
        elif args.backend == 'mjx' and last is not None:
            import jax
            jax.block_until_ready(last)

    def interval(label):
        last = None
        sync()
        then = perf_counter_ns()
        for _ in range(args.steps):
            if label == 'restore_and_portable':
                world.write_native_state(example)
                last = world.state()
            else:
                world.step()
                last = world.native_state() if label == 'step_and_native' else world.state()
        sync(last)
        return (perf_counter_ns() - then) / args.steps / 1000

    try:
        env.reset()
        for _ in range(35):
            world.step()
        example = world.native_state()
        portable_bytes = nbytes(world.state()) // args.num_envs
        native_batch_bytes = nbytes(example)
        native_bytes = native_batch_bytes / args.num_envs if args.backend == "genesis" else native_batch_bytes // args.num_envs
        labels = ['step_and_portable', 'step_and_native', 'restore_and_portable']
        times = {label: [] for label in labels}
        for label in labels:
            interval(label)  # warm the device path before measuring
        for i in range(args.repeats):
            for label in labels[i % len(labels):] + labels[:i % len(labels)]:
                times[label].append(round(interval(label), 2))
        print(json.dumps({"backend": args.backend, "envs": args.num_envs, "steps": args.steps, "device": str(world.device),
                          "engine_versions": world.native_state_space.metadata.to_dict()["engine_versions"],
                          "native_bytes": native_bytes, "native_batch_bytes": native_batch_bytes, "portable_bytes": portable_bytes,
                          "microseconds": {k: median(v) for k, v in times.items()}, "samples": times}, default=str))
    finally:
        env.close()


if __name__ == '__main__':
    main()
