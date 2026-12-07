#!/usr/bin/env python
"""Benchmark masked end-to-end rendering and the pose-only RPC (warm medians)."""
from argparse import ArgumentParser
from collections import defaultdict
from pathlib import Path
from statistics import median
from time import perf_counter

import numpy as np

from _interpreters import config_path, python_path, read_interpreters

from _timing import emit_json_line, median_ms

from unienv_sim import CameraSpec, HostConfig, Intrinsics, ObjectSpec, Pose, SceneSpec, make_world
from unienv_sim.conformance.scenes import initialize
from unienv_sim.state.fields import BODY_POSE


def main():
    p = ArgumentParser(description=__doc__)
    p.add_argument('--host-python', help='absolute path to Blender Python (default: [python].blender in --config)')
    p.add_argument('--config', type=Path, default=config_path())
    p.add_argument('--repeats', type=int, default=3)
    p.add_argument('--variant', choices=('cycles', 'eevee'), action='append')
    p.add_argument('--physics', default='mujoco')
    args = p.parse_args()
    try:
        host_python = python_path(args.host_python or read_interpreters(args.config)['blender'])
    except KeyError:
        p.error(f"Pass --host-python or configure [python].blender in {args.config}")
    except (OSError, ValueError) as exc:
        p.error(str(exc))
    assets = Path(__file__).resolve().parents[1] / 'examples' / 'assets'
    sizes = ((320, 240), (640, 480))
    for variant in args.variant or ('cycles', 'eevee'):
        scene = SceneSpec(.02,
            objects=[ObjectSpec('cube', assets / 'cube.urdf', fixed=True, pose=Pose((0., 0., 1.3)))],
            cameras=[CameraSpec(f'cam{w}', (w, h), Intrinsics(w, w, (w-1)/2, (h-1)/2),
                                outputs=dict.fromkeys(('rgb', 'depth', 'seg_link'), f'blender.{variant}'))
                     for w, h in sizes])
        counts = (1, 8, 64)
        # One host per engine. Vary the actual row poses so identical-frame
        # caching cannot inflate the batch measurements.
        world = make_world(scene, physics=args.physics, render='blender', num_envs=max(counts),
                           render_host=HostConfig(interpreter=str(host_python)))
        try:
            initialize(world)
            poses = world.state()['cube']['root_pose']
            if not isinstance(poses, np.ndarray):
                poses = world.backend.to_numpy(poses)
            poses = poses.copy()
            poses[:, 0] = np.linspace(-.3, .3, len(poses))
            world.write_state({'cube': {'root_pose': poses}})
            renderer = world.render_pipeline.renderers['blender']
            for n in counts:
                mask = np.arange(max(counts)) < n
                state = world.state(mask=mask)
                if BODY_POSE not in state['cube']:
                    state['cube'][BODY_POSE] = world.body_poses('cube', state)
                sync_times = []
                for _ in range(101):
                    start = perf_counter()
                    renderer.sync(state, mask=mask)
                    sync_times.append(perf_counter() - start)
                for w, h in sizes:
                    name = f'cam{w}'
                    world.render_pipeline.render([name], np.arange(max(counts)) == 0)
                    times = defaultdict(list)
                    for _ in range(args.repeats):
                        start = perf_counter()
                        world.render_pipeline.render([name], mask)
                        elapsed = perf_counter() - start
                        times['batch_ms'].append(elapsed*1000)
                        times['frame_ms'].append(elapsed*1000/n)
                    emit_json_line(dict(variant=variant, rows=n, resolution=[w, h],
                              **{k: round(median(v), 3) for k, v in times.items()},
                              sync_ms=round(median_ms(sync_times[1:]), 4),
                              fused_sync_ms=0,  # fused route never calls Renderer.sync
                              **{k: v for k, v in world.render_pipeline.output_metadata(name, 'rgb').items()
                                 if k in ('render_api', 'render_device', 'render_gpu')}))
        finally:
            world.close()


if __name__ == '__main__':
    main()
