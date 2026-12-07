"""Measure import/first-reset latency in fresh processes; write one JSON record per run.

Example (with the backend packages installed or on PYTHONPATH)::

    python benchmarks/import_time.py model.xml --backend mujoco --backend mjwarp \
        --targets mjcf,urdf+glb,usd,gltf --out timings.jsonl --profile-dir profiles

Cold/warm refer to the UniEnv Sim cache; simulator/JIT caches are not deleted.
Native baseline and conversion timings run in separate processes so they don't
warm simulator libraries or kernels before the world measurement.
"""
from __future__ import annotations

import argparse
from contextlib import contextmanager
from functools import wraps
from importlib import import_module
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import perf_counter
from traceback import format_exc


@contextmanager
def measure(row, key):
    start = perf_counter()
    try:
        yield
    finally:
        row[key] = row.get(key, 0.) + perf_counter() - start


def instrument(obj, name, row, phase):
    original = getattr(obj, name)

    @wraps(original)
    def timed(*args, **kwargs):
        with measure(row, phase):
            return original(*args, **kwargs)

    setattr(obj, name, timed)


def device_for(backend, device):
    return device or ("cpu" if backend == "mujoco" else "cuda:0")


def native(path, backend, device, row):
    suffix = Path(path).suffix.lower()
    if suffix not in (".xml", ".mjcf", ".urdf"):
        row["skipped"] = f"no native {suffix} baseline implemented"
        return
    if backend in ("mujoco", "mjwarp"):
        with measure(row, "python_import"):
            import mujoco as mj
            if backend == "mjwarp":
                import mujoco_warp as mjw
                import warp as wp
        with measure(row, "native_load"):
            model = mj.MjModel.from_xml_path(path)
            data = mj.MjData(model)
        if backend == "mjwarp":
            with measure(row, "native_compile_upload"), wp.ScopedDevice(device):
                model_gpu = mjw.put_model(model)
                data_gpu = mjw.put_data(model, data, nworld=1)
                wp.synchronize_device()
            with measure(row, "first_reset"), wp.ScopedDevice(device):
                mjw.reset_data(model_gpu, data_gpu)
                wp.synchronize_device()
        else:
            with measure(row, "first_reset"):
                mj.mj_resetData(model, data)
                mj.mj_forward(model, data)
        return
    with measure(row, "python_import"):
        import genesis as gs
        import torch
    with measure(row, "backend_init"):
        gs.init(backend=gs.cpu if device == "cpu" else gs.cuda, logging_level="error")
    try:
        with measure(row, "native_load"):
            scene = gs.Scene(show_viewer=False)
            # Both the default RobotSpec and the benchmark's ObjectSpec are fixed-base.
            morph = (gs.morphs.URDF(file=path, fixed=True) if suffix == ".urdf"
                     else gs.morphs.MJCF(file=path))
            scene.add_entity(morph)
        with measure(row, "native_compile_upload"):
            scene.build(n_envs=1)
            if device != "cpu":
                torch.cuda.synchronize()
        with measure(row, "first_reset"):
            scene.reset()
            if device != "cpu":
                torch.cuda.synchronize()
    finally:
        gs.destroy()


def world(path, backend, device, row, robot):
    with measure(row, "python_import"):
        from unienv_sim import Asset, ObjectSpec, RobotSpec, SceneSpec, make_world
        from unienv_sim.assets import _cache
        from unienv_sim.assets.validate import validate_ir
        import_module(f"unienv_sim_{backend}.world")
    instrument(_cache, "export_cached", row, "export_cache_access")
    instrument(_cache, "fingerprint", row, "export_fingerprint")
    with measure(row, "asset_load"):
        asset = Asset.load(path)
    with measure(row, "validation"):
        row["validation_errors"] = sum(d.severity == "error" for d in validate_ir(asset.ir))
    with measure(row, "make_world"):
        scene = SceneSpec(.02, robots=[RobotSpec("asset", asset)] if robot else [],
                          objects=[] if robot else [ObjectSpec("asset", asset, fixed=True)])
        sim = make_world(scene, physics=backend, device=device, num_envs=1)
    try:
        instrument(sim, "compile", row, "native_compile_upload")
        instrument(sim, "_write_initial_state", row, "first_reset")
        if backend == "genesis":
            instrument(sim, "_create_native", row, "native_entity_load")
        with measure(row, "assemble_including_exports"):
            sim.reload()
            sim.reload_stage2()
        with measure(row, "compile_and_reset"):
            sim.after_reload()
            if device.startswith("cuda"):
                import torch

                torch.cuda.synchronize()
    finally:
        sim.close()


