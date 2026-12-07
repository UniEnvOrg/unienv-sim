"""Resolve explicit simulator interpreters without invoking an environment manager."""

import os
from pathlib import Path
import tomllib


def config_path():
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "unienv-sim/nightly.toml"


def read_config(path):
    """Return a local executable map and optional UniEnv source override."""
    try:
        with path.open("rb") as stream:
            config = tomllib.load(stream)
    except FileNotFoundError:
        config = {}
    values = config.get("python", {})
    if not isinstance(values, dict) or not all(isinstance(value, str) for value in values.values()):
        raise ValueError(f"{path}: expected python executable paths in a [python] table")
    source = config.get("uni_env_source")
    if source is not None and not isinstance(source, str):
        raise ValueError(f"{path}: uni_env_source must be a path")
    return values, source


def python_path(value):
    path = Path(value).expanduser()
    if not path.is_absolute() or not path.is_file() or not os.access(path, os.X_OK):
        raise ValueError(f"Not an absolute path to an executable Python: {value!r}")
    return path  # Do not resolve a virtualenv's Python symlink.
