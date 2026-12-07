"""Measure import/first-reset latency in fresh processes; write one JSON record per run.

Example (with the backend packages installed or on PYTHONPATH)::

    python benchmarks/import_time.py model.xml --backend mujoco --backend mjwarp \
        --targets mjcf,urdf+glb,usd,gltf --out timings.jsonl --profile-dir profiles

By default cold/warm refer to the UniEnv Sim cache; simulator/JIT caches are
not deleted. Use --genesis-kernel-pairs LOG_DIR instead to compare cold/warm
Quadrants and CUDA driver caches, with Genesis phases and one log per process.
Native baseline and conversion timings run in separate processes. Pass --hosted
with a manifest.json to time a real package: cold/warm export its canonical
source, and hosted-cold/hosted-warm use the package's per-consumer source map.
For a plain file, --hosted models a package pointing both keys to that file.
"""
from __future__ import annotations

import argparse
from contextlib import contextmanager, nullcontext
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
        row[phase + "_calls"] = row.get(phase + "_calls", 0) + 1
        with measure(row, phase):
            return original(*args, **kwargs)

    setattr(obj, name, timed)


def device_for(backend, device):
    return device or ("cpu" if backend == "mujoco" else "cuda:0")


def trace_genesis(row, device):
    # This affects only a disposable benchmark child. Use Scene.build's own
    # phase boundaries and Quadrants' cache diagnostics, not per-kernel timers.
    import genesis as gs
    import quadrants as qd
    import torch

    timer = gs.Logger.timer
    init = gs.init
    phases = row["genesis_phases"] = {}

    @contextmanager
    def timed(logger, message, **options):
        phase = message.split(" ~~~", 1)[0].removesuffix("...")
        if device.startswith("cuda"):
            torch.cuda.synchronize(device)
        with measure(phases, phase), timer(logger, message, **options):
            yield
            if device.startswith("cuda"):
                torch.cuda.synchronize(device)

    def initialize(**options):
        options["logging_level"] = "info"
        init(**options)
        qd.set_logging_level(qd.DEBUG)
        cfg = qd.lang.impl.get_runtime().prog.config()
        row["quadrants"] = dict(enabled=cfg.offline_cache, path=cfg.offline_cache_file_path,
                                seed=cfg.random_seed, dynamic_arrays=gs.use_ndarray)

    gs.Logger.timer, gs.init = timed, initialize


def canonical_path(path):
    if Path(path).name != "manifest.json":
        return path
    from unienv_sim.assets.manifest import read_manifest
    from unienv_sim.scene.alternatives import Alternatives

    manifest = read_manifest(path)
    source = manifest.sources[manifest.canonical]
    if isinstance(source, Alternatives):
        index = (source.ranked()[0] if manifest.canonical_option is None else source.index(manifest.canonical_option))
        source = source.options[index].value
    return str(source)


def native(path, backend, device, row):
    path = canonical_path(path)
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
    with measure(row, "backend_init"), torch.cuda.device(device) if device.startswith("cuda") else nullcontext():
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


def world(path, backend, device, row, robot, hosted=False, defer_step_graph=False):
    with measure(row, "python_import"):
        from unienv_sim import Asset, ObjectSpec, RobotSpec, SceneSpec, make_world
        from unienv_sim.assets import export_cache
        from unienv_sim.assets.validate import validate_ir
        import_module(f"unienv_sim_{backend}.world")
    instrument(export_cache, "export_cached", row, "export_cache_access")
    instrument(export_cache, "fingerprint", row, "export_fingerprint")
    if backend in ("mujoco", "mjwarp"):
        import mujoco

        instrument(mujoco.MjSpec, "compile", row, "explicit_spec_compile")
        instrument(mujoco.MjSpec, "to_xml", row, "spec_to_xml_including_validation")
    with measure(row, "asset_load"):
        if hosted:
            asset = Asset.load(path if Path(path).name == "manifest.json" else {"*": path, backend: path})
        else:
            asset = Asset.load(canonical_path(path))
    with measure(row, "validation"):
        row["validation_errors"] = sum(d.severity == "error" for d in validate_ir(asset.ir))
    with measure(row, "make_world"):
        scene = SceneSpec(.02, robots=[RobotSpec("asset", asset)] if robot else [],
                          objects=[] if robot else [ObjectSpec("asset", asset, fixed=True)])
        lazy_step = defer_step_graph and backend == "mjwarp"
        row["defer_step_graph"] = lazy_step
        sim = make_world(scene, physics=backend, device=device, num_envs=1,
                         options={"defer_step_graph": True} if lazy_step else None)
    try:
        if hasattr(type(sim), "freeze_scene"):
            with measure(row, "freeze_scene"):
                sim.freeze_scene()
        instrument(sim, "compile", row, "native_compile_upload")
        instrument(sim, "_write_initial_state", row, "first_reset")
        if backend == "mjwarp":
            import mujoco_warp

            instrument(mujoco_warp, "put_model", row, "warp_put_model")
            instrument(mujoco_warp, "put_data", row, "warp_put_data")
            instrument(sim, "_capture", row, "warp_graph_capture")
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
        if lazy_step:
            with measure(row, "first_step_including_deferred_capture"):
                sim.step()
                torch.cuda.synchronize()
    finally:
        sim.close()


