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
SCHEMA = 1
RUNTIMES = {"mujoco": ("mujoco",), "mjwarp": ("mujoco", "mujoco-warp", "warp-lang"),
            "mjx": ("mujoco", "mujoco-mjx", "jax", "jaxlib"), "genesis": ("genesis-world",),
            "isaaclab": ("isaaclab", "isaacsim"), "isaaclab-newton": ("isaaclab", "newton"),
            "ovphysx": ("isaaclab", "ovphysx")}


def _probe(required):
    from importlib import metadata, util
    from platform import machine
    from unienv_sim.conformance.parity_evidence import _digest_sources

    # Read the actual import roots too: checkout overlays and editable
    # adapter installs often retain the same declared distribution versions.
    def sources(name):
        spec = util.find_spec(name)
        if spec is None or spec.origin is None:
            raise ValueError(f"Cannot fingerprint {name}")
        root = Path(spec.origin).resolve().parent
        return _digest_sources(root, root / "pyproject.toml")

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
            "distributions_sha256": env, "core_sha256": sources("unienv_sim")}
    found = {}
    for backend, natives in required.items():
        matches = [ep for ep in entries if ep.name == backend]
        if len(matches) != 1:
            raise ValueError(f"Cannot fingerprint provider for {backend}")
        ep, = matches
        found[backend] = {**core, "entry": ep.value, "adapter_version": ep.dist.version,
                          "adapter_sha256": sources(ep.module.split(".", 1)[0]),
                          "native_versions": {name: native(name) for name in natives}}
    return {"controller": core, "backends": found}


def runtime_fingerprints(backends, host_env):
    """Return None if the controller or any selected backend cannot be identified."""
    from unienv_sim.remote.launch import _env_interpreter
    from . import parity

    if parity.run is not parity._stock_run:
        return None  # A scratch/custom dispatcher can use entirely different runtimes.
    # Match _parity_runner's last-setting-wins dispatch and the host launcher.
    environments = dict(value.split("=", 1) for value in host_env)
    probes = {}
    try:
        for backend in sorted(backends):
            interpreter = _env_interpreter(environments[backend]) if backend in environments else sys.executable
            probes.setdefault(interpreter, {})[backend] = RUNTIMES[backend]
        probes.setdefault(sys.executable, {})
        result = {}
        for interpreter, required in probes.items():
            proc = subprocess.run([interpreter, "-m", __name__, json.dumps(required)], capture_output=True,
                                  check=True, timeout=30)
            info = store.parse_json(proc.stdout)
            if interpreter == sys.executable:
                result["controller"] = info["controller"]
            result.setdefault("backends", {}).update(info["backends"])
        if set(result["backends"]) != set(backends):
            return None
        # A change to dispatch (device, loader, conformance config, etc.) is
        # a cache miss. Do not expose local env values or paths in the report.
        prefixes = ("CUDA_", "NVIDIA_", "JAX_", "XLA_", "WARP_", "GENESIS_", "ISAAC_", "ISAACLAB_",
                    "OVPHYSX_", "NEWTON_", "MUJOCO_", "UNIENV_SIM_", "OMNI_KIT_")
        keys = {"PYTHONPATH", "LD_LIBRARY_PATH", "DYLD_LIBRARY_PATH"}
        relevant = {name: value for name, value in os.environ.items() if name in keys or name.startswith(prefixes)}
        cfg = Path("unienv_sim.toml")
        result["dispatch_sha256"] = sha256(_json_bytes({"host_env": environments,
            "environment": relevant, "interpreters": probes, "config": record(cfg) if cfg.is_file() else None})).hexdigest()
        return result
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError):
        return None


def harness():
    # The policy is separate from the core harness, whose import root is
    # hashed by the probe. Hash the publishing policy's own code, not v0.0.1.
    root = Path(__file__).parent
    return sha256(b"\0".join((root / name).read_bytes() for name in
                             ("_g7_reuse.py", "parity.py", "verify.py", "checks.py"))).hexdigest()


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
