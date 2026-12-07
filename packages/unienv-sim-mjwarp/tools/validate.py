"""Reproduce CUDA corpus and throughput checks from a local Menagerie checkout.

Run individual cases in fresh processes (especially render cases: VRAM includes
CUDA, Warp and Torch caching allocators). See the package validation report.
"""

import argparse
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time
import xml.etree.ElementTree as ET

import numpy as np
import torch

from unienv_sim import Asset, CameraSpec, Intrinsics, ObjectSpec, Pose, RobotSpec, SceneSpec, make_world
from unienv_sim.conformance.scenes import asset as fixture_asset

ROBOTS = (
    "franka_fr3/fr3.xml", "franka_emika_panda/panda.xml", "kuka_iiwa_14/iiwa14.xml",
    "universal_robots_ur5e/ur5e.xml", "unitree_go2/go2.xml", "anybotics_anymal_c/anymal_c.xml",
    "google_barkour_v0/barkour_v0.xml", "boston_dynamics_spot/spot.xml", "boston_dynamics_spot/spot_arm.xml",
    "shadow_hand/right_hand.xml", "robotiq_2f85/2f85.xml", "wonik_allegro/right_hand.xml",
    "bitcraze_crazyflie_2/cf2.xml", "skydio_x2/x2.xml", "robot_soccer_kit/robot_soccer_kit.xml",
)


def vram():
    output = subprocess.check_output(["nvidia-smi", "--query-compute-apps=pid,used_memory", "--format=csv,noheader,nounits"], text=True)
    return sum(int(mem) for pid, mem in (line.split(",") for line in output.splitlines()) if int(pid) == os.getpid())


def build(scene, batch, **opts):
    start = time.perf_counter()
    world = make_world(scene, physics="mjwarp", num_envs=batch, options=opts)
    try:
        world.reload(seed=42)
        world.reload_stage2()
        world.after_reload()
        torch.cuda.synchronize()
        return world, time.perf_counter()-start
    except BaseException:
        world.close()
        raise


def measure(fn, iterations, warmup=20):
    for _ in range(warmup):
        fn()
    torch.cuda.synchronize()
    start = time.perf_counter()
    for _ in range(iterations):
        fn()
    torch.cuda.synchronize()
    return time.perf_counter()-start


def get_objects(root, temp):
    # Use the authored manipulation box as a separate asset rather than loading
    # the whole Panda benchmark (including its robot and motion-capture target).
    tree = ET.parse(root / "franka_emika_panda/mjx_single_cube.xml")
    body = tree.find("./worldbody/body[@name='box']")
    model = ET.Element("mujoco", model="menagerie_manipulation_box")
    ET.SubElement(model, "worldbody").append(body)
    dest = temp / "box.xml"
    ET.ElementTree(model).write(dest)
    return [("franka_emika_panda/mjx_single_cube.xml#box", dest, False),
            ("realsense_d435i/d435i.xml", root / "realsense_d435i/d435i.xml", True)]


def free_base(path, root):
    import mujoco
    spec = mujoco.MjSpec.from_file(str(path))
    body = spec.body(root)
    return body is not None and any(j.type == mujoco.mjtJoint.mjJNT_FREE for j in body.joints)


def corpus(root):
    result = []
    with tempfile.TemporaryDirectory() as temp:
        sources = [(name, root / name, None) for name in ROBOTS] + get_objects(root, Path(temp))
        for name, path, fixed in sources:
            stage = "Asset.load"
            world = None
            row = {"asset": name}
            try:
                model = Asset.load(path)
                if fixed is None:
                    initial = {j.name: (min(j.limits.upper, max(j.limits.lower, j.default_position))
                               if j.limits else j.default_position) for j in model.ir.movable_joints
                               if j.type in {"revolute", "prismatic", "continuous"}}
                    robots = [RobotSpec("subject", model, fixed_base=not free_base(path, model.ir.root),
                                        initial_joint_positions=initial)]
                    objects = []
                else:
                    robots, objects = [], [ObjectSpec("subject", model, fixed=fixed, pose=Pose((0., 0., .3)))]
                scene = SceneSpec(.02, robots=robots, objects=objects)
                stage = "build"
                world, seconds = build(scene, 2)
                stage = "step/reset"
                world.step()
                world.reset(mask=[False, True])
                for _ in range(9):
                    world.step()
                assert all(bool(torch.isfinite(v).all()) for v in world.state()["subject"].values())
                row.update(status="pass", joints=len(model.ir.movable_joints), build_s=seconds,
                           capture_s=world.graph_capture_seconds)
            except Exception as exc:
                row.update(status="fail", stage=stage, error=f"{type(exc).__name__}: {exc}")
            finally:
                if world:
                    world.close()
            result.append(row)
            print(json.dumps(row), flush=True)
    return result


def throughput(root, batch, resolution, iterations):
    # A real articulated FR3 with a falling dynamic box and contact floor.
    model = Asset.load(root / "franka_fr3/fr3.xml")
    base = RobotSpec("arm", model, initial_joint_positions={"fr3_joint4": -1.5, "fr3_joint6": 1.5})
    objects = [ObjectSpec("floor", fixture_asset("floor.xml"), fixed=True),
               ObjectSpec("box", fixture_asset("box.urdf"), pose=Pose((.5, 0, .25)))]
    cameras = []
    if resolution:
        w, h = resolution
        cameras = [CameraSpec("front", (w, h), Intrinsics(w*.85,w*.85,(w-1)/2,(h-1)/2),
                              pose=Pose((.3, 0, 1.4), (0, 1, 0, 0)),
                              outputs={"rgb": None, "depth": None, "seg_link": None})]
    torch.empty(1, device="cuda")
    base_mib = vram()
    world, build_s = build(SceneSpec(.02, robots=[base], objects=objects, cameras=cameras), batch)
    try:
        row = dict(envs=batch, resolution=resolution, build_s=build_s, capture_s=world.graph_capture_seconds,
                   process_baseline_vram_mib=base_mib, physics_vram_mib=vram())
        if resolution:
            def render():
                return world.render({"front": {key: "raytrace" for key in ("rgb", "depth", "seg_link")}})
            start = time.perf_counter()
            image = render()
            torch.cuda.synchronize()
            row["first_render_s"] = time.perf_counter()-start
            assert image["front"]["seg_link"].max() > 0
            seconds = measure(render, iterations)
            row.update(batch_renders_s=iterations/seconds, frames_s=batch*iterations/seconds, render_vram_mib=vram())
        else:
            seconds = measure(world.step, iterations)
            row.update(batch_steps_s=iterations/seconds, env_steps_s=batch*iterations/seconds, vram_mib=vram())
        return row
    finally:
        world.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("menagerie", type=Path)
    parser.add_argument("--corpus", action="store_true")
    parser.add_argument("--envs", type=int, default=1)
    parser.add_argument("--resolution", type=int, nargs=2, metavar=("W", "H"))
    parser.add_argument("--iterations", type=int, default=500)
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    result = (corpus(args.menagerie) if args.corpus else
              throughput(args.menagerie, args.envs, args.resolution, args.iterations))
    if args.report:
        args.report.write_text(json.dumps(result, indent=2)+"\n")
    if not args.corpus:
        print(json.dumps(result), flush=True)


if __name__ == "__main__":
    main()
