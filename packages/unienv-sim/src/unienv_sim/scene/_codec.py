"""Plain scene documents. Assets are references, not embedded IR or imported on decode."""

from collections.abc import Mapping, Sequence
from dataclasses import fields, is_dataclass
from math import isfinite
from pathlib import PurePath
from typing import Any, Union, get_args, get_origin, get_type_hints

import numpy as np

from .dist import Choice, Dist, Fixed, Normal, Uniform

_DISTS = {cls.__name__: cls for cls in (Fixed, Uniform, Normal, Choice)}


def encode(value):
    from ..assets.asset import Asset
    from ..assets.ir import Geometry

    if isinstance(value, Asset):
        return encode(value.sources)
    if isinstance(value, Dist) and type(value) not in _DISTS.values():
        raise TypeError(f"Cannot serialize distribution {type(value).__name__}")
    if is_dataclass(value) and not isinstance(value, type):
        data = {f.name: encode(getattr(value, f.name)) for f in fields(value)}
        if isinstance(value, Dist):
            data["_dist"] = type(value).__name__
        elif type(value) in get_args(Geometry):
            # Capsule and cylinder have identical fields, so a shape tag is necessary.
            data["_geometry"] = type(value).__name__
        return data
    if isinstance(value, Mapping):
        if not all(isinstance(k, str) for k in value):
            raise TypeError("Scene document mapping keys must be strings")
        return {k: encode(v) for k, v in value.items()}
    if isinstance(value, (np.ndarray, np.generic)):
        return encode(value.tolist())
    if isinstance(value, PurePath):
        return str(value)
    if isinstance(value, (str, bool, int)) or value is None:
        return value
    if isinstance(value, float) and isfinite(value):
        return value
    if isinstance(value, Sequence):
        return [encode(v) for v in value]
    raise TypeError(f"Not a JSON scene value: {value!r}")


def decode(value, annotation):
    from ..assets.asset import Asset
    from ..assets.ir import Geometry
    from ..assets.overrides import AssetOverrides

    if value is None or annotation is Any:
        return value
    origin, args = get_origin(annotation), get_args(annotation)
    if origin is Union:
        geometries = {t.__name__: t for t in args if t in get_args(Geometry)}
        if geometries and isinstance(value, Mapping):
            data = dict(value)
            kind = data.pop("_geometry", None)
            if kind not in geometries:
                raise ValueError(f"Expected geometry tag in {sorted(geometries)}, got {kind!r}")
            return decode(data, geometries[kind])
        dist = next((t for t in args if get_origin(t) is Dist), None)
        if dist is not None:
            inner = get_args(dist)[0]
            if isinstance(value, Mapping) and "_dist" in value:
                params = dict(value)
                kind = params.pop("_dist")
                if kind not in _DISTS:
                    raise ValueError(f"Unknown distribution type {kind!r}")
                if kind == "Choice":
                    params["options"] = [decode(option, inner) for option in params["options"]]
                elif kind == "Fixed":
                    params["value"] = decode(params["value"], inner)
                return _DISTS[kind](**params)
            return decode(value, inner)
        for t in args:
            if ((isinstance(value, Mapping) and (get_origin(t) is Mapping or is_dataclass(t)))
                or (isinstance(value, list) and get_origin(t) in (Sequence, tuple))
                or (isinstance(t, type) and isinstance(value, t))):
                return decode(value, t)
        return value
    if is_dataclass(annotation) and isinstance(value, Mapping):
        annotations = get_type_hints(annotation, localns={"Asset": Asset, "AssetOverrides": AssetOverrides})
        return annotation(**{k: decode(v, annotations[k]) for k, v in value.items()})
    if origin is tuple:
        if len(args) == 2 and args[1] is Ellipsis:
            return tuple(decode(v, args[0]) for v in value)
        if len(args) != len(value):
            raise ValueError(f"Expected {len(args)} values, got {len(value)}")
        return tuple(decode(v, t) for v, t in zip(value, args))
    if origin is Sequence:
        return [decode(v, args[0]) for v in value]
    if origin is Mapping:
        return {k: decode(v, args[1]) for k, v in value.items()}
    return value
