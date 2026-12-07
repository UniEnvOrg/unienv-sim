"""Reproduce the warmed native-batch and 320x240 camera benchmarks.

Example using the cached FR3 and the first NVIDIA GPU:
  MUJOCO_GL=egl python batch_and_render.py --asset ~/.cache/unienv_sim/corpus/mujoco_menagerie/franka_fr3/fr3.xml --gpu 0
"""

import argparse
import json
from math import isfinite
from pathlib import Path
from statistics import median
from time import perf_counter

from unienv_sim import Asset, CameraSpec, Intrinsics, Pose, RobotSpec, SceneSpec, make_world
from unienv_sim.conformance.scenes import arm_scene, initialize


def throughput(world, read_state, seconds):
    count, start = 0, perf_counter()
    elapsed = 0.
    while elapsed < seconds:
        for _ in range(10):
            world.step()
            if read_state:
                world.state()
        count += 10
        elapsed = perf_counter() - start
    return count / elapsed


def physics(scene, options, seconds):
    rows = []
    for n in (1, 16, 256, 1024):
        world = initialize(make_world(scene, physics="mujoco", num_envs=n, options=options))
        try:
            for _ in range(32):
                world.step()
            row = {"envs": n, "workers": world.native_batch.nthread if world.native_batch else 1}
            for read_state in (False, True):
                estimate = median(throughput(world, read_state, seconds) for _ in range(3))
                mode = "step_and_state" if read_state else "step"
                row[mode] = {"batch_per_s": estimate, "env_steps_per_s": n * estimate}
            rows.append(row)
        finally:
            world.close()
    return rows


def render(options):
    rows = []
    for profile in ("gl", "filament", "filament_rgb_gl_geometry"):
        rgb = "gl" if profile == "gl" else "filament"
        geom = "filament" if profile == "filament" else "gl"
        scene = arm_scene()
        scene.cameras = [CameraSpec("front", (320, 240), Intrinsics(280, 280, 159.5, 119.5),
                           pose=Pose((0, 0, -1)), outputs={"rgb": "mujoco."+rgb,
                                                            "depth": "mujoco."+geom, "seg_link": "mujoco."+geom})]
        world = initialize(make_world(scene, physics="mujoco", options=options))
        try:
            pipeline = world.render_pipeline
            for _ in range(12):
                pipeline.render(["front"])
            times = []
            for _ in range(3):
                start = perf_counter()
                for _ in range(64):
                    pipeline.render(["front"])
                times.append((perf_counter() - start) * 1000 / 64)
            rows.append({"profile": profile, "median_ms_per_frame": median(times),
                         "metadata": {key: pipeline.output_metadata("front", key) for key in scene.cameras[0].outputs}})
        finally:
            world.close()
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--asset", type=Path, help="optional path to a native robot MJCF (default: bundled arm)")
    parser.add_argument("--gpu", type=int, help="NVIDIA GPU index (default: backend auto-selection)")
    parser.add_argument("--threads", type=int, help="override the native batch worker count")
    parser.add_argument("--sample-seconds", type=float, default=.5)
    parser.add_argument("--physics-only", action="store_true")
    parser.add_argument("--render-only", action="store_true")
    args = parser.parse_args()
    if args.physics_only and args.render_only:
        parser.error("--physics-only and --render-only are mutually exclusive")
    options = {"adapter": {key: value for key, value in (("threads", args.threads), ("render_gpu", args.gpu))
                           if value is not None}}
    report = {}
    if not args.render_only:
        if args.asset is None:
            scene = arm_scene()
        else:
            asset = Asset.load({"*": args.asset})
            # Stay off the hard stops if an asset's authored zero is illegal.
            joint_pos = {j.name: .5 * (j.limits.lower + j.limits.upper) for j in asset.ir.movable_joints
                         if j.limits and j.type in {"revolute", "prismatic"}
                         and isfinite(j.limits.lower) and isfinite(j.limits.upper)
                         and not j.limits.lower < j.default_position < j.limits.upper}
            scene = SceneSpec(.02, robots=[RobotSpec("arm", asset, initial_joint_positions=joint_pos)])
        report["physics_asset"] = str(args.asset) if args.asset else "two_link_arm"
        report["physics"] = physics(scene, options, args.sample_seconds)
    if not args.physics_only:
        report["render"] = render(options)
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
