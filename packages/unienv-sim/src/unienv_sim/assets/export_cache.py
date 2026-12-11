"""Process-safe content-addressed exports; only complete directories are published."""
from __future__ import annotations

from dataclasses import asdict
import hashlib
import json
from pathlib import Path
import shutil
import re
from tempfile import TemporaryDirectory

from ..plugins._metadata import installed_version
from .cache_store import cache_home, entry_lock, lock, mark_used, start_expiry
from .loss_policy import LOSS_POLICY_VERSION
from .._quality import quality_kwargs, simplifier
from ._resources import fingerprint
from .convert import Diagnostic, ExportResult, LossEntry, LossReport


def root():
    return cache_home() / "exports"


_NATIVE = {"mujoco": ("mujoco",), "mjwarp": ("mujoco", "mujoco-warp", "warp-lang"), "mjx": ("mujoco", "mujoco-mjx"),
           "genesis": ("genesis-world", "quadrants"), "blender": ("bpy",), "isaaclab": ("isaaclab", "isaacsim"),
           "usd": ("usd-core",)}
_TARGET = {"mjcf": "mujoco", "urdf+glb": "genesis", "usd": "usd"}


def simulator_versions(backend, *, extra_packages=()):
    """Package versions only; never import a simulator to look up an export."""
    values = []
    for name in dict.fromkeys((f"unienv-sim-{backend}", *_NATIVE.get(backend, ()), *extra_packages)):
        version = installed_version(name)
        values.append(f"{name}=absent" if version is None else f"{name}=={version}")
    return tuple(values)


def _component(text):
    if re.fullmatch(r"[A-Za-z0-9+_.-]{1,80}", text) and text not in (".", ".."):
        return text
    return hashlib.sha256(text.encode()).hexdigest()


def _read(directory):
    manifest = directory / ".export.json"
    data = json.loads(manifest.read_text(encoding="utf-8"))
    return ExportResult(directory / data["path"], tuple(directory / p for p in data["files"]),
                        LossReport(tuple(LossEntry(**e) for e in data["loss"])),
                        tuple(Diagnostic(**d) for d in data["diagnostics"]))


def export_cached(ir, exporter, role, proxy, cache_dir=None, *, backend=None, target_versions=None,
                  visual_quality="lossless", collision_quality="lossless", static=False):
    if role not in (None, "physics", "render"):
        raise ValueError(f"invalid export role: {role!r}")
    options = quality_kwargs(visual_quality, collision_quality, static=static)
    opt = simplifier(visual_quality, collision_quality, proxy)
    if cache_dir is None:
        start_expiry(cache_home())
    base = (Path(cache_dir) if cache_dir is not None else root()).absolute()
    # A host bundle can write the very same compact IR document used for the
    # cache address. Avoid walking all inline geometry twice on a cache miss.
    prepare = getattr(exporter, "_prepare_cached", None)
    document, prepared_write = prepare(ir) if prepare is not None else (None, None)
    directory = base / fingerprint(ir, resource_cache=base / ".resources", _document=document)
    directory.mkdir(parents=True, exist_ok=True)
    key = f"p{LOSS_POLICY_VERSION}-{_component(exporter.target)}-{_component(exporter.version)}-{role or 'both'}"
    backend = backend or _TARGET.get(exporter.target)
    if backend:
        installed = simulator_versions(backend) if target_versions is None else tuple(target_versions)
        key += "-" + hashlib.sha256(repr((backend, installed)).encode()).hexdigest()[:16]
    if (cache_tags := getattr(exporter, "cache_tags", None)) and (tags := cache_tags(ir, role)):
        key += "-" + hashlib.sha256(repr(tags).encode()).hexdigest()[:16]
    export_binary = getattr(exporter, "export_cached", None) if exporter.target == "usd" else None
    if export_binary is not None:
        key += "-binary"
    quality_parts = getattr(ir, "_quality_parts", {})
    if options or proxy or any(v is not None or c is not None for _, v, c in quality_parts.values()):
        # Keep the historical default namespace; version quality transforms
        # separately (including proxy-only results produced without the extra).
        opt_version = installed_version("meshoptimizer") if opt is not None else "absent"
        tags = (4, visual_quality, collision_quality, bool(options.get("static")), opt_version,
                tuple(sorted(quality_parts.items())))
        key += "-" + hashlib.sha256(repr(tags).encode()).hexdigest()[:16]
    if proxy:
        key += "-proxy"
    final = directory / key
    with lock(entry_lock(final)):
        if final.is_dir():
            try:
                result = _read(final)
                if not all(p.is_file() for p in result.files):
                    raise FileNotFoundError("cached output is incomplete")
            except (OSError, ValueError, TypeError, KeyError):
                shutil.rmtree(final)
            else:
                mark_used(final)
                return result
        # A killed publisher may leave a private staging directory. Ownership of
        # this entry's kernel lock proves no writer can still be using it.
        for orphan in directory.glob(f".{key}-*"):
            shutil.rmtree(orphan, ignore_errors=True)
        with TemporaryDirectory(prefix=f".{key}-", dir=directory) as temp:
            staging = Path(temp) / "output"
            staging.mkdir()
            result = (prepared_write or export_binary or exporter.export)(ir, staging, role=role, proxy_visuals=proxy, **options)
            files = tuple(dict.fromkeys((result.path, *result.files)))
            names = [Path(p).resolve().relative_to(staging.resolve()).as_posix() for p in files]
            if not all((staging / p).is_file() for p in names):
                raise ValueError(f"{exporter.target} returned an output file that does not exist")
            if ".export.json" in names:
                raise ValueError(".export.json is reserved for the cache manifest")
            manifest = {"path": names[0], "files": names, "loss": [asdict(e) for e in result.loss.entries],
                        "diagnostics": [asdict(d) for d in result.diagnostics]}
            (staging / ".export.json").write_text(json.dumps(manifest), encoding="utf-8")
            try:
                staging.rename(final)
            except OSError:
                if not final.is_dir():
                    raise
        mark_used(final)
        return _read(final)
