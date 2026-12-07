"""Run on one backend/process; print JSON records prefixed with RESULT.

Usage: python validate.py --backend isaaclab --menagerie /path/to/mujoco_menagerie
       python validate.py --backend isaaclab-newton --benchmark
       python validate.py --backend mujoco --trace build/mujoco-trace.json
"""
import argparse
import importlib.metadata
import json
import os
from pathlib import Path
import subprocess
from time import perf_counter

import numpy as np

from unienv_sim import Asset, CameraSpec, Intrinsics, Pose, RobotSpec, make_world
from unienv_sim.conformance.scenes import arm_scene, contact_scene, host, initialize


def report(**data):
    print("RESULT", json.dumps(data), flush=True)


def sync():
    import torch

    torch.cuda.synchronize()


def vram():
    # The process counter includes memory allocated by native CUDA/graphics
    # libraries; the GPU total also exposes other workloads on the device.
    report_gpu = subprocess.run(
        ["nvidia-smi", "-i", "0", "--query-gpu=memory.used", "--format=csv,noheader,nounits"],
        check=True, text=True, capture_output=True)
    report_process = subprocess.run(
        ["nvidia-smi", "-i", "0", "--query-compute-apps=pid,used_gpu_memory", "--format=csv,noheader,nounits"],
        check=True, text=True, capture_output=True)
    own = [int(used.strip()) for pid, used in (line.split(",") for line in report_process.stdout.splitlines()
           if "," in line) if pid.strip() == str(os.getpid()) and used.strip().isdigit()]
    return int(report_gpu.stdout.strip()), sum(own) if own else None


def benchmark(backend, envs, resolution=None):
    start = perf_counter()
    scene = arm_scene()
    if resolution:
        w, h = resolution
        scene.cameras = [CameraSpec("cam", (w, h), Intrinsics(w, w, (w-1)/2, (h-1)/2),
                                   pose=Pose((.15, 0, 2), (0, 1, 0, 0)), outputs={"rgb": None})]
    world = make_world(scene, physics=backend, num_envs=envs)
    try:
        before, _ = vram()
        initialize(world)
        sync()
        built = perf_counter()
        def tick():
            world.step()
            if resolution:
                world.render_pipeline.render(["cam"])

        for _ in range(10 if resolution else 25):
            tick()
        sync()
        warm = perf_counter()
        n = 25 if resolution else 200
        for _ in range(n):
            tick()
        sync()
        elapsed = perf_counter() - warm
        after, resident = vram()
        report(benchmark="render-rgb-including-step" if resolution else "physics", backend=backend, envs=envs,
               resolution=resolution, build_s=built-start, warmup_s=warm-built, iterations=n, batch_hz=n/elapsed,
               env_hz=n*envs/elapsed, device_memory_mib=after, device_memory_delta_mib=after-before, process_memory_mib=resident)
    finally:
        world.close()


def models(backend, folder):
    files = ("franka_fr3/fr3.xml", "franka_emika_panda/panda.xml", "franka_emika_panda/panda_nohand.xml",
             "universal_robots_ur5e/ur5e.xml", "universal_robots_ur10e/ur10e.xml", "unitree_go2/go2.xml",
             "robotiq_2f85/2f85.xml", "robotiq_2f85_v4/2f85.xml")
    for file in files:
        world = None
        try:
            from unienv_sim import SceneSpec

            asset = Asset.load(folder / file)
            fixed = file != "unitree_go2/go2.xml"
            initial_positions = {joint.name: min(joint.limits.upper, max(joint.limits.lower, joint.default_position))
                                 for joint in asset.ir.movable_joints if joint.limits is not None}
            scene = SceneSpec(.02, robots=[RobotSpec("robot", asset, fixed_base=fixed, base_pose=Pose((0, 0, .6)),
                                                    initial_joint_positions=initial_positions)])
            world = make_world(scene, physics=backend, num_envs=4)
            initialize(world)
            initial = {k: host(v).copy() for k, v in world.state()["robot"].items()}
            for _ in range(24):
                world.step()
            before = {k: host(v).copy() for k, v in world.state()["robot"].items()}
            assert all(np.isfinite(v).all() for v in before.values())
            mask = np.array([False, True, True, False])
            world.reset(mask=mask)
            after = {k: host(v).copy() for k, v in world.state()["robot"].items()}
            for key in after:
                np.testing.assert_allclose(after[key][mask], initial[key][mask], atol=2e-5)
                np.testing.assert_array_equal(after[key][~mask], before[key][~mask])
            report(model=file, backend=backend, status="pass", joints=len(asset.ir.movable_joints), links=len(asset.ir.links))
        except Exception as e:
            report(model=file, backend=backend, status="error", reason=f"{type(e).__name__}: {e}")
        finally:
            if world is not None:
                world.close()


