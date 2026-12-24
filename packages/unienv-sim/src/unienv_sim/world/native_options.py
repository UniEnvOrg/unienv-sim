"""Generated option schemas, cold resolution, and native build evidence."""
from __future__ import annotations

import json
import math
import warnings
from collections.abc import Mapping
from functools import lru_cache
from importlib import metadata, resources

from ..assets.source_selection import consumer_keys
from ..plugins._metadata import installed_version
from ..plugins.upstream import satisfies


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
        if all("enum" in branch for branch in rule["anyOf"]):
            choices = [choice for branch in rule["anyOf"] for choice in branch["enum"]]
            raise ValueError(f"{path}: expected one of {choices}, got {value!r}")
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
        properties = rule.get("properties")
        if properties is not None and (unknown := value.keys() - properties.keys()):
            raise ValueError(f"{path}: unknown or unsupported fields {sorted(unknown)}")
        value = {k: validate(v, properties[k] if properties is not None else rule.get("additionalProperties", {}),
                             f"{path}.{k}") for k, v in value.items()}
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
        actual = installed_version(distro, source=metadata.version) or "not installed"
        if not satisfies(actual, expected):
            mismatches.append(f"{distro}: schema {expected}, installed {actual}")
    if mismatches:
        warnings.warn(f"{spec.name}: native options schema version mismatch ({'; '.join(mismatches)}); "
                      "requested options will be rechecked against the loaded native objects", RuntimeWarning, stacklevel=2)


def validate_sections(role, sections):
    if not isinstance(sections, Mapping) or any(not isinstance(k, str) or not isinstance(v, Mapping) for k, v in sections.items()):
        raise ValueError(f"{role}.backends must map section names to option objects")


def resolve(spec, role, sections, *, variant=None, overrides=None, inactive_groups=(), check_requirements=True):
    """Resolve from least to most specific in groups; never omit a matched field silently."""
    validate_sections(role, sections)
    keys = consumer_keys(spec.name, role, spec.families, variant)
    _, groups = schema_fields(spec, role)
    result, origins = {}, {}
    adapter_keys = (read_schema(spec.native_options_schema).get("physics_adapter_keys", ())
                    if role == "physics" and spec.native_options_schema else None)

    def merge(name, group, value):
        if not isinstance(value, Mapping):
            raise ValueError(f"{_where(spec.name, group)}: expected an object")
        result.setdefault(group, {}).update(value)
        origins.update({(group, field): name for field in value})

    for name in reversed(keys):
        for group, value in sections.get(name, {}).items():
            if group in inactive_groups:
                if name == f"{spec.name}.{variant}":
                    raise ValueError(f"{name}: native option group {group!r} applies to a different renderer")
                continue
            if group == "adapter" and role == "physics" and name in (spec.name, f"{spec.name}:physics"):
                merge(name, group, value)
            elif group in groups:
                merge(name, group, value)
            else:
                raise ValueError(f"{_where(spec.name, group)} from {name!r}: unknown or unsupported group")
    for group, value in (overrides or {}).items():
        merge("make_world(options)", group, value)
    for group, values in result.items():
        if group == "adapter" and role == "physics":
            if adapter_keys is not None and (unknown := values.keys() - set(adapter_keys)):
                raise ValueError(f"{spec.name}: unknown adapter options {sorted(unknown)}")
            continue
        fields = groups[group]
        for field, value in values.items():
            path = _where(spec.name, group, field)
            if field not in fields:
                raise ValueError(f"{path} from {origins[group, field]!r}: unknown or unsupported field")
            rule = fields[field]
            if check_requirements:
                for distro, requirement in rule.get("requires", {}).items():
                    actual = installed_version(distro, source=metadata.version)
                    if actual is None or not satisfies(actual, requirement):
                        raise ValueError(f"{path}: requires {distro}{requirement}, installed {actual or 'none'}")
            values[field] = validate(value, rule, path)
    effective_sections = set(origins.values())
    return result, {name: ("applied" if name in effective_sections else "not applied") for name in sections}


def physics_options(spec, sections, options, *, check_requirements=True):
    """Normalize the constructor shorthand to the same groups as authored physics options."""
    _, groups = schema_fields(spec, "physics")
    overrides = {key: value for key, value in options.items() if key in groups}
    adapter = {key: value for key, value in options.items() if key not in groups and key != "adapter"}
    explicit_adapter = options.get("adapter", {})
    if not isinstance(explicit_adapter, Mapping):
        raise ValueError(f"{_where(spec.name, 'adapter')}: expected an object")
    if adapter or explicit_adapter:
        overrides["adapter"] = {**adapter, **explicit_adapter}
    resolved, dispositions = resolve(spec, "physics", sections, overrides=overrides,
                                     check_requirements=check_requirements)
    # Backend constructors consume their own adapter keys plus native groups.
    adapter = resolved.pop("adapter", {})
    return {**adapter, **resolved}, overrides, dispositions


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


def render_groups(spec, sections, variants, *, check_requirements=True):
    """Resolve the engine's groups plus shared render settings per variant."""
    available = set(spec.render.capabilities.renderers)
    result, dispositions = {}, {}
    for variant in sorted(variants):
        result[variant], dispositions[variant] = resolve(
            spec, "render", sections, variant=variant, inactive_groups=available - {variant},
            check_requirements=check_requirements)
    return result, dispositions


def publish(obj, role, groups):
    if not hasattr(obj, "_native_effective"):
        obj._native_effective = {}
    obj._native_effective[role] = json_value(groups)


def effective_native_options(obj):
    """Return the option values published by this local or hosted adapter."""
    reader = getattr(obj, "read_native_options", None)
    return reader() if reader is not None else getattr(obj, "_native_effective", {})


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
            cached[id(obj)] = effective_native_options(obj)
        return cached[id(obj)]

    rendered = {f"{backend}.{variant}": {"sections": sections, "effective":
                effective(world.render_pipeline.renderer_for_route((backend, variant))).get("render", {}).get(variant, {})}
                for (backend, variant), sections in world.physics_plan.render_sections.items()}
    applied = {key for row in rendered.values() for key, status in row["sections"].items() if status == "applied"}
    return {"physics": {"backend": world.backend_name,
                        "sections": world.physics_plan.physics_sections,
                        "effective": effective(world).get("physics", {})},
            "render": {"variants": rendered, "sections": {key: "applied" if key in applied else "not applied"
                                                            for key in world.scene.render.backends}}}
