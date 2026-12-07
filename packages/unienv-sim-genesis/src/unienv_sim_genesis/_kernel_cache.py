"""Recover from orphaned Quadrants offline-cache locks before Genesis init."""

import logging
import os
from pathlib import Path
import stat
import time

_LOG = logging.getLogger(__name__)
_STALE_AGE_SECONDS = 600


def _cache_dir():
    path = os.environ.get("QD_OFFLINE_CACHE_FILE_PATH")
    if path:
        return Path(path).expanduser()
    # Ask Quadrants so we respect platform defaults and XDG_CACHE_HOME. Do not
    # initialize its runtime or import this module during backend discovery.
    from quadrants._lib import core

    return Path(core.CompileConfig().offline_cache_file_path)


def remove_stale_kernel_cache_lock():
    """Remove only the known Quadrants 1.4 lock, never entries or fresh locks.

    Quadrants 1.4 creates an empty file for a short cache operation. Its
    owner cannot be identified after a crash, so age is a conservative
    heuristic, not a liveness check. Set UNIENV_GENESIS_KEEP_KERNEL_CACHE_LOCKS
    to opt out (for example when using a slow shared filesystem).
    """
    if os.environ.get("UNIENV_GENESIS_KEEP_KERNEL_CACHE_LOCKS"):
        return
    try:
        lock = _cache_dir() / "kernel_compilation_manager" / "qdcache.lock"
    except (AttributeError, ImportError, OSError, ValueError) as exc:
        _LOG.debug("Cannot find the Genesis kernel cache: %s", exc)
        return
    try:
        info = lock.lstat()
        if not stat.S_ISREG(info.st_mode) or info.st_size != 0 or info.st_mtime > time.time() - _STALE_AGE_SECONDS:
            return
        # An old lock might have been released and replaced since lstat().
        if lock.lstat() != info:
            return
        lock.unlink()
    except FileNotFoundError:
        return
    except OSError as exc:
        _LOG.warning("Could not check or remove the Genesis kernel cache lock %s: %s", lock, exc)
        return
    _LOG.warning("Removed stale Genesis kernel cache lock %s (%.0f minutes old)", lock,
                 (time.time() - info.st_mtime) / 60)
