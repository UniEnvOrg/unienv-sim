"""Plain JSON scene/asset documents with typed unions and asset references."""

from collections.abc import Mapping, Sequence
from dataclasses import fields, is_dataclass
from functools import lru_cache
from math import isfinite, isinf
from pathlib import PurePath
from types import UnionType
from typing import Any, Union, get_args, get_origin, get_type_hints

import numpy as np

from .dist import Choice, Dist, Fixed, Normal, Uniform

_DISTS = {cls.__name__: cls for cls in (Fixed, Uniform, Normal, Choice)}
_UNIONS = (Union, UnionType)
_MARKERS = ("_float", "_tuple", "_mapping")


@lru_cache(maxsize=None)
def _hints(cls):
    from ..assets.asset import Asset
    from ..assets.overrides import AssetOverrides

    return get_type_hints(cls, localns={"Asset": Asset, "AssetOverrides": AssetOverrides})


def _alternatives(annotation):
    if get_origin(annotation) in _UNIONS:
        return {t.__name__: t for t in get_args(annotation) if is_dataclass(t)}
    return {}


def _container(annotation, origins):
    if get_origin(annotation) in origins:
        return annotation
    if get_origin(annotation) in _UNIONS:
        return next((t for t in get_args(annotation) if get_origin(t) in origins), Any)
    return Any


def encode(value, annotation=Any):
    from ..assets.asset import Asset

    if isinstance(value, Asset):
        return encode(value.sources)
    if isinstance(value, Dist) and type(value) not in _DISTS.values():
        raise TypeError(f"Cannot serialize distribution {type(value).__name__}")
    if is_dataclass(value) and not isinstance(value, type):
        cls = type(value)
        hints = _hints(cls)
        data = {f.name: encode(getattr(value, f.name), hints[f.name]) for f in fields(value)}
        if isinstance(value, Dist):
            data["_dist"] = cls.__name__
        elif len(_alternatives(annotation)) > 1:
            # In particular, geometry variants may have identical fields.
            data["_type"] = cls.__name__
        return data
    if isinstance(value, Mapping):
        if not all(isinstance(k, str) for k in value):
            raise TypeError("Scene document mapping keys must be strings")
        args = get_args(_container(annotation, (Mapping, dict)))
        data = {k: encode(v, args[1] if args else Any) for k, v in value.items()}
        # Backend extras are arbitrary string-keyed mappings, including marker-like keys.
        return {"_mapping": data} if len(data) == 1 and any(key in data for key in _MARKERS) else data
    if isinstance(value, (np.ndarray, np.generic)):
        return encode(value.tolist(), annotation)
    if isinstance(value, PurePath):
        return str(value)
    if isinstance(value, (str, bool, int)) or value is None:
        return value
    if isinstance(value, float):
        if isfinite(value):
            return value
        if isinf(value):
            return {"_float": "inf" if value > 0 else "-inf"}
    if isinstance(value, Sequence):
        seq = _container(annotation, (Sequence, tuple, list))
        args = get_args(seq)
        if args and get_origin(seq) is tuple and args[-1] is not Ellipsis:
            return [encode(v, t) for v, t in zip(value, args, strict=True)]
        data = [encode(v, args[0] if args else Any) for v in value]
        # A tuple in a typed tuple field is inferred on decode; generic Sequence
        # and opaque fields (including backend dictionaries) require a marker.
        return {"_tuple": data} if isinstance(value, tuple) and get_origin(seq) is not tuple else data
    raise TypeError(f"Not a JSON scene value: {value!r}")


def decode(value, annotation):
    if value is None:
        return value
    origin, args = get_origin(annotation), get_args(annotation)
    if isinstance(value, Mapping):
        if value.keys() == {"_mapping"}:
            params = get_args(_container(annotation, (Mapping, dict)))
            inner = params[1] if params else Any
            return {k: decode(v, inner) for k, v in value["_mapping"].items()}
        if value.keys() == {"_tuple"}:
            seq = value["_tuple"]
            typed = _container(annotation, (Sequence, tuple, list))
            decoded = decode(seq, typed)
            return tuple(decoded)
        if value.keys() == {"_float"}:
            if value["_float"] not in {"inf", "-inf"}:
                raise ValueError(f"Unknown special float {value['_float']!r}")
            return float(value["_float"])
    if annotation is Any or annotation is object:
        if isinstance(value, Mapping):
            return {k: decode(v, Any) for k, v in value.items()}
        if isinstance(value, list):
            return [decode(v, Any) for v in value]
        return value
    if origin in _UNIONS:
        alternatives = _alternatives(annotation)
        if len(alternatives) > 1 and isinstance(value, Mapping):
            data = dict(value)
            kind = data.pop("_type", data.pop("_geometry", None))
            if kind not in alternatives:
                raise ValueError(f"Expected a _type tag in {sorted(alternatives)}, got {kind!r}")
            return decode(data, alternatives[kind])
        dist = next((t for t in args if get_origin(t) is Dist), None)
        if dist is not None:
            inner = get_args(dist)[0]
            if isinstance(value, Mapping) and "_dist" in value:
                params = dict(value)
                kind = params.pop("_dist")
                if kind not in _DISTS:
                    raise ValueError(f"Unknown distribution type {kind!r}")
                cls = _DISTS[kind]
                hints = dict(_hints(cls))
                if kind == "Choice":
                    hints["options"] = Sequence[inner]
                elif kind == "Fixed":
                    hints["value"] = inner
                return cls(**{k: decode(v, hints.get(k, Any)) for k, v in params.items()})
            return decode(value, inner)
        for t in args:
            if ((isinstance(value, Mapping) and (get_origin(t) in (Mapping, dict) or is_dataclass(t)))
                or (isinstance(value, list) and get_origin(t) in (Sequence, tuple, list))
                or (isinstance(t, type) and isinstance(value, t))):
                return decode(value, t)
        return value
    if is_dataclass(annotation) and isinstance(value, Mapping):
        annotations = _hints(annotation)
        return annotation(**{k: decode(v, annotations[k]) for k, v in value.items()})
    if origin is tuple:
        if len(args) == 2 and args[1] is Ellipsis:
            return tuple(decode(v, args[0]) for v in value)
        if len(args) != len(value):
            raise ValueError(f"Expected {len(args)} values, got {len(value)}")
        return tuple(decode(v, t) for v, t in zip(value, args))
    if origin in (Sequence, list):
        return [decode(v, args[0]) for v in value]
    if origin in (Mapping, dict):
        return {k: decode(v, args[1]) for k, v in value.items()}
    return value
