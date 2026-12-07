"""Run one FR3 + box benchmark per process to isolate Genesis/GL/Vulkan VRAM.

Example: CUDA_VISIBLE_DEVICES=0 python benchmark_fr3.py --renderer nyx --envs 8
"""
import argparse
import math
import os
from pathlib import Path
import subprocess
import time

import numpy as np
from PIL import Image
from scipy.spatial.transform import Rotation
import torch

from unienv_sim import Asset, CameraSpec, Intrinsics, ObjectSpec, Pose, RobotSpec, SceneSpec, make_env, make_world
from unienv_sim.assets import AssetIR, Box, CollisionGeom, Inertial, Link, PBRMaterial, VisualGeom
from unienv_sim.nodes import ActuatorTargetNode, CameraNode, JointStateNode
from unienv_sim.state import select


def make_scene(fr3_file, variant):
    arm = Asset.load(fr3_file)
    shape = Box((.10, .18, .24))
    box = Asset(AssetIR("box", "box", (Link("box", Inertial(1., inertia=(.005, .005, .005, 0, 0, 0)),
        (VisualGeom("visual", shape, material=PBRMaterial(base_color=(.81, .13, .05, 1.))),),
        (CollisionGeom("collision", shape),)),)))
    eye = np.array((1.56, 1.34, 1.16))
    forward = np.array((.15, 0., .42)) - eye
    forward /= np.linalg.norm(forward)
    right = np.cross(forward, (0, 0, 1))
    right /= np.linalg.norm(right)
    down = np.cross(forward, right)
    quat = Rotation.from_matrix(np.stack((right, down, forward), axis=-1)).as_quat()[[3, 0, 1, 2]]
    camera_mode = "raster" if variant == "nyx" else variant
    home = (0., 0., 0., -math.pi / 2, 0., math.pi / 2, -math.pi / 4)
    camera = CameraSpec("front", (320, 240), Intrinsics(280, 280, 160, 120), pose=Pose(tuple(eye), tuple(quat)),
                        outputs={"rgb": f"genesis.{variant}", "depth": f"genesis.{camera_mode}",
                                 "seg_link": f"genesis.{camera_mode}"})
    robot = RobotSpec("arm", arm, initial_joint_positions=dict(zip([a.joint for a in arm.ir.actuators], home)))
    return SceneSpec(.02, robots=[robot], objects=[ObjectSpec("box", box, pose=Pose((.38, .25, .15)), fixed=True)],
                     cameras=[camera]), home


def process_vram_mib():
    text = subprocess.check_output(["nvidia-smi", "--query-compute-apps=pid,used_gpu_memory",
                                    "--format=csv,noheader,nounits"], text=True)
    return [int(mem) for pid, mem in (line.split(",") for line in text.splitlines()) if int(pid) == os.getpid()]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--renderer", choices=("raster", "batch", "nyx"), default="raster")
    parser.add_argument("--envs", type=int, default=1)
    parser.add_argument("--device", default="cuda")
    parser.add_argument("--png-dir", type=Path)
    parser.add_argument("--fr3", type=Path, default=Path.home() / ".cache/unienv_sim/corpus/mujoco_menagerie/franka_fr3/fr3.xml")
    args = parser.parse_args()
    scene, home = make_scene(args.fr3, args.renderer)
    render_options = {"genesis": {"nyx_spp": 2}} if args.renderer == "nyx" else None
    world = make_world(scene, physics="genesis", num_envs=args.envs, device=args.device, seed=42,
                       render_options=render_options)
    env = make_env(world, [ActuatorTargetNode(world, "drive", "arm"), JointStateNode(world, "joints", "arm"),
                           CameraNode(world, "camera", "front")])
    compile = world.compile

    def timed_compile():
        t = time.perf_counter()
        compile()
        print(f"compile: {time.perf_counter() - t:.3f} s")

    world.compile = timed_compile
    try:
        t = time.perf_counter()
        _, obs, _ = env.reset()
        print(f"reset including build and first render: {time.perf_counter() - t:.3f} s")
        images = obs["camera"]
        for name, value in images.items():
            print(name, tuple(value.shape), value.dtype)
        labels = world.render_pipeline.segmentation_labels("front", "link")
        observed_labels = {labels[k] for k in torch.unique(images["seg_link"]).tolist()}
        print("labels:", sorted(observed_labels))
        assert any(label.startswith("box/") for label in observed_labels) and any(label.startswith("arm/") for label in observed_labels)
        if args.png_dir:
            args.png_dir.mkdir(parents=True, exist_ok=True)
            rgb, depth, seg = (images[k][0].cpu().numpy() for k in ("rgb", "depth", "seg_link"))
            for output, image in [("rgb", rgb), ("depth", (np.clip(depth, 0, 3) * 80).astype(np.uint8)),
                                  ("seg_link", (seg * 23).astype(np.uint8))]:
                Image.fromarray(image).save(args.png_dir / f"{args.renderer}-{args.envs}-{output}.png")
        mask = torch.arange(args.envs, device=world.device) % 2 == 0
        saved = select(world.state(mask=mask))
        before = world.state()["arm"]["joint_pos"].clone()
        world.write_state({"arm": {"joint_pos": before[mask] + .02}}, mask=mask)
        torch.testing.assert_close(world.state()["arm"]["joint_pos"][~mask], before[~mask], atol=0, rtol=0)
        world.write_state(saved, mask=mask)
        torch.testing.assert_close(select(world.state(mask=mask)), saved, atol=1e-6, rtol=0)
        print("masked L0/L1 state round trip passed")
        targets = torch.tensor(home, dtype=before.dtype, device=world.device).repeat(args.envs, 1)
        targets[:, 0] += .18
        for _ in range(18):
            env.step(targets)
        error = float((world.state()["arm"]["joint_pos"][:, 0] - targets[:, 0]).abs().max())
        print(f"joint 1 tracking error after 0.36 s: {error:.6f} rad")
        assert error < .02
        mode = "raster" if args.renderer == "nyx" else args.renderer
        for passes in ({"rgb": args.renderer}, {"rgb": args.renderer, "depth": mode, "seg_link": mode}):
            request = {"front": passes}
            times = []
            for i in range(11):
                t = time.perf_counter()
                world.render(request, mask)
                if world.device.type == "cuda":
                    torch.cuda.synchronize(world.device)
                if i > 0:
                    times.append(time.perf_counter() - t)
            print(f"masked {'+'.join(passes)} median: {1e3 * np.median(times):.2f} ms")
        if world.device.type == "cuda":
            print("process VRAM (MiB per device):", process_vram_mib())
    finally:
        env.close()


if __name__ == "__main__":
    main()
