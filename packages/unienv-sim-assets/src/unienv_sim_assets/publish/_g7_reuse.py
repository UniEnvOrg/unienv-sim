"""Index-independent G7 evidence; never import or start a simulator to probe it."""
from hashlib import sha256
import json
import re
import os
from pathlib import Path
import subprocess
import sys

from .. import store
from ..spec import _json_bytes
from .common import LOCK, REPORT, SIDECAR, VERIFY_REPORT_SCHEMA, write_bytes
from .pack import record

# Bump if dispatch, probes or the evidence contract changes in a way the
# source and runtime hashes below do not already capture.
SCHEMA = 3
# Only backends whose runtime is represented by the stateless Python probe.
# A Kit cell can load native libraries and extensions the probe never sees.
RUNTIMES = {
    "mujoco": {"mujoco": "mujoco"},
    "mjwarp": {"mujoco": "mujoco", "mujoco-warp": "mujoco_warp", "warp-lang": "warp"},
    "mjx": {"mujoco": "mujoco", "mujoco-mjx": "mujoco", "jax": "jax", "jaxlib": "jaxlib"},
    "genesis": {"genesis-world": "genesis"},
    "isaaclab-newton": {"isaaclab": "isaaclab", "newton": "newton", "warp-lang": "warp"},
}
# Bind the official distribution, exported BackendSpec, physics world and
# preparation hook. A third-party entry may legally claim a stock name.
PROVIDERS = {
    "mujoco": ("unienv-sim-mujoco", "unienv_sim_mujoco.spec:BACKEND", "unienv_sim_mujoco.world:MujocoWorld", None),
    "mjwarp": ("unienv-sim-mjwarp", "unienv_sim_mjwarp.spec:BACKEND", "unienv_sim_mjwarp.world:MjWarpWorld", None),
    "mjx": ("unienv-sim-mjx", "unienv_sim_mjx.spec:BACKEND", "unienv_sim_mjx.world:MjxWorld", None),
    "genesis": ("unienv-sim-genesis", "unienv_sim_genesis.spec:BACKEND", "unienv_sim_genesis.world:GenesisWorld", None),
    "isaaclab-newton": ("unienv-sim-isaaclab", "unienv_sim_isaaclab.spec:NEWTON",
                        "unienv_sim_isaaclab.world:NewtonWorld", "unienv_sim_isaaclab._runtime:prepare_newton_assets"),
}
COMMON_IMPORTS = ("mujoco", "numpy", "pxr", "scipy", "trimesh", "unienv", "unienv_interface", "xbarray")
RUNTIME_IMPORTS = {"genesis": ("torch", "warp", "gs_madrona"), "mjwarp": ("torch", "unienv_sim_mujoco"),
                   "mjx": ("warp", "unienv_sim_mujoco"), "isaaclab-newton": ("newton_usd_schemas", "pxr", "torch")}


def _import_digest(name):
    """Hash code from the actual import location, without executing the module."""
    from importlib import util

    spec = util.find_spec(name)
    if spec is None:
        raise ValueError(f"Cannot fingerprint {name}")
    roots = tuple(Path(p).resolve(strict=True) for p in (spec.submodule_search_locations or ()))
    if spec.origin is None and not roots:
        raise ValueError(f"No on-disk import source for {name}")
    digest = sha256()

    def add(path, label):
        digest.update(label.encode() + b"\0")
        before = path.stat()
        digest.update(str(before.st_size).encode() + b"\0")
        with path.open("rb") as src:
            for block in iter(lambda: src.read(1 << 20), b""):
                digest.update(block)
        after = path.stat()
        if (before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns, before.st_ctime_ns) != (
                after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns, after.st_ctime_ns):
            raise ValueError(f"Code changed during fingerprint probe for {name}")

    if spec.origin is not None:
        origin = Path(spec.origin)
        # A zip import or custom non-filesystem loader cannot be attested.
        if not origin.is_file():
            raise ValueError(f"No on-disk import source for {name}")
        add(origin, "origin:" + origin.name)
    suffixes = {".py", ".pyw", ".pyc", ".so", ".dll", ".pyd", ".dylib", ".toml", ".kit", ".json", ".xml", ".npz",
                ".cu", ".ptx", ".cubin", ".fatbin"}
    # Follow importable directory symlinks without recursing through cycles.
    def walk(directory, root, i, visited):
        info = directory.stat()
        identity = info.st_dev, info.st_ino
        if identity in visited:
            return
        visited = visited | {identity}
        for path in sorted(directory.iterdir()):
            if path.name.startswith(".") or path.name == "__pycache__":
                continue
            if path.is_dir():
                walk(path, root, i, visited)
            elif path.suffix in suffixes or ".so." in path.name:
                add(path, f"{i}:{path.relative_to(root).as_posix()}")

    for i, root in enumerate(roots):
        walk(root, root, i, set())
    return digest.hexdigest()