def conversions(path, row, targets):
    with measure(row, "python_import"):
        from unienv_sim import Asset
        from unienv_sim.assets import get_exporter, _cache
    with measure(row, "asset_load"):
        ir = Asset.load(path).ir
    row["exports"] = {}
    for target in targets.split(","):
        if not target:
            continue
        phase = row["exports"][target] = {}
        try:
            exporter = get_exporter(target)
            for run in ("cold", "warm"):
                with measure(phase, run):
                    _cache.export_cached(ir, exporter, None, False)
        except Exception as exc:
            phase["error"] = str(exc)


def run(args):
    backend, path, mode = args.child
    device = device_for(backend, args.device)
    row = dict(asset=path, backend=backend, run=mode, device=device)
    profile = None
    if args.profile_dir:
        import cProfile

        profile = cProfile.Profile()
        profile.enable()
    try:
        if mode == "exports":
            conversions(path, row, args.targets)
        elif mode == "native":
            native(path, backend, device, row)
        else:
            world(path, backend, device, row, not args.object)
    except Exception:
        row["error"] = format_exc()
    finally:
        if profile is not None:
            profile.disable()
            profile.dump_stats(str(args.profile_dir / f"{Path(path).stem}-{backend}-{mode}-{os.getpid()}.prof"))
        print("RESULT " + json.dumps(row), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("assets", nargs="*", type=Path)
    parser.add_argument("--backend", action="append", choices=("mujoco", "mjwarp", "genesis"))
    parser.add_argument("--device", help="override the backend's cpu/cuda:0 default")
    parser.add_argument("--object", action="store_true", help="use a fixed ObjectSpec rather than a RobotSpec")
    parser.add_argument("--out", type=Path)
    parser.add_argument("--profile-dir", type=Path)
    parser.add_argument("--targets", default="mjcf,urdf+glb,usd,gltf", help="comma-separated; empty skips separate export runs")
    parser.add_argument("--timeout", type=float, default=600.)
    parser.add_argument("--child", nargs=3, help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.child:
        run(args)
        return
    if not args.assets or not args.out:
        parser.error("provide one or more assets and --out")
    if args.profile_dir:
        args.profile_dir.mkdir(parents=True, exist_ok=True)
    env = os.environ.copy()
    env.setdefault("MUJOCO_GL", "egl")
    # The child changes XDG_CACHE_HOME only for UniEnv Sim. Keep native caches
    # alive across fresh processes using their documented overrides.
    xdg = Path(env.get("XDG_CACHE_HOME") or Path.home() / ".cache")
    env.setdefault("GS_CACHE_FILE_PATH", str(xdg / "genesis"))
    # GS_CACHE_FILE_PATH covers Genesis's asset caches, not its compiled
    # simulation kernels. Quadrants otherwise follows the child's temporary
    # XDG_CACHE_HOME, giving each asset/backend pair a new kernel cache.
    env.setdefault("QD_OFFLINE_CACHE_FILE_PATH", str(xdg / "quadrants" / "qdcache"))
    env.setdefault("WARP_CACHE_PATH", str(xdg / "warp"))
    extra = (["--device", args.device] if args.device else []) + (["--object"] if args.object else [])
    if args.profile_dir:
        extra += ["--profile-dir", str(args.profile_dir.absolute())]
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("w", encoding="utf-8", buffering=1) as stream:
        for path in args.assets:
            path = str(path.resolve())
            for backend, modes in [(b, ("cold", "warm", "native")) for b in args.backend or ["mujoco", "mjwarp", "genesis"]] + (
                    [("all", ("exports",))] if args.targets else []):
                with TemporaryDirectory(prefix="unienv-import-time-") as cache:
                    for mode in modes:
                        cmd = [sys.executable, __file__, "--child", backend, path, mode, "--targets", args.targets, *extra]
                        row = dict(asset=path, backend=backend, run=mode)
                        try:
                            result = subprocess.run(cmd, env={**env, "XDG_CACHE_HOME": cache}, capture_output=True,
                                                    text=True, timeout=args.timeout)
                            found = [line[7:] for line in result.stdout.splitlines() if line.startswith("RESULT ")]
                            row.update(json.loads(found[-1]) if found else {"error": result.stderr[-6000:] or f"exit {result.returncode}"})
                        except subprocess.TimeoutExpired:
                            row["error"] = f"timed out after {args.timeout:g}s"
                        stream.write(json.dumps(row) + "\n")
                        print(json.dumps(row), flush=True)


if __name__ == "__main__":
    main()
