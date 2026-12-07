"""Resolve explicit simulator interpreters without invoking an environment manager."""

import os
from pathlib import Path
import tomllib


def config_path():
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "unienv-sim/nightly.toml"


def read_interpreters(path):
    try:
        with path.open("rb") as stream:
            values = tomllib.load(stream)["python"]
    except FileNotFoundError:
        return {}
    except KeyError as exc:
        raise ValueError(f"{path}: expected a [python] table") from exc
    if not isinstance(values, dict) or not all(isinstance(value, str) for value in values.values()):
        raise ValueError(f"{path}: expected python executable paths in a [python] table")
    return values


def python_path(value):
    path = Path(value).expanduser()
    if not path.is_absolute() or not path.is_file() or not os.access(path, os.X_OK):
        raise ValueError(f"Not an absolute path to an executable Python: {value!r}")
    return path  # Do not resolve a virtualenv's Python symlink.
