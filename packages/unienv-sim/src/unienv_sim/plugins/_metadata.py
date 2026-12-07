"""Cache installed metadata, never provider instances or live plugin selection."""

import os
import stat
import sys
from functools import lru_cache
from importlib import metadata


_MAX_DIRECTORY_SCANS = 128
_MAX_ENTRY_POINT_QUERIES = 64
_MAX_DISTRIBUTION_VERSIONS = 256


def _identity(info):
    return info.st_dev, info.st_ino, info.st_mtime_ns, info.st_ctime_ns


@lru_cache(maxsize=_MAX_DIRECTORY_SCANS)
def _distributions(path, directory_identity):
    # directory_identity is a cache key, not an input to the scan.
    # Re-list only when the import directory changes. Its own timestamp is
    # not a cache key: ordinary source/output file churn is not an install.
    try:
        with os.scandir(path) as entries:
            found = []
            for entry in entries:
                if entry.name.lower().endswith((".dist-info", ".egg-info")) or entry.name == "EGG-INFO":
                    try:
                        found.append((entry.name, _identity(entry.stat())))
                    except FileNotFoundError:
                        continue  # Broken symlink or a concurrent uninstall.
        return tuple(sorted(found))
    except OSError:
        return ()


def _search_path():
    result = []
    for entry in sys.path:
        if not isinstance(entry, str):
            continue
        path = os.path.abspath(entry)
        try:
            info = os.stat(path)
        except OSError:
            identity = None
        else:
            identity = _identity(info)
            if stat.S_ISDIR(info.st_mode):
                identity = _distributions(path, identity)
        result.append((path, identity))
    return tuple(result)


@lru_cache(maxsize=_MAX_ENTRY_POINT_QUERIES)
def _entry_points(source, group, search_path):
    # search_path is an invalidation key for installed metadata.
    return tuple(source(group=group))


def installed_entries(group, *, source=None):
    return _entry_points(metadata.entry_points if source is None else source, group, _search_path())


@lru_cache(maxsize=_MAX_DISTRIBUTION_VERSIONS)
def _installed_version(source, name, search_path):
    # search_path is an invalidation key for installed metadata.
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
    _distributions.cache_clear()
    _entry_points.cache_clear()
    _installed_version.cache_clear()
