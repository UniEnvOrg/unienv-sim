"""Generated option schemas, cold resolution, and native build evidence."""
from __future__ import annotations

from collections.abc import Mapping
from functools import lru_cache
from importlib import metadata, resources
import json
import math
import warnings

from ..assets._source_selection import consumer_keys


@lru_cache(maxsize=None)
def read_schema(resource):
    package, filename = resource.split(":", 1)
    schema = json.loads(resources.files(package).joinpath(filename).read_text(encoding="utf-8"))
    if schema["schema_version"] != 1:
        raise ValueError(f"Unsupported native options schema: {resource}")
    return schema


def _where(name, section, field=None):
    return f"{name}: native option {section}" + (f".{field}" if field is not None else "")


def validate(value, rule, path):
    """Validate a JSON-like value and normalize named enumeration aliases."""
    if reason := rule.get("reserved") or rule.get("unsupported"):
        raise ValueError(f"{path}: {reason}")
    if value is None and rule.get("nullable"):
        return None
    if "anyOf" in rule:
        for item in rule["anyOf"]:
            try:
                return validate(value, item, path)
            except ValueError:
                pass
        raise ValueError(f"{path}: value {value!r} does not match any permitted type")
    kind = rule.get("type")
    if isinstance(value, str):
        aliases = rule.get("aliases", {})
        value = aliases.get(value.casefold(), value)
    if "enum" in rule:
        choices = rule["enum"]
        for item in choices:
            if type(value) is type(item) and value == item:
                break
            if isinstance(item, str) and isinstance(value, str) and item.casefold() == value.casefold():
                value = item
                break
        else:
            raise ValueError(f"{path}: expected one of {choices}, got {value!r}")
    valid = {"integer": lambda: type(value) is int,
             "number": lambda: type(value) in (int, float) and math.isfinite(value),
             "boolean": lambda: type(value) is bool, "string": lambda: isinstance(value, str),
             "array": lambda: isinstance(value, (list, tuple)),
             "object": lambda: isinstance(value, Mapping) and all(isinstance(key, str) for key in value),
             None: lambda: True}
    if not valid[kind]():
        raise ValueError(f"{path}: expected {kind}, got {value!r}")
    for key, op in (("minimum", lambda x: value >= x), ("maximum", lambda x: value <= x),
                    ("exclusiveMinimum", lambda x: value > x), ("exclusiveMaximum", lambda x: value < x)):
        if key in rule and not op(rule[key]):
            raise ValueError(f"{path}: {value!r} violates {key}={rule[key]}")
    if kind is None and isinstance(value, (float, int)) and type(value) is not bool and not math.isfinite(value):
        raise ValueError(f"{path}: expected a finite value")
    if kind == "array":
        low, high = rule.get("minItems", 0), rule.get("maxItems", math.inf)
        if not low <= len(value) <= high:
            raise ValueError(f"{path}: expected {low}–{high} items, got {len(value)}")
        value = [validate(v, rule.get("items", {}), f"{path}[{i}]") for i, v in enumerate(value)]
        if rule.get("uniqueItems") and len({json.dumps(v, sort_keys=True) for v in value}) != len(value):
            raise ValueError(f"{path}: repeated items are not allowed")
    elif kind == "object":
        value = {k: validate(v, rule.get("additionalProperties", {}), f"{path}.{k}") for k, v in value.items()}
    return value


def schema_fields(spec, role):
    if not spec.native_options_schema:
        return {}, {}
    schema = read_schema(spec.native_options_schema)
    return schema["versions"], schema.get(role, {})


def check_versions(spec):
    """Called in the simulator process, not against the remote client's wheels."""
    if not spec.native_options_schema:
        return
    schema = read_schema(spec.native_options_schema)
    mismatches = []
    for distro, expected in schema["versions"].items():
        try:
            actual = metadata.version(distro)
        except metadata.PackageNotFoundError:
            actual = "not installed"
        if actual != expected:
            mismatches.append(f"{distro}: schema {expected}, installed {actual}")
    if mismatches:
        warnings.warn(f"{spec.name}: native options schema version mismatch ({'; '.join(mismatches)}); "
                      "requested options will be rechecked against the loaded native objects", RuntimeWarning, stacklevel=2)


def validate_sections(role, sections):
    if not isinstance(sections, Mapping) or any(not isinstance(k, str) or not isinstance(v, Mapping) for k, v in sections.items()):
        raise ValueError(f"{role}.backends must map section names to option objects")


