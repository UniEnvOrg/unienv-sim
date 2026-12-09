"""Validate and prefix portable controller defaults stored in asset metadata."""
from collections.abc import Mapping
from math import isfinite


_ENUMS = {
    "mode": ("absolute", "delta"), "frame": ("base", "world"),
    "rotation": ("quat_wxyz", "axis_angle"), "solver": ("native", "portable"),
}
_JOINT_FIELDS = ("joints", "gripper_joints")
_TARGET_FIELDS = ("open_targets", "close_targets")


def _name(value):
    return isinstance(value, str) and bool(value.strip())


def _number(value):
    return type(value) in (int, float) and isfinite(value)


def _names(value):
    return isinstance(value, (tuple, list)) and all(map(_name, value)) and len(set(value)) == len(value)


def _table(value, test):
    return isinstance(value, Mapping) and all(_name(k) and test(v) for k, v in value.items())


def controller_defaults(table, *, links=None, joints=None):
    """Validate a full table or partial override; names are checked against an IR when supplied."""
    if not _table(table, lambda row: isinstance(row, Mapping)):
        raise ValueError("controllers must map nonempty controller names to tables")
    result = {}
    for name, row in table.items():
        result[name] = copy = {}
        for field, value in row.items():
            if field == "links":
                ok = _name(value) or (_names(value) and bool(value))
                ok = ok and (links is None or set((value,) if isinstance(value, str) else value) <= links)
            elif field in _JOINT_FIELDS:
                ok = _names(value) and (joints is None or set(value) <= joints)
            elif field in _TARGET_FIELDS:
                ok = _table(value, _number) and (joints is None or value.keys() <= joints)
            elif field in _ENUMS:
                ok = isinstance(value, str) and value in _ENUMS[field]
            elif field == "max_joint_speed":
                ok = (_number(value) and value > 0) or (
                    _table(value, lambda v: _number(v) and v > 0) and (joints is None or value.keys() <= joints))
            elif field == "home_joint_speed":
                ok = _number(value) and value > 0
            else:
                ok = False
            if not ok:
                raise ValueError(f"Invalid controller default {name}.{field}: {value!r}")
            copy[field] = dict(value) if isinstance(value, Mapping) else list(value) if isinstance(value, (list, tuple)) else value
    return result


def prefix_controllers(table, prefix):
    def remap(field, value):
        if field == "links" and isinstance(value, str):
            return prefix + value
        if field == "links" or field in _JOINT_FIELDS:
            return [prefix + name for name in value]
        if isinstance(value, Mapping):  # target and speed maps are joint-keyed
            return {prefix + name: v for name, v in value.items()}
        return value

    return {prefix + name: {field: remap(field, value) for field, value in row.items()} for name, row in table.items()}
