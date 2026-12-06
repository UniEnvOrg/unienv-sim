"""Bridge to shared serialization, with a lossless IR fallback for untyped fields.

The scene codec on main has no type annotation for values in native contact
parameter dictionaries. It may turn tuples there into lists, or refuse untyped
infinities. Retain the tagged IR codec until the shared asset codec covers these.
"""
from __future__ import annotations

from dataclasses import fields, is_dataclass
from collections.abc import Mapping
from pathlib import Path

import numpy as np


def encode(value):
    if is_dataclass(value):
        return {"$type": type(value).__name__, **{f.name: encode(getattr(value, f.name)) for f in fields(value)}}
    if isinstance(value, Mapping):
        return {k: encode(v) for k, v in value.items()}
    if isinstance(value, tuple):
        return {"$tuple": [encode(x) for x in value]}
    if isinstance(value, list):
        return [encode(x) for x in value]
    if isinstance(value, (np.ndarray, np.generic)):
        return encode(value.tolist())
    if isinstance(value, Path):
        return {"$path": str(value)}
    if isinstance(value, float) and not (-float("inf") < value < float("inf")):
        return {"$float": repr(value)}
    return value


def decode(value):
    if isinstance(value, list):
        return [decode(x) for x in value]
    if not isinstance(value, dict):
        return value
    if set(value) == {"$tuple"}:
        return tuple(decode(x) for x in value["$tuple"])
    if set(value) == {"$path"}:
        return Path(value["$path"])
    if set(value) == {"$float"}:
        return float(value["$float"])
    if "$type" in value:
        from ..scene import dist, spec
        from . import ir, overrides

        name = value["$type"]
        for module in (ir, overrides, dist, spec):
            cls = getattr(module, name, None)
            if isinstance(cls, type) and is_dataclass(cls) and cls.__module__ == module.__name__:
                return cls(**{k: decode(v) for k, v in value.items() if k != "$type"})
        raise ValueError(f"unrecognized JSON dataclass {name!r}")
    return {k: decode(v) for k, v in value.items()}


def dump(value):
    from .ir import AssetIR

    if not isinstance(value, AssetIR):
        return value.to_dict()
    try:
        data = value.to_dict()
        if AssetIR.from_dict(data) == value:
            return data
    except (TypeError, ValueError):
        pass
    return encode(value)


def load(cls, payload):
    if "$type" in payload:
        result = decode(payload)
    else:
        result = cls.from_dict(payload)
    if not isinstance(result, cls):
        raise ValueError(f"expected {cls.__name__} JSON")
    return result
