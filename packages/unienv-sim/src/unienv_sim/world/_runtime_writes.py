"""Freeze-time policy for runtime field writes (never invoked by step or reset)."""
from warnings import warn

from ..errors import unsupported
from ..scene.dist import Dist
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


def check_physics_writes(scene, backend, bindings):
    fields = []
    family = {"mujoco", "mjwarp", "mjx"}
    for key, obj in object_specs(scene):
        if obj.resample_on != "reset":
            continue
        if backend in family and isinstance(obj.mass, Dist):
            fields.append(f"{key}.mass")
        if backend in {"isaaclab-newton", "ovphysx"}:
            fields.extend(f"{key}.{field}" for field in (("restitution",) if backend == "isaaclab-newton"
                          else ("friction", "restitution")) if isinstance(getattr(obj, field), Dist))
    if backend in family:
        reset_entities = {key for key, obj in object_specs(scene) if obj.resample_on == "reset"}
        reset_entities.update(robot.name for robot in scene.robots if robot.resample_on == "reset")
        fields.extend(f"{key}.{b.scope}.{b.target}.{b.field}" for key in reset_entities for b in bindings.get(key, ())
                      if b.scope == "link" or (b.scope, b.field) == ("joint", "armature"))
    if fields:
        cause = {"mujoco": "refreshes native model constants with mj_setConst",
                 "mjwarp": "refreshes constants for the batched model with set_const",
                 "mjx": "recomputes batched inverse weights (Warp uses a host mj_setConst callback)",
                 "isaaclab-newton": "updates MJWarp solref and notifies the solver of changed shape properties",
                 "ovphysx": "round-trips native material buffers through CPU memory"}[backend]
        warn(f"{backend}: reset resampling of {', '.join(sorted(fields))} {cause}. "
             'Use resample_on="build" to avoid this cost on reset; see the backend’s Sharp bits.',
             RuntimeWriteWarning, stacklevel=3)


def runtime_body_properties_option(world):
    value = world.options.get("runtime_body_properties", False)
    if type(value) is not bool:
        raise ValueError(f"{world.backend_name}: runtime_body_properties must be a bool")
    return value


def require_body_property_layout(backend, entity, field):
    raise unsupported(WORLD_RULES, "world.runtime_write.layout", f"entity/{entity}/{field}",
                      f"{backend}: writing BodyProperties.{field} on {entity!r} needs native batch storage; "
                      "declare the property in the scene or build with options={'runtime_body_properties': True}. "
                      "See the backend’s Sharp bits.", subject=entity, consumer=f"{backend}:physics", role="physics")


def authored_body_properties(scene, world):
    """Object shorthands are row-packed even when their authored value is fixed."""
    if runtime_body_properties_option(world):
        return {"mass", "friction", "restitution"}
    return {field for _, obj in object_specs(scene) for field in ("mass", "friction", "restitution")
            if getattr(obj, field) is not None}