def conversions(path, row, targets):
    with measure(row, "python_import"):
        from unienv_sim import Asset
        from unienv_sim.assets import get_exporter, export_cache
    with measure(row, "asset_load"):
        ir = Asset.load(canonical_path(path)).ir
    row["exports"] = {}
    for target in targets.split(","):
        if not target:
            continue
        phase = row["exports"][target] = {}
        try:
            exporter = get_exporter(target)
            for run in ("cold", "warm"):
                with measure(phase, run):
                    export_cache.export_cached(ir, exporter, None, False)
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
        if args.genesis_kernel_pairs:
            import logging

            logging.basicConfig(level=logging.INFO)
            with measure(row, "genesis_import"):
                trace_genesis(row, device)
        if mode == "exports":
            conversions(path, row, args.targets)
        elif mode.startswith("native"):
            native(path, backend, device, row)
        else:
            world(path, backend, device, row, not args.object, mode.startswith("hosted"), args.defer_step_graph)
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
    parser.add_argument("--genesis-kernel-pairs", type=Path, metavar="LOG_DIR",
                        help="Genesis only: benchmark fresh-process pairs with isolated compiler caches, saving logs")
    parser.add_argument("--defer-step-graph", action="store_true",
                        help="MJWarp: defer step graph capture to first step, time it separately")
    parser.add_argument("--hosted", action="store_true", help="also benchmark supplied native assets (real manifest.json supported)")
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
    if args.defer_step_graph:
        extra.append("--defer-step-graph")
    if args.genesis_kernel_pairs:
        if args.backend not in (None, ["genesis"]):
            parser.error("--genesis-kernel-pairs is only supported with Genesis")
        args.genesis_kernel_pairs.mkdir(parents=True, exist_ok=True)
        extra += ["--genesis-kernel-pairs", str(args.genesis_kernel_pairs)]
        suites = [("genesis", ("native-cold", "native-warm")), ("genesis", ("world-cold", "world-warm"))]
    else:
        suites = [(b, ("cold", "warm", "native") + (("hosted-cold", "hosted-warm") if args.hosted else ())) for b in args.backend or ["mujoco", "mjwarp", "genesis"]]
        if args.targets:
            suites.append(("all", ("exports",)))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("w", encoding="utf-8", buffering=1) as stream:
        for i, asset in enumerate(args.assets):
            path = str(asset.resolve())
            for backend, modes in suites:
                with TemporaryDirectory(prefix="unienv-import-time-") as cache:
                    if args.genesis_kernel_pairs:
                        # Only compiler/driver caches are isolated. Leave prepared IR,
                        # exports and Genesis mesh assets alone across both processes.
                        child_env = {**env, "QD_OFFLINE_CACHE": "1", "CUDA_CACHE_DISABLE": "0",
                                     "QD_OFFLINE_CACHE_FILE_PATH": str(Path(cache) / "qd"),
                                     "CUDA_CACHE_PATH": str(Path(cache) / "cuda")}
                    else:
                        child_env = {**env, "UNIENV_SIM_CACHE": str(Path(cache) / "regular"), "XDG_CACHE_HOME": cache}
                    for mode in modes:
                        if args.hosted and not args.genesis_kernel_pairs:
                            child_env["UNIENV_SIM_CACHE"] = str(Path(cache) / ("hosted" if mode.startswith("hosted") else "regular"))
                        cmd = [sys.executable, __file__, "--child", backend, path, mode, "--targets", args.targets, *extra]
                        row = dict(asset=path, backend=backend, run=mode)
                        if args.genesis_kernel_pairs:
                            log = args.genesis_kernel_pairs / f"{i}-{asset.stem}-{mode}.log"
                            row["log"] = str(log)
                            with log.open("w", encoding="utf-8") as output:
                                try:
                                    result = subprocess.run(cmd, env=child_env, stdout=output, stderr=subprocess.STDOUT,
                                                            text=True, timeout=args.timeout)
                                except subprocess.TimeoutExpired:
                                    result = None
                            text = log.read_text(encoding="utf-8", errors="replace")
                            row["quadrants_disk_hits"] = text.count(" from cache (key=")
                            row["quadrants_compiled"] = text.count("] Cache kernel '")
                            if result is None:
                                row["error"] = f"timed out after {args.timeout:g}s"
                            elif result.returncode:
                                row["error"] = f"exit {result.returncode}; see {log}"
                        else:
                            try:
                                result = subprocess.run(cmd, env=child_env, capture_output=True,
                                                        text=True, timeout=args.timeout)
                                text = result.stdout
                                if not any(line.startswith("RESULT ") for line in text.splitlines()):
                                    row["error"] = result.stderr[-6000:] or f"exit {result.returncode}"
                            except subprocess.TimeoutExpired:
                                row["error"] = f"timed out after {args.timeout:g}s"
                                text = ""
                        found = [line[7:] for line in text.splitlines() if line.startswith("RESULT ")]
                        if found:
                            row.update(json.loads(found[-1]))
                        stream.write(json.dumps(row) + "\n")
                        print(json.dumps(row), flush=True)


if __name__ == "__main__":
    main()
