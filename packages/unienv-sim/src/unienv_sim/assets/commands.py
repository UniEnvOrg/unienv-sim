"""Asset package validation, warming, and cache administration for the CLI."""
import argparse
import json
from pathlib import Path
import re
import subprocess
import sys
import warnings

from .cache_store import prune
from .manifest import package_manifests


def size_bytes(text):
    match = re.fullmatch(r"(\d+(?:\.\d+)?)\s*([kmgt]?i?b)?", text.strip(), re.I)
    if not match:
        raise argparse.ArgumentTypeError(f"invalid byte size {text!r}; use e.g. 50GiB")
    unit = (match[2] or "b").lower()
    if unit.startswith("i"):
        raise argparse.ArgumentTypeError(f"invalid byte size unit {unit!r}")
    power = "bkmgt".index(unit[0])
    return int(float(match[1]) * (1024 if "i" in unit else 1000)**power)


def _warm_one(manifest, backend, device, native):
    from ..plugins import get_backend

    asset = manifest.load()
    spec = get_backend(backend)
    for role in ("physics", "render"):
        declaration = getattr(spec, role)
        if declaration is None:
            continue
        variants = declaration.capabilities.renderers if role == "render" else (None,)
        for variant in variants:
            handle = asset.handle(backend, role, variant=variant)
            handle.prepare()
            targets = declaration.asset_targets
            if targets:
                selection = handle.provenance
                handle.file(selection.target if selection and selection.target else targets[0])
    if not native:
        return
    from .. import CameraSpec, Intrinsics, ObjectSpec, Pose, RobotSpec, SceneSpec, make_world

    # Exercise the same adapter build as a task (including Genesis native mesh
    # preprocessing). Use an integral number of the backend's native ticks.
    physics = backend if spec.physics is not None else "reference"
    dt, cameras = .01, []
    if spec.render:
        for i, variant in enumerate(spec.render.capabilities.renderers):
            caps = spec.render.capabilities.for_variant(variant)
            if physics == backend and device is not None and device.split(":", 1)[0] not in caps.output_devices:
                continue
            outputs = {k: f"{backend}.{variant}" for k in ("rgb", "depth") if k in caps.outputs}
            distance = 3. + i
            if outputs:
                cameras.append(CameraSpec(f"cache_warm_{i}", (16, 16), Intrinsics(8, 8, 8, 8),
                                          pose=Pose((0., 0., -distance)), outputs=outputs))
    if asset.ir.movable_joints:
        make_scene = lambda timestep: SceneSpec(timestep, robots=[RobotSpec("asset", asset)], cameras=cameras)
    else:
        make_scene = lambda timestep: SceneSpec(timestep, objects=[ObjectSpec("asset", asset, fixed=True)], cameras=cameras)
    # .01 is a multiple of the built-in backends' defaults. Nonstandard
    # plugins can warm just their exports via --no-native.
    world = make_world(make_scene(dt), physics=physics, render=backend if spec.render else None, device=device)
    try:
        world.reload()
        world.reload_stage2()
        world.after_reload()
    finally:
        world.close()


def warm(args):
    manifests = package_manifests(args.package)
    names = tuple(dict.fromkeys(b for group in args.backends for b in group.split(",") if b))
    if not names:
        raise ValueError("--backends needs at least one backend name")
    failures = 0
    for manifest in manifests:
        for backend in names:
            if args.in_process:
                _warm_one(manifest, backend, args.device, not args.no_native)
                continue
            command = [sys.executable, "-m", "unienv_sim", "assets", "warm", str(manifest.path),
                       "--backends", backend, "--in-process"]
            if args.device:
                command.extend(("--device", args.device))
            if args.no_native:
                command.append("--no-native")
            code = subprocess.run(command, check=False).returncode
            print(f"{manifest.path} / {backend}: {'warmed' if code == 0 else f'failed ({code})'}", flush=True)
            failures += code != 0
    return int(bool(failures))