def _require_provider(backend, ep):
    from packaging.utils import canonicalize_name
    from unienv_sim.plugins.registry import _disabled
    from unienv_sim.plugins.spec import BackendSpec

    distribution, entry, world, prepare = PROVIDERS[backend]
    if (ep.dist is None or canonicalize_name(ep.dist.name or "") != distribution or ep.value != entry
            or _disabled(backend, distribution)):
        raise ValueError(f"Cannot fingerprint non-stock provider for {backend}")
    # Resolve only this checked, simulator-free entry point, not every plugin
    # installed in the interpreter. Neither the world nor hook is imported.
    spec = ep.load()
    if (not isinstance(spec, BackendSpec) or spec.name != backend or spec.physics is None
            or spec.physics.world != world or spec.prepare_assets != prepare):
        raise ValueError(f"Cannot fingerprint non-stock physics role for {backend}")


def _probe(required):
    from functools import cache
    from importlib import metadata, util
    from platform import machine

    sources = cache(_import_digest)

    def optional(names):
        return {name: sources(name) if util.find_spec(name) is not None else None for name in names}

    def native(name):
        dist = metadata.distribution(name)
        # Wheel RECORD captures builds that retain their version. For non-wheel
        # layouts the package manager's version and metadata are still bound.
        index = dist.read_text("RECORD") or dist.read_text("SOURCES.txt") or ""
        headers = dist.read_text("METADATA") or dist.read_text("PKG-INFO") or ""
        return {"version": dist.version, "metadata_sha256": sha256((index + "\0" + headers).encode()).hexdigest()}

    entries = metadata.entry_points(group="unienv_sim.backends")
    distributions = sorted((dist.metadata["Name"], dist.version) for dist in metadata.distributions()
                           if dist.metadata["Name"] and dist.version)
    env = sha256(_json_bytes(distributions)).hexdigest()
    core = {"python": sys.version.splitlines()[0], "platform": sys.platform, "arch": machine(),
            "distributions_sha256": env, "core_sha256": sources("unienv_sim"),
            "import_dependencies": optional(COMMON_IMPORTS)}
    found = {}
    for backend, natives in required.items():
        matches = [ep for ep in entries if ep.name == backend]
        if len(matches) != 1:
            raise ValueError(f"Cannot fingerprint provider for {backend}")
        ep, = matches
        _require_provider(backend, ep)
        extras = RUNTIME_IMPORTS.get(backend, ())
        if backend in {"mjx", "mjwarp"}:
            sources("unienv_sim_mujoco")  # Required, not an optional extra.
        found[backend] = {**core, "entry": ep.value, "adapter_version": ep.dist.version,
                          "adapter_sha256": sources(ep.module.split(".", 1)[0]),
                          "dependency_sha256": {**optional(extras), **{name: sources(name) for name in natives.values()}},
                          "native_versions": {name: native(name) for name in natives}}
    return {"controller": core, "backends": found}


def runtime_fingerprints(backends, host_env, *, supervisor=None):
    """Return None if the controller or any selected backend cannot be identified."""
    # G7 evidence binds the whole selected matrix, not individual rows. If
    # even one selected runtime cannot be attested, run all selected cells.
    if not set(backends) <= RUNTIMES.keys():
        return None
    from unienv_sim.remote.launch import _env_interpreter
    from . import parity

    if parity.run is not parity._stock_run and supervisor is None:
        return None  # Arbitrary runner replacements do not have a declared stock launch plan.
    # Match _parity_runner's last-setting-wins dispatch and the host launcher.
    environments = dict(value.split("=", 1) for value in host_env)
    probes = {(sys.executable, ()): {}}
    plan = {}
    workers = {}
    if supervisor is not None and supervisor._context is None:
        supervisor = supervisor._snapshot()
    cwd, base_env = supervisor._context if supervisor is not None else (Path.cwd(), dict(os.environ))
    try:
        for backend in sorted(backends):
            if supervisor is None:
                interpreter = _env_interpreter(environments[backend]) if backend in environments else sys.executable
                patch = ()
            else:
                from dataclasses import asdict

                cell = supervisor.cells[backend]
                plan[backend] = asdict(cell)
                interpreter, patch = cell.interpreter, cell.env
                if cell.host_python is not None:
                    workers.setdefault((interpreter, patch), []).append(backend)
                    probes.setdefault((interpreter, patch), {})
                    interpreter = cell.host_python
            probes.setdefault((interpreter, patch), {})[backend] = RUNTIMES[backend]
        result = {}
        for (interpreter, patch), required in probes.items():
            proc = subprocess.run([interpreter, "-m", __name__, json.dumps(required)], capture_output=True,
                                  cwd=cwd, env={**base_env, **dict(patch)}, check=True, timeout=240)
            info = store.parse_json(proc.stdout)
            if interpreter == sys.executable and not patch:
                result["controller"] = info["controller"]
            for backend in workers.get((interpreter, patch), ()):
                result.setdefault("workers", {})[backend] = info["controller"]
            result.setdefault("backends", {}).update(info["backends"])
        if set(result["backends"]) != set(backends):
            return None
        # A change to dispatch (device, loader, conformance config, etc.) is
        # a cache miss. Do not expose local env values or paths in the report.
        prefixes = ("CUDA_", "NVIDIA_", "JAX_", "XLA_", "WARP_", "GENESIS_", "ISAAC_", "ISAACLAB_",
                    "OVPHYSX_", "NEWTON_", "MUJOCO_", "UNIENV_SIM_", "OMNI_KIT_")
        keys = {"PYTHONPATH", "LD_LIBRARY_PATH", "DYLD_LIBRARY_PATH"}
        relevant = {name: value for name, value in base_env.items() if name in keys or name.startswith(prefixes)}
        cfg = cwd / "unienv_sim.toml"
        result["dispatch_sha256"] = sha256(_json_bytes({"host_env": environments,
            "environment": relevant, "interpreters": [((exe, env), sorted(names)) for (exe, env), names in probes.items()],
            "supervised_cells": plan, "supervised_cwd": str(cwd) if supervisor is not None else None, "config": record(cfg) if cfg.is_file() else None})).hexdigest()
        return result
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError):
        return None


