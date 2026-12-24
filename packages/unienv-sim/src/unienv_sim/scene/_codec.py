"""Plain JSON scene/asset documents with typed unions and asset references."""

from collections.abc import Mapping, Sequence
from dataclasses import fields, is_dataclass
from functools import lru_cache
from math import isfinite, isinf
from pathlib import PurePath
from types import UnionType
from typing import Any, Union, get_args, get_origin, get_type_hints

import numpy as np

from ..assets.overrides import JointOverride
from .alternatives import Alternative, Alternatives
from .dist import Choice, Dist, Fixed, Normal, PlanarPose, Uniform
from .native import NativeElement
from .spec import CameraSpec, ContactPairsSpec, DeformableMaterial, DeformableSpec, MeshBackdrop, ObjectSpec, RobotSpec, SceneSpec

_DISTS = {cls.__name__: cls for cls in (Fixed, Uniform, Normal, Choice, PlanarPose)}
_UNIONS = (Union, UnionType)
_MARKERS = ("_float", "_tuple", "_mapping")
_MAX_SCHEMA_LOOKUPS = 512


@lru_cache(maxsize=None)
def _hints(cls):
    from ..assets.asset import Asset
    from ..assets.ir import PBRMaterial
    from ..assets.overrides import AssetOverrides

    return get_type_hints(cls, localns={"Asset": Asset, "AssetOverrides": AssetOverrides, "PBRMaterial": PBRMaterial})


@lru_cache(maxsize=_MAX_SCHEMA_LOOKUPS)
def _alternatives(annotation):
    if get_origin(annotation) in _UNIONS:
        return {(get_origin(t) or t).__name__: t for t in get_args(annotation)
                if is_dataclass(get_origin(t) or t)}
    return {}

@lru_cache(maxsize=_MAX_SCHEMA_LOOKUPS)
def _container(annotation, origins):
    if get_origin(annotation) in origins:
        return annotation
    if get_origin(annotation) in _UNIONS:
        return next((t for t in get_args(annotation) if get_origin(t) in origins), Any)
    return Any


@lru_cache(maxsize=_MAX_SCHEMA_LOOKUPS)
def _record_hints(annotation, cls):
    # get_type_hints doesn't accept a subscripted alias and otherwise leaves T unbound.
    args = get_args(annotation)
    inner = args[0] if get_origin(annotation) is cls and cls in (Alternative, Alternatives) else Any
    hints = _hints(cls)
    if cls is Alternative:
        return {**hints, "value": inner}
    if cls is Alternatives:
        return {**hints, "options": tuple[Alternative[inner], ...]}
    return hints


def _dist_hints(cls, inner, hints):
    from .spec import Pose

    if cls is Fixed:
        return {**hints, "value": inner}
    if cls is Choice:
        return {**hints, "options": Sequence[inner]}
    if inner is Pose and cls in (Uniform, Normal):
        # Bounds/means may be authored as Pose objects or flat components.
        components = Union[Pose, Sequence[float], float]
        return {**hints, **{key: components for key in ("low", "high", "mean") if key in hints}}
    return hints


def encode(value, annotation=Any):
    from ..assets.asset import Asset

    return _encode(value, annotation, Asset)


