"""Measure native process VRAM retained by Madrona runtime light edits on NVIDIA Linux.

    CUDA_VISIBLE_DEVICES=0 /usr/bin/time -v python benchmark_madrona_rebuild.py

Run in a fresh process on an otherwise idle GPU. This bounded probe stops
if its post-frame process VRAM exceeds 8 GiB; it does not stress to OOM.
"""
import gc
import json
import os
import subprocess
import time

import torch

from unienv_sim import CameraSpec, DistantLight, Intrinsics, Lighting, ObjectSpec, Pose, SceneSpec, make_world
from unienv_sim.conformance.scenes import asset, host, initialize


def sample_mib():
    gc.collect()
    torch.cuda.synchronize()
    torch.cuda.empty_cache()
    output = subprocess.check_output(['nvidia-smi', '--query-compute-apps=pid,used_memory',
                                      '--format=csv,noheader,nounits'], text=True)
    process = sum(int(memory) for pid, memory in (line.split(',') for line in output.splitlines())
                  if int(pid) == os.getpid())
    return dict(process_vram_mib=process, torch_allocated_mib=torch.cuda.memory_allocated() // 2**20,
                torch_reserved_mib=torch.cuda.memory_reserved() // 2**20)


def main():
    scene = SceneSpec(.02, objects=[ObjectSpec('marker', asset('box.urdf'), fixed=True, pose=Pose((0., 0., 1.)))],
                      lighting=Lighting(lights=[DistantLight('key', illuminance=1200., runtime_control=True,
                                                             pose=Pose(quat=(0., 1., 0., 0.)))]),
                      cameras=[CameraSpec('batch', (64, 48), Intrinsics(50., 50., 32., 24.),
                                          outputs={'rgb': 'genesis.batch'})])
    world = make_world(scene, physics='genesis', device='cuda', num_envs=2)
    try:
        initialize(world)
        pipe = world.render_pipeline
        host(pipe.render(['batch'])['batch']['rgb'])
        sample = sample_mib()
        print(json.dumps(dict(rebuild=0, **sample)), flush=True)
        for i in range(1, 6):
            if sample['process_vram_mib'] > 8192:
                break
            pipe.set_light('key', illuminance=1200. - 100. * i)
            start = time.perf_counter()
            host(pipe.render(['batch'])['batch']['rgb'])
            elapsed = 1000 * (time.perf_counter() - start)
            sample = sample_mib()
            print(json.dumps(dict(rebuild=i, rebuild_ms=elapsed, **sample)), flush=True)
    finally:
        world.close()


if __name__ == '__main__':
    main()
