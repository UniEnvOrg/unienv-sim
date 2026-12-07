"""Cache installed metadata, never provider instances or live plugin selection."""

import os
import sys
from functools import lru_cache
from importlib import metadata


def _search_path():
    result = []
    for entry in sys.path:
        if not isinstance(entry, str):
            continue
        path = os.path.abspath(entry)
        try:
            stat = os.stat(path)
        except OSError:
            identity = None
        else:
            # Standard wheel installs/upgrades/removals add, replace or remove
            # dist-info entries. Also cover replacing an archive on sys.path.
            identity = stat.st_dev, stat.st_ino, stat.st_mtime_ns, stat.st_ctime_ns
        result.append((path, identity))
    return tuple(result)


@lru_cache(maxsize=64)
def _entry_points(source, group, search_path):
    return tuple(source(group=group))


def installed_entries(group, *, source=None):
    return _entry_points(metadata.entry_points if source is None else source, group, _search_path())


@lru_cache(maxsize=256)
def _installed_version(source, name, search_path):
    try:
        return source(name)
    except metadata.PackageNotFoundError:
        return None


def installed_version(name, *, source=None):
    """Return the installed version or None without importing the distribution."""
    return _installed_version(metadata.version if source is None else source, name, _search_path())


def refresh_plugins():
    """Forget installed metadata after installing or removing plugins in this process.

    Standard installs and removals invalidate automatically. Use this for
    in-place metadata edits that leave the import directory unchanged.
    Already imported Python modules are not reloaded.
    """
    _entry_points.cache_clear()
    _installed_version.cache_clear()