def traces(backend, output):
    """Independent-process version of the shared drift scenes.

    Isaac Lab 3 requires MuJoCo 3.12 for its Newton solver. The repository's
    CPU plugin needs 4.x, so the two trajectories are collected separately.
    """
    results = {"backend": backend, "mujoco": importlib.metadata.version("mujoco"), "scenes": {}}
    for factory, duration in ((arm_scene, 1.), (contact_scene, .6)):
        scene = factory()
        world = make_world(scene, physics=backend, num_envs=1, seed=91)
        try:
            initialize(world)
            samples = []
            for i in range(round(duration / scene.control_dt)):
                if scene.robots:
                    t = (i + 1) * scene.control_dt
                    world.set_actuator_targets("arm", "position", [[.25*np.sin(7*t), .35*np.sin(5*t)]])
                for _ in range(round(scene.control_dt / world.world_timestep)):
                    world.step()
                samples.append({key: {k: host(v[0]).tolist() for k, v in state.items() if k in (
                    "root_pose", "root_twist", "joint_pos", "joint_vel")} for key, state in world.state().items()})
            results["scenes"][factory.__name__] = {"dt_s": world.world_timestep, "frames": samples}
        finally:
            world.close()
    output.write_text(json.dumps(results, indent=2))


def compare(reference_path, candidate_path):
    a, b = [json.loads(path.read_text()) for path in (reference_path, candidate_path)]
    for name, scene in a["scenes"].items():
        other = b["scenes"][name]
        for entity, fields in scene["frames"][0].items():
            for key in fields:
                ref, test = [np.array([frame[entity][key] for frame in run["frames"]]) for run in (scene, other)]
                if key == "root_pose":
                    x = ref[:, 3:] / np.linalg.norm(ref[:, 3:], axis=-1, keepdims=True)
                    y = test[:, 3:] / np.linalg.norm(test[:, 3:], axis=-1, keepdims=True)
                    plus, minus = (np.linalg.norm(x + sign*y, axis=-1) for sign in (1, -1))
                    errors = {"translation_m": np.linalg.norm(ref[:, :3]-test[:, :3], axis=-1),
                              "rotation_rad": 4*np.arctan2(np.minimum(plus, minus), np.maximum(plus, minus))}
                elif key == "root_twist":
                    errors = {"linear_m_s": np.linalg.norm(ref[:, :3]-test[:, :3], axis=-1),
                              "angular_rad_s": np.linalg.norm(ref[:, 3:]-test[:, 3:], axis=-1)}
                else:
                    errors = {key: ref-test}
                for metric, diff in errors.items():
                    report(reference=a["backend"], candidate=b["backend"], scene=name, entity=entity, metric=metric,
                           rms=float(np.sqrt(np.mean(diff ** 2))), max_abs=float(np.abs(diff).max()))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--backend", choices=("isaaclab", "isaaclab-newton", "isaaclab-newton-rtx", "mujoco"))
    parser.add_argument("--menagerie", type=Path)
    parser.add_argument("--benchmark", action="store_true")
    parser.add_argument("--trace", type=Path)
    parser.add_argument("--compare", type=Path, nargs=2)
    args = parser.parse_args()
    if args.compare:
        compare(*args.compare)
        return
    if args.menagerie:
        models(args.backend, args.menagerie)
    if args.trace:
        traces(args.backend, args.trace)
    if args.benchmark:
        for envs, resolution in [(i, None) for i in (1, 64, 1024, 4096)] + [
            (1, (64, 64)), (16, (64, 64)), (64, (128, 96)), (16, (320, 240)),
        ]:
            try:
                benchmark(args.backend, envs, resolution)
            except Exception as e:
                report(backend=args.backend, envs=envs, resolution=resolution, error=f"{type(e).__name__}: {e}")


if __name__ == "__main__":
    main()