def resolve(spec, role, sections, *, variant=None, overrides=None, inactive_groups=()):
    """Resolve from least to most specific in groups; never omit a matched field silently."""
    validate_sections(role, sections)
    keys = consumer_keys(spec.name, role, spec.families, variant)
    _, groups = schema_fields(spec, role)
    result, origins, legacy, legacy_origins = {}, {}, {}, {}
    for name in reversed(keys):
        for group, value in sections.get(name, {}).items():
            if group in inactive_groups:
                if name == f"{spec.name}.{variant}":
                    raise ValueError(f"{name}: native option group {group!r} applies to a different renderer")
                continue
            # Preserve the pre-existing physics top-level adapter keys, but
            # only from the active backend (they are not family options).
            if role == "physics" and name in (spec.name, f"{spec.name}:physics") and group not in groups and not isinstance(value, Mapping):
                legacy[group] = value
                legacy_origins[group] = name
                continue
            if group not in groups:
                raise ValueError(f"{_where(spec.name, group)} from {name!r}: unknown or unsupported group")
            if not isinstance(value, Mapping):
                raise ValueError(f"{_where(spec.name, group)}: expected an object")
            for field, field_value in value.items():
                result.setdefault(group, {})[field] = field_value
                origins[group, field] = name
    # Legacy make_world(options=...) can also supply the native groups. They
    # have the highest precedence, per field, just like legacy scalar keys.
    for group, value in (overrides or {}).items():
        if group not in groups:
            legacy[group] = value
            legacy_origins.pop(group, None)
            continue
        if not isinstance(value, Mapping):
            raise ValueError(f"{_where(spec.name, group)}: expected an object")
        result.setdefault(group, {}).update(value)
        origins.update({(group, field): "make_world(options)" for field in value})
    for group, values in result.items():
        fields = groups[group]
        for field, value in values.items():
            path = _where(spec.name, group, field)
            if field not in fields:
                raise ValueError(f"{path} from {origins[group, field]!r}: unknown or unsupported field")
            values[field] = validate(value, fields[field], path)
    if role == "physics" and spec.native_options_schema:
        adapter = read_schema(spec.native_options_schema).get("physics_adapter_keys", ())
        if unknown := legacy.keys() - set(adapter):
            raise ValueError(f"{spec.name}: unknown top-level physics options {sorted(unknown)}")
    effective_sections = {name for name in origins.values()}
    effective_sections.update(legacy_origins.values())
    dispositions = {name: ("applied" if name in effective_sections else "not applied") for name in sections}
    return result, legacy, dispositions


def json_value(value):
    """Native arrays, options and enums serialized as regular wire data."""
    from enum import Enum

    if isinstance(value, Enum):
        return json_value(value.value)
    if isinstance(value, Mapping):
        return {str(k): json_value(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [json_value(v) for v in value]
    if isinstance(value, float) and not math.isfinite(value):
        return str(value)
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if hasattr(type(value), "tolist"):
        return json_value(value.tolist())
    return str(value)


def render_groups(spec, sections, variants):
    """Resolve the engine's groups plus shared render settings per variant."""
    available = set(spec.render.capabilities.renderers)
    result, dispositions = {}, {}
    for variant in sorted(variants):
        result[variant], _, dispositions[variant] = resolve(
            spec, "render", sections, variant=variant, inactive_groups=available - {variant})
    return result, dispositions


def publish(obj, role, groups):
    if not hasattr(obj, "_native_effective"):
        obj._native_effective = {}
    obj._native_effective[role] = json_value(groups)


def set_native(target, values, path, *, convert=None):
    """Recheck against the runtime object (including after a schema-version mismatch)."""
    for key, value in values.items():
        if not hasattr(target, key):
            raise ValueError(f"{path}.{key}: missing at build in the installed simulator")
        try:
            setattr(target, key, convert(key, value) if convert else value)
        except (AttributeError, ValueError, TypeError, OverflowError, RuntimeError) as exc:
            raise ValueError(f"{path}.{key}: installed simulator rejected {value!r}: {exc}") from exc


def build_evidence(world):
    cached = {}

    def effective(obj):
        if id(obj) not in cached:
            reader = getattr(obj, "_remote_native_options", None)
            cached[id(obj)] = reader() if reader else getattr(obj, "_native_effective", {})
        return cached[id(obj)]

    rendered = {f"{backend}.{variant}": {"sections": sections, "effective":
                effective(world.render_pipeline._renderer_for((backend, variant))).get("render", {}).get(variant, {})}
                for (backend, variant), sections in getattr(world, "_render_option_sections", {}).items()}
    applied = {key for row in rendered.values() for key, status in row["sections"].items() if status == "applied"}
    return {"physics": {"backend": world.backend_name,
                        "sections": getattr(world, "_physics_option_sections", {}),
                        "effective": effective(world).get("physics", {})},
            "render": {"variants": rendered, "sections": {key: "applied" if key in applied else "not applied"
                                                            for key in world.scene.render.backends}}}
