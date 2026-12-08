"""Freeze-time policy for runtime field writes (never invoked by step or reset)."""
from functools import partial
from warnings import warn

from ..errors import unsupported
from ..scene.dist import Dist, Fixed
from ..state.layout import slot_asset_key
from .build_report import WORLD_RULES


class RuntimeWriteWarning(UserWarning):
    """An authored reset distribution activates a non-native write path."""


def object_specs(scene):
    yield from ((obj.name, obj) for obj in scene.objects)
    yield from ((slot_asset_key(slot.name, obj.name), obj) for slot in scene.slots for obj in slot.choices)


def scale_refusal(backend, key):
    return unsupported(WORLD_RULES, "world.runtime_write.structural", f"entity/{key}/scale",
                       f"{backend}: ObjectSpec.scale on {key!r} is structural; per-environment distributions "
                       "are unsupported. Use a fixed scale per full build, or pre-scaled slot choices. "
                       "See the backend’s Sharp bits.", subject=key, consumer=f"{backend}:physics", role="physics")


def check_physics_writes(scene, backend, bindings, options, slot_modes):
    family = {"mujoco", "mjwarp", "mjx"}
    if backend in family | {"genesis"}:
        _body_properties_option(backend, options)
    reset_entities = {key for key, obj in object_specs(scene) if obj.resample_on == "reset"}
    reset_entities.update(robot.name for robot in scene.robots if robot.resample_on == "reset")
    # One build warning covers every expensive reset field on this physics route.
    fields = set()
    for key, obj in object_specs(scene):
        if key not in reset_entities:
            continue
        if backend in family and isinstance(obj.mass, Dist) and not isinstance(obj.mass, Fixed):
            fields.add(f"{key}.mass")
        props = {"isaaclab-newton": ("restitution",), "ovphysx": ("friction", "restitution")}.get(backend, ())
        fields.update(f"{key}.{p}" for p in props if isinstance(getattr(obj, p), Dist)
                      and not isinstance(getattr(obj, p), Fixed))
    if backend in family:
        fields.update(f"{key}.{b.scope}.{b.target}.{b.field}" for key in reset_entities for b in bindings.get(key, ())
                      if b.scope == "link" or (b.scope, b.field) == ("joint", "armature"))
    notes = []
    if fields:
        cause = {"mujoco": "calls mj_setConst on the selected native models (about 0.94 ms for a changing one-link mass setter at N=1024)",
                 "mjwarp": "runs batched set_const (about 3.2 ms for a one-link mass setter at N=1024)",
                 "mjx": ("runs host mj_setConst via a JAX callback (~715 ms for a one-link mass setter at N=1024)"
                         if options.get("impl", "jax") == "warp" else
                         "recomputes batched inverse weights (~2.2 ms for a one-link mass setter at N=1024)"),
                 "isaaclab-newton": "updates solref and notifies the solver (~0.93 ms for one body at N=1024)",
                 "ovphysx": "round-trips the CPU-only material buffers (~2.1 ms for one body at N=1024)"}[backend]
        notes.append(f"Reset resampling of {', '.join(sorted(fields))} {cause}. "
                     'Use resample_on="build" to avoid these writes on reset.')
    if backend == "mujoco":
        parks = [slot.name for slot in scene.slots if slot_modes[slot.name] == "park" and slot.resample_on == "reset"]
        if parks:
            notes.append(f"Reset resampling of park slots {', '.join(parks)} switches prebuilt bodies and rebuilds "
                         "CPU batch contact signatures (about 125 ms with two choices at N=1024).")
    if notes:
        warn(f"{backend}: {' '.join(notes)} See the backend’s Sharp bits.", RuntimeWriteWarning, stacklevel=3)


def _body_properties_option(backend, options):
    value = options.get("runtime_body_properties", False)
    if type(value) is not bool:
        raise ValueError(f"{backend}: runtime_body_properties must be a bool")
    return value


def runtime_body_properties_option(world):
    return _body_properties_option(world.backend_name, world.options)


def require_body_property_layout(backend, entity, field):
    raise unsupported(WORLD_RULES, "world.runtime_write.layout", f"entity/{entity}/{field}",
                      f"{backend}: writing BodyProperties.{field} on {entity!r} requires build option "
                      "runtime_body_properties=True. Authored values do not enable ad hoc setters. "
                      "See the backend’s Sharp bits.", subject=entity, consumer=f"{backend}:physics", role="physics")


def bind_property_writers(world, write, *, cheap=(), paid=()):
    """Select actual setter/refusal callables once for this build, not from native storage."""
    enabled = runtime_body_properties_option(world)

    def refuse(prop, entity, *_args, **_kwargs):
        require_body_property_layout(world.backend_name, entity, prop)

    return {prop: partial(write if prop in cheap or enabled else refuse, prop) for prop in (*cheap, *paid)}


def body_property_writer(world, field):
    try:
        return world._property_writers[field]
    except KeyError as exc:
        raise ValueError(f"{world.backend_name}: unknown BodyProperties property {field!r}") from exc


def dynamic_body_properties(scene):
    """Only distributions that can differ per row need authored batch storage."""
    return frozenset((key, field) for key, obj in object_specs(scene)
                     for field in ("mass", "friction", "restitution")
                     if isinstance(getattr(obj, field), Dist) and not isinstance(getattr(obj, field), Fixed))


def batched_body_properties(scene, world):
    if runtime_body_properties_option(world):
        return {"mass", "friction", "restitution"}
    return {field for _, field in dynamic_body_properties(scene)}