def harness():
    # The policy is separate from the core harness, whose import root is
    # hashed by the probe. Hash the publishing policy's own code, not v0.0.1.
    from unienv_sim import _coverage_ledger

    root = Path(__file__).parent
    paths = [root / name for name in ("_g7_reuse.py", "parity.py", "verify.py", "checks.py")]
    paths.append(Path(_coverage_ledger.__file__))
    if _coverage_ledger.CHECKOUT is not None:
        paths.extend(sorted((_coverage_ledger.CHECKOUT / _coverage_ledger.REGISTRY).glob("*.yaml")))
    return sha256(b"\0".join(part for path in paths for part in (path.name.encode(), path.read_bytes()))).hexdigest()


def binding(copy, sidecar, backends, runtime):
    return {"schema": SCHEMA, "harness_sha256": harness(), "digest": sidecar["digest"],
            "inputs": {name: record(copy / name) for name in (LOCK, "package.toml")},
            "archives": sidecar["archives"], "backends": sorted(backends), "runtime": runtime}


def _record(data):
    return {"sha256": sha256(data).hexdigest(), "size": len(data)}


def candidate(envelope, sidecar, key):
    """Use the unchanged local envelope only; never trust a naked normalized row."""
    loaded = envelope / "reports/loaded.json"
    report = envelope / REPORT
    try:
        if loaded.parent.is_symlink() or not all(store._regular(path) for path in (report, loaded, envelope / SIDECAR)):
            return None
        raw_report = report.read_bytes()
        previous = store.parse_json(raw_report)
        if (previous["schema"] != VERIFY_REPORT_SCHEMA or previous["gates"]["G7"]["status"] != "passed"
                or previous["g7_run"]["binding"] != key or previous["inputs"][SIDECAR] != record(envelope / SIDECAR)
                or any(previous[field] != sidecar[field] for field in ("id", "version", "digest", "tier", "parity"))):
            return None
        raw_loaded = loaded.read_bytes()
        if previous["g7_run"]["loaded"] != _record(raw_loaded):
            return None
        if old := previous.get("g7_reused_from"):
            if not re.fullmatch(r"[0-9a-f]{64}", old["sha256"]):
                return None
            # Exactly one hop: keep the original report, never grow a chain.
            source = envelope / "reports/g7" / f"{old['sha256']}.json"
            if source.parent.is_symlink() or source.relative_to(envelope).as_posix() != old["report"] or not store._regular(source):
                return None
            raw_report = source.read_bytes()
            if _record(raw_report) != {k: old[k] for k in ("sha256", "size")}:
                return None
            origin = store.parse_json(raw_report)
            if (origin.get("g7_reused_from") or origin["g7_run"] != previous["g7_run"]
                    or origin["schema"] != VERIFY_REPORT_SCHEMA or origin["gates"]["G7"]["status"] != "passed"
                    or any(origin[field] != previous[field] for field in ("id", "version", "digest", "tier"))
                    or {backend: {k: v for k, v in row.items() if k != "reused_from"}
                        for backend, row in previous["parity"].items() if row.get("reused_from") == old} != origin["parity"]):
                return None
            prior = origin
        else:
            prior = previous
        return store.parse_json(raw_loaded), raw_report, prior["parity"], previous["g7_run"]
    except (OSError, KeyError, TypeError, ValueError):
        return None


def loaded_record(path, payload):
    """Hash the exact bytes whose decoded value was normalized by G7."""
    try:
        if store._regular(path):
            data = path.read_bytes()
            if store.parse_json(data) == payload:
                return _record(data)
    except (OSError, ValueError):
        pass
    return None


def archive(envelope, raw_report):
    info = _record(raw_report)
    name = f"reports/g7/{info['sha256']}.json"
    path = envelope / name
    if path.parent.is_symlink():
        raise ValueError("G7 evidence directory cannot be a symlink")
    path.parent.mkdir(exist_ok=True)
    write_bytes(path, raw_report)
    return {"report": name, **info}


def clear_outputs(envelope):
    for name in ("portable.json", "portable-manifests.json", "loaded.json"):
        (envelope / "reports" / name).unlink(missing_ok=True)


if __name__ == "__main__":
    print(json.dumps(_probe(json.loads(sys.argv[1])), sort_keys=True))