def parity(args):
    if getattr(args, "physics_options", None) is not None and not args.backends:
        raise ValueError("--physics-options requires loaded parity (--backends)")
    if getattr(args, "progress_dir", None) is not None and not args.backends:
        raise ValueError("--progress-dir requires loaded parity (--backends)")
    if args.backends:
        from ._parity_runner import run

        return run(args)
    if len(args.package) != 1 or args.source:
        raise ValueError("Portable parity requires one package; use --backends for loaded asset files or directories.")

    from ..scene.alternatives import Alternatives
    from .asset import _read
    from .corpus import CorpusSource, run_corpus

    manifests = package_manifests(args.package[0])
    sources, checks, error = [], [], False
    for manifest in manifests:
        try:
            with warnings.catch_warnings(record=True) as found:
                asset = manifest.load()
            ranked = []
            for key, source in asset.sources.items():
                if not isinstance(source, Alternatives):
                    continue
                roles = ("render",) if key.endswith(":render") or "." in key else ("physics", "render")
                for option in source.options:
                    result = _read(option.value.resolve(), cached=True)
                    for role in roles:
                        consistency = asset._ranked_consistency(result, option.value.resolve(), key, role)
                        ranked.append({"source_key": key, "option": option.label(), "role": role,
                                       "eligible": consistency.ok, "problems": consistency.problems})
            checks.append({"manifest": str(manifest.path), "warnings": [str(w.message) for w in found],
                           "consistency": [{"source_key": key, "ok": result.ok, "problems": result.problems}
                                           for key, result in asset.consistency.items()], "ranked_options": ranked})
        except Exception as exc:
            checks.append({"manifest": str(manifest.path), "error": str(exc)})
            error = True
        offset = len(sources)
        sources.extend(CorpusSource(f"package{offset+i}", str(path), license_note=manifest.licenses.get(
            path.relative_to(manifest.path.parent).as_posix(), manifest.licenses.get("*", "")))
                       for i, path in enumerate(manifest.files()))
    report = run_corpus(sources, stages=("import", "ir-json", "validate", "export", "reimport"),
                        workers=args.workers, timeout=args.timeout, continue_partial_exports=True, strict_features=True)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    report.to_json(args.out)
    args.out.with_name(args.out.stem + "-manifests.json").write_text(json.dumps(checks, indent=2))
    return int(error or any(outcome.failed for outcome in report.outcomes))


def install_parser(commands):
    assets = commands.add_parser("assets", help="Manage hosted asset packages and their derived cache")
    sub = assets.add_subparsers(dest="operation", required=True)
    p = sub.add_parser("warm", help="Prime conversion and native simulator caches")
    p.add_argument("package", type=Path)
    p.add_argument("--backends", nargs="+", required=True, help="backend names (spaces or comma-separated)")
    p.add_argument("--device")
    p.add_argument("--no-native", action="store_true", help="only populate derived file caches")
    p.add_argument("--in-process", action="store_true", help=argparse.SUPPRESS)
    p.set_defaults(handler=warm)
    p = sub.add_parser("prune", help="Evict least recently used entries to the byte budget")
    p.add_argument("--max-size", required=True, type=size_bytes)
    p.set_defaults(handler=lambda args: print(json.dumps(prune(max_size=args.max_size))))
    p = sub.add_parser("parity", help="Check portable package parity or compare the loaded simulator against the asset IR")
    p.add_argument("package", nargs="*", type=Path)
    p.add_argument("--backends", nargs="+", help="run loaded parity for these physics backends")
    p.add_argument("--source", action="append", default=[], type=Path, help="loaded parity input file or corpus root")
    p.add_argument("--pattern", action="append", default=[], help="restrict loaded corpus discovery to a glob")
    p.add_argument("--host-env", action="append", default=[], metavar="BACKEND=ENV", help="run each asset in a fresh remote simulator host")
    p.add_argument("--host-python", action="append", default=[], metavar="BACKEND=/ABS/PYTHON",
                   help="start a fresh remote simulator host using this interpreter (instead of --host-env)")
    p.add_argument("--device", help="default device for loaded checks")
    p.add_argument("--physics-options", metavar="PATH_OR_JSON",
                   help="diagnostic only: JSON object of make_world options keyed by physics backend")
    p.add_argument("--backend-device", action="append", default=[], metavar="BACKEND=DEVICE")
    p.add_argument("--samples", type=int, default=4, help="loaded FK configurations, including the reference configuration")
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--visuals", action="store_true")
    p.add_argument("--progress-dir", type=Path, help="best-effort loaded-parity milestone snapshot under an existing private directory")
    p.add_argument("--ovphysx-smoke", action="store_true", help="use only the OvPhysX rest, mass and pose checks")
    p.add_argument("--require-coverage", action="store_true", help="fail on exclusions or missing observations not covered by a documented limitation")
    p.add_argument("--out", required=True, type=Path)
    p.add_argument("--workers", default=2, type=int)
    p.add_argument("--timeout", default=120., type=float,
                   help="loaded parity deadline per asset/backend pair in seconds (Kit minimum: 300 for cold startup)")
    p.set_defaults(handler=parity)
