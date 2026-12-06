"""Typed, strict JSON documents for the asset IR and overrides.

Dataclass unions carry a type-name discriminator. Regular typed tuples are JSON
arrays; tuples and infinities in untyped fields use escaped marker objects.
Decoding only instantiates dataclasses named by the schema, never imported names.
"""

from collections.abc import Mapping, Sequence
from dataclasses import fields, is_dataclass
from functools import lru_cache
from math import isinf, isnan
from types import UnionType
from typing import Any, Union, get_args, get_origin, get_type_hints

import numpy as np

from ..scene.dist import Choice, Dist, Fixed, Normal, Uniform

_DIST_TYPES = (Choice, Fixed, Normal, Uniform)
_RESERVED = {"_float", "_tuple", "_mapping", "_type"}


@lru_cache(maxsize=None)
def _hints(cls):
    return get_type_hints(cls)


def _options(schema):
    if get_origin(schema) in (Union, UnionType):
        return tuple(t for t in get_args(schema) if t is not type(None))
    return (schema,)


def _dataclass_options(options):
    out = []
    for option in options:
        if get_origin(option) is Dist:
            out.extend(_DIST_TYPES)
        elif is_dataclass(option):
            out.append(option)
    return out


def _sequence_item(schema, i):
    args = get_args(schema)
    if not args:
        return Any
    if get_origin(schema) is tuple and args[-1] is not Ellipsis:
        return args[i]
    return args[0]


def _container(options, value):
    if isinstance(value, Mapping):
        return next((t for t in options if get_origin(t) is Mapping), Any)
    if isinstance(value, (tuple, list)):
        return next((t for t in options if get_origin(t) in (tuple, list, Sequence)), Any)
    return Any


def encode(value, schema):
    if value is None:
        return None
    options = _options(schema)
    if is_dataclass(value) and not isinstance(value, type):
        cls = type(value)
        allowed = _dataclass_options(options)
        if cls not in allowed:
            raise TypeError(f"{cls.__name__} is not supported for {schema}")
        data = {f.name: encode(getattr(value, f.name), _hints(cls)[f.name]) for f in fields(cls)}
        if len(options) != 1 or options[0] is not cls:
            data["_type"] = cls.__name__
        return data
    if isinstance(value, (np.generic, np.ndarray)):
        return encode(value.tolist(), schema)
    if isinstance(value, Mapping):
        item = get_args(_container(options, value))
        if not all(isinstance(k, str) for k in value):
            raise TypeError("Asset JSON mapping keys must be strings")
        data = {k: encode(v, item[1] if item else Any) for k, v in value.items()}
        return {"_mapping": data} if _RESERVED & data.keys() else data
    if isinstance(value, (tuple, list)):
        seq = _container(options, value)
        data = [encode(v, _sequence_item(seq, i)) for i, v in enumerate(value)]
        return {"_tuple": data} if isinstance(value, tuple) and get_origin(seq) is not tuple else data
    if isinstance(value, float):
        if isnan(value):
            raise ValueError("NaN has no lossless equality round trip in asset JSON")
        if isinf(value):
            return {"_float": "+inf" if value > 0 else "-inf"}
    if isinstance(value, (str, int, float, bool)):
        return value
    raise TypeError(f"Not a JSON asset value: {value!r}")


def decode(value, schema):
    if value is None:
        return None
    options = _options(schema)
    if isinstance(value, Mapping):
        allowed = _dataclass_options(options)
        if "_type" in value:
            kind = value["_type"]
            cls = next((t for t in allowed if t.__name__ == kind), None)
            if cls is None:
                raise ValueError(f"Unknown asset JSON type {kind!r} for {schema}")
            hints = _hints(cls)
            return cls(**{k: decode(v, hints[k]) for k, v in value.items() if k != "_type"})
        if value.keys() == {"_float"}:
            if value["_float"] not in ("+inf", "-inf"):
                raise ValueError("Invalid asset JSON infinity marker")
            return float(value["_float"])
        if value.keys() == {"_tuple"}:
            seq = value["_tuple"]
            typed = _container(options, seq)
            return tuple(decode(v, _sequence_item(typed, i)) for i, v in enumerate(seq))
        if len(allowed) == 1 and allowed[0] in options:
            cls = allowed[0]
            hints = _hints(cls)
            return cls(**{k: decode(v, hints[k]) for k, v in value.items()})
        if allowed and not any(get_origin(t) is Mapping for t in options):
            raise ValueError(f"Asset JSON object for {schema} requires a _type tag")
        data = value["_mapping"] if value.keys() == {"_mapping"} else value
        item = get_args(_container(options, data))
        return {k: decode(v, item[1] if item else Any) for k, v in data.items()}
    if isinstance(value, (list, tuple)):
        seq = _container(options, value)
        args = get_args(seq)
        if get_origin(seq) is tuple and args and args[-1] is not Ellipsis and len(value) != len(args):
            raise ValueError(f"Expected {len(args)} asset JSON items, got {len(value)}")
        data = [decode(v, _sequence_item(seq, i)) for i, v in enumerate(value)]
        return tuple(data) if get_origin(seq) is tuple else data
    return value
