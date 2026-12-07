"""Cache installed metadata, never provider instances or live plugin selection."""

import os
import sys
from functools import lru_cache
from importlib import metadata


def _search_path():
    path = tuple(sys.path)
    # The same relative sys.path may resolve to different installs after chdir.
    return (path, None if all(os.path.isabs(p) for p in path if isinstance(p, str)) else os.getcwd())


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

    Changes to sys.path, UNIENV_SIM_DISABLE, and explicit runtime registrations
    do not require calling this. Already imported Python modules are not reloaded.
    """
    _entry_points.cache_clear()
    _installed_version.cache_clear()
