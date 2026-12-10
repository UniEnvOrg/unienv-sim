"""Shared cache layout, advisory locks and eviction for disposable derived files."""
from contextlib import contextmanager
import logging
import os
from pathlib import Path
import re
import shutil
import sys
from tempfile import NamedTemporaryFile
from threading import Lock, Thread
from time import sleep, time
from uuid import uuid4

_LOG = logging.getLogger(__name__)
_DAY = 86400
_STARTED = {}
_GUARD = Lock()


def cache_home():
    if override := os.environ.get("UNIENV_SIM_CACHE"):
        return Path(override).expanduser().absolute()
    if sys.platform == "darwin":
        return Path.home() / "Library/Caches/unienv_sim"
    if sys.platform == "win32":
        return Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData/Local") / "unienv_sim/Cache"
    return Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "unienv_sim"


@contextmanager
def lock(path, *, blocking=True):
    """Kernel releases the lock on exit/crash; never remove lock files or split the inode."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a+b") as stream:
        if os.name == "nt":
            import errno
            import msvcrt

            while True:
                try:
                    stream.seek(0)
                    msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
                    break
                except OSError as exc:
                    if exc.errno not in (errno.EACCES, errno.EDEADLK, errno.EAGAIN):
                        raise
                    if not blocking:
                        yield False
                        return
                    sleep(.05)
        else:
            import fcntl

            try:
                fcntl.flock(stream, fcntl.LOCK_EX | (0 if blocking else fcntl.LOCK_NB))
            except BlockingIOError:
                yield False
                return
        yield True


def mark_used(path):
    try:
        # File entries (import JSON) aren't rewritten on hits; the timestamp
        # is maintained explicitly on a separate file, not inferred from atime.
        last_use(path).touch()
    except OSError:
        pass


def last_use(path):
    return path / ".last-use" if path.is_dir() else path.with_suffix(".last-use")


def entry_lock(path):
    return path.parent / f".{path.name}.lock"


def derived_file(domain, digest, suffix, write, *, read=None):
    """Materialize an artifact atomically; optionally validate/read under its lock."""
    root = cache_home()
    path = root / "derived" / domain / (digest + suffix)
    with lock(entry_lock(path)):
        existing = path.is_file()
        result = path
        if existing and read is not None:
            try:
                result = read(path)
            except (OSError, ValueError):
                existing = False
        if not existing:
            # Close before handing the path to encoders (also works on Windows).
            with NamedTemporaryFile(dir=path.parent, prefix=".pending-", suffix=suffix, delete=False) as temp:
                pending = Path(temp.name)
            try:
                write(pending)
                if read is not None:
                    result = read(pending)
                os.replace(pending, path)
            finally:
                pending.unlink(missing_ok=True)
        mark_used(path)
    start_expiry(root)
    return result


_RELEASE = re.compile(r"[0-9]+\.[0-9]+\.[0-9]+(?:-[0-9A-Za-z.-]+)?(?:\+[0-9A-Za-z.-]+)?")
_PACKAGE_SEGMENT = re.compile(r"[a-z0-9_]+")


def _releases(path, depth):
    try:
        children = list(path.iterdir())
    except FileNotFoundError:
        return
    for child in children:
        if child.is_symlink() or not child.is_dir():
            continue
        if _PACKAGE_SEGMENT.fullmatch(child.name):
            yield from _releases(child, depth + 1)
        elif depth >= 2 and _RELEASE.fullmatch(child.name):
            stamp = child / ".complete"
            if not stamp.is_symlink() and stamp.is_file():
                yield child


def _entries(root):
    yield from (p for p in (root / "derived").glob("*/*") if not p.name.startswith(".")
                and p.is_file() and p.suffix != ".last-use")
    yield from (p.parent for p in (root / "exports").glob("*/*/.export.json") if not p.is_symlink())
    for scope in ("imports", "consistency"):
        yield from (root / scope).glob("*/*.json")
    yield from (p.parent for p in (root / "meshes").glob("*/.mesh.json") if not p.is_symlink())
    yield from (root / "materials").glob("*.png")
    yield from (root / "deformables").glob("*.npz")
    yield from (root / "calibration").glob("*.json")
    yield from (root / "exports/.resources").glob("*/*.json")
    # Only published versions, never a staged extraction or a resolver lock.
    for repo in (root / "packages").glob("*/*"):
        if (repo.is_dir() and not repo.is_symlink() and not repo.parent.is_symlink()
                and not repo.parent.name.startswith(".") and not repo.name.startswith(".")):
            yield from _releases(repo, 0)


def _stamp(path):
    try:
        return last_use(path).stat().st_mtime
    except FileNotFoundError:
        return path.stat().st_mtime


def _size(path):
    try:
        return sum(p.stat().st_size for p in path.rglob("*") if p.is_file()) if path.is_dir() else path.stat().st_size
    except FileNotFoundError:
        return 0


def _discard(path, *, before, root):
    garbage = None
    try:
        with lock(entry_lock(path), blocking=False) as acquired:
            if not acquired or _stamp(path) > before:
                return False
            garbage = root / ".trash" / uuid4().hex
            garbage.parent.mkdir(exist_ok=True)
            marker = last_use(path)
            path.rename(garbage)
            if marker.parent != path:
                marker.unlink(missing_ok=True)
        return True
    except OSError:
        return False
    finally:
        if garbage is not None:
            if garbage.is_dir():
                shutil.rmtree(garbage, ignore_errors=True)
            else:
                garbage.unlink(missing_ok=True)


def prune(*, max_size=None, older_than=None, root=None):
    """Evict least recently used complete entries; never evict a locked entry."""
    root = cache_home() if root is None else Path(root)
    root.mkdir(parents=True, exist_ok=True)
    with lock(root / ".eviction.lock"):
        return _prune(root, max_size=max_size, older_than=older_than)


def _prune(root, *, max_size=None, older_than=None):
    candidates = []
    for path in _entries(root):
        if path.is_symlink():
            continue
        try:
            candidates.append((_stamp(path), _size(path) if max_size is not None else 0, path))
        except OSError:
            pass
    remaining = sum(size for _, size, _ in candidates)
    removed = 0
    for stamp, size, path in sorted(candidates):
        if (older_than is not None and stamp <= older_than) or (max_size is not None and remaining > max_size):
            if _discard(path, before=stamp, root=root):
                remaining -= size
                removed += 1
    return {"removed": removed, "remaining_bytes": remaining if max_size is not None else None}


def start_expiry(root):
    try:
        days = float(os.environ.get("UNIENV_SIM_CACHE_MAX_AGE_DAYS", "30"))
    except ValueError:
        days = 30.
    from math import isfinite

    if not isfinite(days) or not days > 0:
        return
    now = time()
    with _GUARD:
        if now - _STARTED.get(root, 0) < _DAY:
            return
        _STARTED[root] = now

    def sweep():
        try:
            with lock(root / ".eviction.lock", blocking=False) as acquired:
                marker = root / ".last-sweep"
                if not acquired or (marker.exists() and time() - marker.stat().st_mtime < _DAY):
                    return
                marker.touch()
                _prune(root, older_than=time() - days * _DAY)
        except OSError as exc:
            _LOG.debug("Asset cache expiry: %s", exc)

    Thread(target=sweep, name="unienv-sim-cache-expiry", daemon=True).start()
