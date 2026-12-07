"""Generate and render a million-Gaussian synthetic 3DGS scene in Nyx.

Run one process per batch size so VRAM measurements are independent. Pass
--ply to reuse a cloud (generated if absent), or omit it for a temporary file.
"""
import argparse
import json
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from time import perf_counter

import numpy as np
import torch

from unienv_sim import CameraSpec, Intrinsics, Pose, SceneSpec, SplatSpec, make_env, make_world
from unienv_sim.scene import DomeLight, Lighting


COLS = "x y z f_dc_0 f_dc_1 f_dc_2 opacity scale_0 scale_1 scale_2 rot_0 rot_1 rot_2 rot_3".split()


def generate(path, n):
    # Seeded shallow volume in front of the camera, around one Gaussian per
    # mm², with nonuniform opacity and a visible three-channel pattern.
    rng = np.random.default_rng(421)
    with path.open("xb") as f:
        f.write((f"ply\nformat binary_little_endian 1.0\nelement vertex {n}\n"
                 + "".join(f"property float {c}\n" for c in COLS) + "end_header\n").encode())
        for start in range(0, n, 100_000):
            count = min(100_000, n - start)
            v = np.zeros((count, len(COLS)), dtype="<f4")
            v[:, :2] = rng.uniform((-1.2, -.9), (1.2, .9), (count, 2))
            x, y = v[:, 0], v[:, 1]
            v[:, 2] = .12 * np.sin(x * 5.) * np.cos(y * 9.) + rng.uniform(-.01, .01, count)
            rgb = np.stack((.55 + .35 * np.sin(x * 6.), .55 + .35 * np.cos(y * 7.), np.full(count, .15)), -1)
            v[:, 3:6] = (rgb - .5) * np.sqrt(4 * np.pi)
            v[:, 6] = rng.uniform(-2., 1., count)
            v[:, 7:10] = np.log((.0016, .0016, .0009))
            v[:, 10] = 1.
            v.tofile(f)


def process_vram_mib():
    out = subprocess.check_output(["nvidia-smi", "--query-compute-apps=pid,used_gpu_memory",
                                   "--format=csv,noheader,nounits"], text=True)
    return sum(int(mib) for pid, mib in (row.split(",") for row in out.splitlines()) if int(pid) == os.getpid())


def measure(path, envs, frames, spp):
    camera = CameraSpec("front", (320, 240), Intrinsics(260., 260., 160., 120.), outputs={"rgb": "genesis.nyx"})
    splats = [SplatSpec("cloud", str(path), Pose((0., 0., 2.5)))] if path else []
    scene = SceneSpec(.02, cameras=[camera], splats=splats, lighting=Lighting(lights=(), dome=DomeLight(intensity=.01), exposure_ev100=5.))
    world = make_world(scene, physics="genesis", device="cuda", num_envs=envs,
                       render_options={"genesis": {"nyx_spp": spp, "nyx_denoise": False}})
    try:
        t = perf_counter()
        env = make_env(world, [], render_mode=None)
        env.reset()
        torch.cuda.synchronize()
        build = perf_counter() - t
        times = []
        for i in range(frames + 3):
            t = perf_counter()
            rgb = world.render_pipeline.render(["front"])["front"]["rgb"]
            torch.cuda.synchronize()
            if i >= 3:
                times.append((perf_counter() - t) * 1e3)
        if path is not None:
            assert (rgb[..., 0].amax(dim=(1, 2)) > 20).all(), "splat cloud did not render in every environment"
        print(json.dumps(dict(envs=envs, splats=path is not None, samples_per_pixel=spp, build_s=build,
                              median_ms=float(np.median(times)), p95_ms=float(np.percentile(times, 95)),
                              process_vram_mib=process_vram_mib())), flush=True)
    finally:
        world.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--envs", type=int, default=1)
    parser.add_argument("--count", type=int, default=1_000_000)
    parser.add_argument("--frames", type=int, default=15)
    parser.add_argument("--spp", type=int, default=2)
    parser.add_argument("--ply", type=Path)
    parser.add_argument("--empty", action="store_true", help="run the otherwise identical no-cloud baseline")
    args = parser.parse_args()
    with TemporaryDirectory(prefix="unienv-3dgs-") as tmp:
        path = args.ply or (Path(tmp) / "cloud.ply")
        if not args.empty and not path.exists():
            generate(path, args.count)
        measure(None if args.empty else path, args.envs, args.frames, args.spp)


if __name__ == "__main__":
    main()
