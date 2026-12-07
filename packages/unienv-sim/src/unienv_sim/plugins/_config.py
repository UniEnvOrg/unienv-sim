"""The working-directory UniEnv Sim configuration, refreshed on file edits."""

from functools import lru_cache
from pathlib import Path
from stat import S_ISREG


@lru_cache(maxsize=16)
def _read_config(path, identity):
    # identity is part of the cache key, not an input to the TOML parser.
    try:
        import tomllib
    except ImportError:  # Python 3.10
        import tomli as tomllib
    with path.open("rb") as file:
        return tomllib.load(file)


def load_config(path="unienv_sim.toml"):
    """Return the current document (callers treat this cached mapping as read-only)."""
    path = Path(path).resolve()
    try:
        info = path.stat()
    except (FileNotFoundError, NotADirectoryError):
        return {}
    if not S_ISREG(info.st_mode):
        return {}
    identity = (info.st_dev, info.st_ino, info.st_mtime_ns, info.st_ctime_ns, info.st_size)
    return _read_config(path, identity)
