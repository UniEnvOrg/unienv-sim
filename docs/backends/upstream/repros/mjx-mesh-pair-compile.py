#!/usr/bin/env python3
"""Measure cold, standalone MJX-JAX collision compilation under a Linux RSS guard."""

import argparse
import json
import math
import os
from pathlib import Path
import signal
import subprocess
import sys
import time


def _work(args):
    # No UniEnv imports. CPU and cache policy are set by the parent before import.
    import jax
    import mujoco
    from mujoco import mjx
    from mujoco.mjx._src import collision_driver

    origin = time.monotonic()

    def emit(phase, **values):
        print(json.dumps(dict(phase=phase, elapsed_s=round(time.monotonic() - origin, 3), **values)), flush=True)

    if args.model:
        host = mujoco.MjModel.from_binary_path(args.model)
    else:
        # A convex, non-symmetric point cloud shared by every geom. Under
        # --shared every geom uses one mesh ID. Otherwise each geom has an
        # independent MJCF mesh ID with *identical* vertex values and counts.
        # This isolates the effect of IDs from shape, vertex count and slots.
        vertices = []
        for i in range(args.vertices):
            z = 1 - 2 * (i + .5) / args.vertices
            r, angle = math.sqrt(1 - z*z), i * math.pi * (3 - math.sqrt(5))
            vertices.extend((.03*r*math.cos(angle), .027*r*math.sin(angle), .02*z))
        xyz = ' '.join(f'{v:.12g}' for v in vertices)
        meshes = ''.join(f'<mesh name="h{i}" vertex="{xyz}"/>' for i in range(1 if args.shared else args.hulls))
        # Keep non-welded sibling bodies to retain all n(n−1)/2 pairs.
        bodies = ''.join(f'<body pos="{i*.04} 0 0"><joint type="slide" axis="1 0 0"/>'
                         f'<geom type="mesh" mesh="h{0 if args.shared else i}"/></body>'
                         for i in range(args.hulls))
        host = mujoco.MjModel.from_xml_string(f'<mujoco><asset>{meshes}</asset><worldbody>{bodies}</worldbody></mujoco>')

    groups = collision_driver._geom_groups(host)  # Read-only statistics; not used to alter the model.
    pairs = sum(map(len, groups.values()))
    emit('model', mujoco=mujoco.__version__, jax=jax.__version__, pairs=pairs, groups=len(groups),
         slots=len(collision_driver.make_condim(host)))
    model = mjx.put_model(host, impl='jax')
    data = mjx.make_data(host, impl='jax')
    data = jax.block_until_ready(mjx.kinematics(model, data))
    if not args.step:
        # Read only contact results; no solver stages in this executable.
        operation = jax.jit(lambda d: mjx.collision(model, d)._impl.contact)
    else:
        operation = jax.jit(lambda d: mjx.step(model, d))
    emit('lower start')
    lowered = operation.lower(data)
    emit('compile start')
    compiled = lowered.compile()
    emit('execute start')
    jax.block_until_ready(compiled(data))
    emit('execute complete')


def _rss(pid):
    try:
        for line in Path(f'/proc/{pid}/status').read_text().splitlines():
            if line.startswith('VmRSS:'):
                return int(line.split()[1]) * 1024
    except FileNotFoundError:
        pass
    return 0


def _guard(args):
    env = {**os.environ, 'CUDA_VISIBLE_DEVICES': '', 'NVIDIA_VISIBLE_DEVICES': 'void',
           'JAX_PLATFORMS': 'cpu', 'MUJOCO_GL': 'disable',
           'JAX_ENABLE_COMPILATION_CACHE': 'false', 'XLA_PYTHON_CLIENT_PREALLOCATE': 'false',
           'OMP_NUM_THREADS': '1', 'OPENBLAS_NUM_THREADS': '1'}
    start = time.monotonic()
    peak, stopped = 0, None
    child = subprocess.Popen([sys.executable, str(Path(__file__).resolve()), *sys.argv[1:], '--worker'],
                             env=env, start_new_session=True)
    try:
        while child.poll() is None:
            rss = _rss(child.pid)
            peak = max(rss, peak)
            if rss >= args.rss_gb * 1e9 or time.monotonic() - start >= args.seconds:
                stopped = 'rss_guard' if rss >= args.rss_gb * 1e9 else 'deadline'
                break
            time.sleep(.1)
    finally:
        if child.poll() is None:
            os.killpg(child.pid, signal.SIGTERM)
            try:
                child.wait(timeout=3)
            except subprocess.TimeoutExpired:
                os.killpg(child.pid, signal.SIGKILL)
                child.wait()
    print(json.dumps(dict(phase='supervisor', peak_rss_bytes=peak, stopped=stopped, exit=child.returncode,
                          elapsed_s=round(time.monotonic() - start, 3))), flush=True)
    return 124 if stopped else child.returncode


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--hulls', type=int, default=8)
    parser.add_argument('--vertices', type=int, default=32)
    parser.add_argument('--shared', action='store_true', help='reuse one mesh ID for all synthetic geoms')
    parser.add_argument('--model', help='optional MuJoCo 4.1 MJB to use instead of the synthetic scene')
    parser.add_argument('--step', action='store_true', help='compile full step, not just collision')
    parser.add_argument('--rss-gb', type=float, default=22.5, help='decimal GB (leave guard headroom)')
    parser.add_argument('--seconds', type=float, default=720.)
    parser.add_argument('--worker', action='store_true', help=argparse.SUPPRESS)
    args = parser.parse_args()
    if (args.hulls < 2 or args.vertices < 4 or not math.isfinite(args.rss_gb) or args.rss_gb <= 0
            or not math.isfinite(args.seconds) or args.seconds <= 0):
        parser.error('require at least two hulls, four vertices, and finite positive budgets')
    if args.worker:
        _work(args)
        return 0
    return _guard(args)


if __name__ == '__main__':
    raise SystemExit(main())
