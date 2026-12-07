"""Helpers for disposable, stat-validated content caches (never deserialize code)."""
from __future__ import annotations

from hashlib import sha256
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile


def cache_dir(name):
    return Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "unienv_sim" / name


def entry(root, key):
    h = sha256(key.encode("utf-8", errors="surrogateescape")).hexdigest()
    return root / h[:2] / f"{h[2:]}.json"


def snapshot(path):
    """Include ctime (not resettable with utime), identity and symlink resolution."""
    try:
        s = path.stat()
    except FileNotFoundError:
        return None
    return [str(path.resolve()), s.st_dev, s.st_ino, s.st_mode, s.st_size, s.st_mtime_ns, s.st_ctime_ns]


def read(path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def write(path, data):
    """Best effort, unique staging file plus atomic publication across processes."""
    temp = None
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as stream:
            temp = Path(stream.name)
            json.dump(data, stream, separators=(",", ":"), allow_nan=False)
        temp.replace(path)
    except (OSError, ValueError, TypeError):
        pass  # A cache cannot make a valid asset fail to load.
    finally:
        if temp is not None:
            try:
                temp.unlink(missing_ok=True)
            except OSError:
                pass
