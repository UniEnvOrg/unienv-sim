"""Process-safe content-addressed exports; only complete directories are published."""
from __future__ import annotations

from contextlib import contextmanager
from dataclasses import asdict
import hashlib
import json
import os
from pathlib import Path
import re
from tempfile import TemporaryDirectory

from ._resources import fingerprint
from .convert import Diagnostic, ExportResult, LossEntry, LossReport


def root():
    return Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "unienv_sim" / "exports"


def _component(text):
    if re.fullmatch(r"[A-Za-z0-9+_.-]{1,80}", text) and text not in (".", ".."):
        return text
    return hashlib.sha256(text.encode()).hexdigest()


@contextmanager
def _lock(path):
    try:
        import fcntl
    except ImportError:  # Windows still gets atomic publication, but may do duplicate work.
        yield
        return
    # Never unlink a lock inode: another process may already be waiting on it.
    with path.open("ab") as stream:
        fcntl.flock(stream, fcntl.LOCK_EX)
        yield


def _read(directory):
    manifest = directory / ".export.json"
    data = json.loads(manifest.read_text(encoding="utf-8"))
    return ExportResult(directory / data["path"], tuple(directory / p for p in data["files"]),
                        LossReport(tuple(LossEntry(**e) for e in data["loss"])),
                        tuple(Diagnostic(**d) for d in data["diagnostics"]))


def export_cached(ir, exporter, role, proxy, cache_dir=None):
    if role not in (None, "physics", "render"):
        raise ValueError(f"invalid export role: {role!r}")
    base = (Path(cache_dir) if cache_dir is not None else root()).absolute()
    directory = base / fingerprint(ir, resource_cache=base / ".resources")
    directory.mkdir(parents=True, exist_ok=True)
    key = f"{_component(exporter.target)}-{_component(exporter.version)}-{role or 'both'}"
    if proxy:
        key += "-proxy"
    final = directory / key
    if final.is_dir():
        return _read(final)
    with _lock(directory / f".{key}.lock"):
        if final.is_dir():
            return _read(final)
        with TemporaryDirectory(prefix=f".{key}-", dir=directory) as temp:
            staging = Path(temp) / "output"
            staging.mkdir()
            result = exporter.export(ir, staging, role=role, proxy_visuals=proxy)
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
        return _read(final)
