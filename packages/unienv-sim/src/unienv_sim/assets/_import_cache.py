"""Disk cache for authoritative MJCF imports with a complete local dependency list."""
from dataclasses import asdict
import os
from pathlib import Path

from .loss_policy import LOSS_POLICY_VERSION
from . import _stat_cache as cache
from .cache_store import entry_lock, lock
from .convert import Diagnostic, ImportResult, LossEntry, LossReport
from .ir import AssetIR


def load_mjcf(importer, path):
    # Lazy optional library, like MJCFImporter.load. Keep its usual error path.
    try:
        import mujoco
    except (ImportError, OSError):
        return importer.load(path)
    if os.environ.get("UNIENV_SIM_DISABLE_IMPORT_CACHE") == "1":
        return importer.load(path)
    # Version the stat-cache policy without changing serialized importer provenance.
    key = f"2:{LOSS_POLICY_VERSION}:{mujoco.__version__}:{importer.version}:{path}"
    file = cache.entry(cache.cache_dir("imports"), key)
    from contextlib import ExitStack

    with ExitStack() as stack:
        try:
            stack.enter_context(lock(entry_lock(file)))
        except OSError:
            return importer.load(path)
        return _load_locked(importer, path, mujoco, file)


def _load_locked(importer, path, mujoco, file):
    payload = cache.read(file)
    if isinstance(payload, dict):
        try:
            inputs = payload["inputs"]
            if str(path) in inputs:
                if all(cache.snapshot(Path(p)) == s for p, s in inputs.items()):
                    return ImportResult(AssetIR.from_dict(payload["ir"]), tuple(Diagnostic(**d) for d in payload["diagnostics"]),
                                        LossReport(tuple(LossEntry(**x) for x in payload["loss"])), payload["native_files"],
                                        payload["authored_equality_tuning"], tuple(payload["source_timesteps"]))
                # Native file caching can overlook same-mtime mesh edits.
                # Drop its process cache only after a known dependency changed.
                mujoco.mj_clearCache(mujoco.mj_getCache())
        except (OSError, ValueError, TypeError, KeyError, AttributeError):
            pass
    result, inputs = importer._load_cacheable(path)
    if inputs:
        cache.write(file, {"inputs": inputs, "ir": result.ir.to_dict(), "diagnostics": [asdict(d) for d in result.diagnostics],
                           "loss": [asdict(x) for x in result.loss.entries], "native_files": result.native_files,
                           "authored_equality_tuning": result.authored_equality_tuning,
                           "source_timesteps": result.source_timesteps})
    return result