def _encode(value, annotation, Asset):
    # Most IR leaves are plain scalars. Never run typing/dataclass inspection
    # or a recursive module import for these.
    cls = type(value)
    if cls in (str, bool, int) or value is None:
        return value
    if cls is float:
        if isfinite(value):
            return value
        if isinf(value):
            return {"_float": "inf" if value > 0 else "-inf"}

    if cls is tuple or cls is list:
        return _encode_sequence(value, annotation, Asset)

    if isinstance(value, NativeElement):
        if not value.recordable:
            raise TypeError(f"Native element {value.name!r} uses an in-process callback and is non-recordable")
        return {"name": value.name, "backend": value.backend, "kind": value.kind, "data": _encode(value.data, Any, Asset)}
    if isinstance(value, Asset):
        # A plain source map loses inline IR, overrides, and canonical/native
        # source identity. Explicit path/map literals still encode unchanged.
        return {"_type": "Asset", **value.to_dict()}
    if isinstance(value, Dist) and type(value) not in _DISTS.values():
        raise TypeError(f"Cannot serialize distribution {type(value).__name__}")
    if is_dataclass(value) and not isinstance(value, type):
        cls = type(value)
        hints = _record_hints(_alternatives(annotation).get(cls.__name__, annotation), cls)
        if isinstance(value, Dist):
            dist = _container(annotation, (Dist,))
            if get_args(dist):
                hints = _dist_hints(cls, get_args(dist)[0], hints)
        data = {f.name: _encode(getattr(value, f.name), hints[f.name], Asset) for f in fields(value)}
        if isinstance(value, JointOverride) and value.fixed is None:
            del data["fixed"]
        if isinstance(value, SceneSpec) and not value.stains:
            del data["stains"]
        if isinstance(value, SceneSpec) and value.contact_pairs is None:
            del data["contact_pairs"]
        if isinstance(value, ContactPairsSpec) and value.union_forces:
            del data["union_forces"]
        if isinstance(value, CameraSpec) and value.distortion.is_default:
            del data["distortion"]
        if isinstance(value, CameraSpec) and value.oversample == 1.:
            del data["oversample"]
        if isinstance(value, CameraSpec) and value.optics is None:
            del data["optics"]
        if isinstance(value, DeformableSpec):
            for key in ("visual_material", "uv_tile_m"):
                if data[key] is None:
                    del data[key]
            if tuple(value.uv_offset) == (0., 0.):
                del data["uv_offset"]
        if isinstance(value, DeformableMaterial) and value.contact_thickness is None:
            del data["contact_thickness"]
        if isinstance(value, MeshBackdrop):
            for key in ("semantic", "visual_layer"):
                if data[key] is None:
                    del data[key]
        if isinstance(value, ObjectSpec) and value.render_visibility == "normal":
            del data["render_visibility"]
        if isinstance(value, RobotSpec) and value.target_interpolation is None:
            del data["target_interpolation"]
        if isinstance(value, (RobotSpec, ObjectSpec)):
            for key in ('visual_quality', 'collision_quality', 'min_visual_quality', 'min_collision_quality'):
                if data[key] is None:
                    del data[key]
        if isinstance(value, Dist):
            data["_dist"] = cls.__name__
        elif len(_alternatives(annotation)) > 1 or (cls is Alternatives and get_origin(annotation) in _UNIONS):
            # In particular, geometry variants may have identical fields, and
            # a source may be either a tagged Alternatives or a plain mapping.
            data["_type"] = cls.__name__
        return data
    if isinstance(value, Mapping):
        if not all(isinstance(k, str) for k in value):
            raise TypeError("Scene document mapping keys must be strings")
        args = get_args(_container(annotation, (Mapping, dict)))
        data = {k: _encode(v, args[1] if args else Any, Asset) for k, v in value.items()}
        # Backend extras are arbitrary string-keyed mappings, including marker-like keys.
        return {"_mapping": data} if len(data) == 1 and any(key in data for key in _MARKERS) else data
    if isinstance(value, (np.ndarray, np.generic)):
        return _encode(value.tolist(), annotation, Asset)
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
        return _encode_sequence(value, annotation, Asset)
    raise TypeError(f"Not a JSON scene value: {value!r}")


@lru_cache(maxsize=_MAX_SCHEMA_LOOKUPS)
def _sequence_schema(annotation):
    seq = _container(annotation, (Sequence, tuple, list))
    return get_args(seq), get_origin(seq) is tuple


def _encode_sequence(value, annotation, Asset):
    args, typed_tuple = _sequence_schema(annotation)
    if typed_tuple and args and args[-1] is not Ellipsis:
        return [_encode(v, t, Asset) for v, t in zip(value, args, strict=True)]
    inner = args[0] if args else Any
    data = [_encode(v, inner, Asset) for v in value]
    # A tuple in a typed tuple field is inferred on decode; generic Sequence
    # and opaque fields (including backend dictionaries) require a marker.
    return {"_tuple": data} if not typed_tuple and isinstance(value, tuple) else data


def decode(value, annotation):
    # A JSON scalar matching its plain annotation cannot carry a codec tag
    # and needs no conversion. Leave unions and unusual typed values alone.
    if value is None or (type(value) is annotation and annotation in (str, int, bool, float)):
        return value
    origin, args = get_origin(annotation), get_args(annotation)
    if isinstance(value, Mapping):
        # AssetSource includes both a plain source mapping and a ranked value.
        # A reserved tag disambiguates them; do not infer by an 'options' key.
        if origin in _UNIONS and value.get("_type") == "Asset":
            from ..assets.asset import Asset

            if Asset in args:
                return Asset.from_dict({k: v for k, v in value.items() if k != "_type"})
        if origin in _UNIONS and (record := _alternatives(annotation).get(value.get("_type"))) is not None:
            return decode({k: v for k, v in value.items() if k != "_type"}, record)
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
        plain_mapping = _container(annotation, (Mapping, dict))
        if isinstance(value, Mapping) and "_type" not in value and "_geometry" not in value and plain_mapping is not Any:
            return decode(value, plain_mapping)
        if len(alternatives) > 1 and isinstance(value, Mapping):
            from .spec import Lighting

            # Accept untagged plain Lighting documents too.
            if "_type" not in value:
                if Lighting in alternatives.values():
                    return decode(value, Lighting)
                if "MaterialOverride" in alternatives and "options" not in value:
                    return decode(value, alternatives["MaterialOverride"])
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
                hints = _dist_hints(cls, inner, _hints(cls))
                return cls(**{k: decode(v, hints.get(k, Any)) for k, v in params.items()})
            return decode(value, inner)
        for t in args:
            if ((isinstance(value, Mapping) and (get_origin(t) in (Mapping, dict) or is_dataclass(t)))
                or (isinstance(value, list) and get_origin(t) in (Sequence, tuple, list))
                or (t is not Any and isinstance(t, type) and isinstance(value, t))):
                return decode(value, t)
        return decode(value, Any) if Any in args else value
    cls = origin or annotation
    if is_dataclass(cls) and isinstance(value, Mapping):
        annotations = _record_hints(annotation, cls)
        return cls(**{k: decode(v, annotations[k]) for k, v in value.items()})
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
