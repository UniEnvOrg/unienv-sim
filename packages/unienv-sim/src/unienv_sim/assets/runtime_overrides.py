"""Vocabulary, validation and target resolution for sampled asset overrides."""

from dataclasses import dataclass, fields, is_dataclass
from enum import Enum
from typing import Mapping

from ..scene.dist import Dist
from .ir import JointLimits
from .overrides import (ActuatorOverride, AssetOverrides, GeomOverride, JointOverride, LinkOverride,
                        MaterialOverride, _geom_patterns, _patterns)

_SECTIONS = {"links": ("link", LinkOverride), "geoms": ("geom", GeomOverride),
             "joints": ("joint", JointOverride), "actuators": ("actuator", ActuatorOverride)}
_NESTED = {"material": MaterialOverride, "limits": JointLimits}


def _paths():
    for _, (prefix, cls) in _SECTIONS.items():
        for field in fields(cls):
            path = f"{prefix}.{field.name}"
            yield path
            if field.name in _NESTED:
                yield from (f"{path}.{sub.name}" for sub in fields(_NESTED[field.name]))
    yield from (f"asset.{field.name}" for field in fields(AssetOverrides) if field.name not in _SECTIONS)


class _Path(str, Enum):
    def __str__(self):
        return self.value


#: Named constants such as ``OverridePath.LINK_MASS``; values are the public strings.
OverridePath = _Path("OverridePath", {path.replace(".", "_").upper(): path for path in _paths()})
OVERRIDE_PATHS = frozenset(path.value for path in OverridePath)


def _draws(value, prefix):
    if isinstance(value, Dist):
        yield prefix
    elif is_dataclass(value):
        for field in fields(value):
            yield from _draws(getattr(value, field.name), f"{prefix}.{field.name}")
    elif isinstance(value, (tuple, list, Mapping)):
        for child in value.values() if isinstance(value, Mapping) else value:
            yield from _draws(child, prefix)


def validate_distributions(overrides, entity, backend, supported):
    """Fail before releasing the scene to an adapter that cannot honor its draws."""
    paths = set()
    for field in fields(overrides):
        value = getattr(overrides, field.name)
        if field.name in (*_SECTIONS, "collision_geoms"):
            scope, _ = _SECTIONS["geoms" if field.name == "collision_geoms" else field.name]
            for rule in value.values():
                paths.update(_draws(rule, scope))
        else:
            paths.update(_draws(value, f"asset.{field.name}"))
    for path in sorted(paths - supported):
        raise ValueError(f"Backend {backend!r}: per-environment override {path!r} on {entity!r} is unsupported")


@dataclass(frozen=True)
class OverrideBinding:
    scope: str
    target: str
    field: str
    source: tuple[str, str, str]  # authored section, selector, field
    scale_inertia: bool = True

    def value(self, draws):
        section, selector, field = self.source
        return draws[section][selector][field]


def bind_overrides(ir, overrides, entity):
    """Resolve regex precedence once, including static rules shadowing sampled ones."""
    targets = {"links": [link.name for link in ir.links], "joints": [joint.name for joint in ir.movable_joints],
               "actuators": list(dict.fromkeys(a.joint for a in ir.actuators)),
               "geoms": [f"{link.name}/{geom.name}" for link in ir.links for geom in link.collisions]}
    sources = {}
    for section in _SECTIONS:
        rules = getattr(overrides, section)
        if section != "geoms" and not any(any(isinstance(getattr(rule, f.name), Dist) for f in fields(rule))
                                          for rule in rules.values()):
            sources[section] = {}
            continue
        # Static geom rules can still shadow sampled link contact fields.
        # Match using the same fullmatch and priority rules as static asset processing.
        if section == "geoms":
            _, matches = _geom_patterns(overrides, targets[section], targets[section], lambda *_: None)
            entries = [(section, key, rule) for key, rule in rules.items()]
            entries += [("collision_geoms", key, rule) for key, rule in overrides.collision_geoms.items()]
        else:
            entries = [(section, key, rule) for key, rule in rules.items()]
            matches = _patterns({key: (key, section, rule) for key, rule in rules.items()}, targets[section],
                                section, lambda *args: None)
        hits = {(kind, selector) for items in matches.values() for selector, kind, _ in items}
        for kind, selector, rule in entries:
            if (kind, selector) not in hits and any(isinstance(getattr(rule, f.name), Dist) for f in fields(rule)):
                raise ValueError(f"Sampled override {kind}[{selector!r}] on {entity!r} has no applicable target")
        by_target = sources[section] = {}
        for target, items in matches.items():
            winner = by_target[target] = {}
            for selector, kind, rule in items:
                for field in fields(rule):
                    if (value := getattr(rule, field.name)) is not None:
                        winner[field.name] = (value, (kind, selector, field.name))
    bindings = []
    for section, (scope, _) in _SECTIONS.items():
        for target in targets[section]:
            winner = sources[section].get(target, {})
            if section == "geoms":
                link = target.rsplit("/", 1)[0]
                winner = {**{k: v for k, v in sources["links"].get(link, {}).items()
                             if k in {"friction", "restitution"}}, **winner}
            for field, (value, source) in winner.items():
                if not isinstance(value, Dist) or (section == "links" and field in {"friction", "restitution"}):
                    continue
                if section == "actuators" and any(a.joint == target and a.kind == "pid" for a in ir.actuators):
                    raise ValueError(f"PID actuator runtime overrides are not represented: {target}")
                if section == "actuators" and field in {"kp", "kd"} and any(
                    a.joint == target and a.kind == "effort" for a in ir.actuators
                ):
                    raise ValueError(f"Sampled actuator.{field} on {entity!r}/{target} needs a servo, not a direct motor")
                bindings.append(OverrideBinding(scope, target, field, source, "inertia" not in winner))
    for link, values in sources["links"].items():
        if any(isinstance(values.get(k, (None,))[0], Dist) for k in ("friction", "restitution")) and not any(
            g.startswith(link + "/") for g in targets["geoms"]
        ):
            raise ValueError(f"Sampled link contact override on {entity!r}/{link} requires collision geometry")
    return tuple(bindings)


def checked_draw(binding, value, entity):
    """Validate portable numeric draws before native writes (values are packed)."""
    import numpy as np

    value = np.asarray(value, dtype=float)
    field = binding.field
    width = {"com": 3, "inertia": 6, "ctrl_range": 2}.get(field)
    ok = value.ndim == 1 if width is None else value.ndim == 2 and value.shape[1] == width
    if ok:
        ok = np.isfinite(value).all()
    if ok and field == "mass":
        ok = (value > 0).all()
    if ok and field in {"friction", "restitution", "damping", "armature", "kp", "kd", "effort_limit", "velocity_limit"}:
        ok = (value >= 0).all()
    if ok and field == "restitution":
        ok = (value < 1).all()
    if ok and field == "ctrl_range":
        ok = (value[:, 0] <= value[:, 1]).all()
    if ok and field == "inertia":
        moments = np.linalg.eigvalsh(inertia_tensor(value))
        ok = (moments[:, 0] > 0).all() and (moments[:, 2] <= moments[:, :2].sum(axis=1) + 1e-12).all()
    if not ok:
        raise ValueError(f"Invalid sampled {binding.scope}.{field} on {entity!r}/{binding.target}")
    return value


def inertia_tensor(values):
    """Build symmetric tensors from IR's six-component convention."""
    import numpy as np

    xx, yy, zz, xy, xz, yz = values.T
    return np.stack((xx, xy, xz, xy, yy, yz, xz, yz, zz), axis=-1).reshape(-1, 3, 3)
