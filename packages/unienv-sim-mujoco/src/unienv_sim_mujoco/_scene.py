"""Shared scene composition for MuJoCo-family plugins, without renderer setup.

The native entity/address map lives alongside this in ``model.py``.  Keep the
CPU stepping, collision masking and GPU render paths out of scene assembly.
"""

from dataclasses import dataclass

from unienv_sim.assets._scale import scale_ir
from unienv_sim.state.kinematics import compose_pose
from unienv_sim.state.layout import slot_asset_key, slot_entity

from ._scale import sampled_scale, scale_spec, validate_scene_scales
from .model import Part, attach_physics, native_spec


@dataclass
class Visual:
    part: object
    prefix: str
    root_name: str
    # (geom ids, canonical body ids), bound after compile
    ids: tuple = ()
    body_map: dict = None
    generated_geom_names: bool = False


def attach_visual(parent, path, part, handle):
    spec = native_spec(path)
    if spec.flexes or spec.skins:
        raise ValueError(f"mujoco.gl: flex/skin visuals are unsupported for {part.key!r}")
    prefix = part.prefix + "vis:"
    for attr in ("keys", "sensors", "actuators", "equalities", "tendons", "excludes", "pairs", "joints", "cameras", "lights", "sites"):
        for element in list(getattr(spec, attr)):
            spec.delete(element)
    for body in spec.bodies:
        body.mocap = False
    for geom in spec.geoms:
        geom.contype = geom.conaffinity = 0
    scale_spec(spec, part.scale, part.key)
    wrapper = parent.worldbody.add_body(name=prefix + "root")
    parent.attach(spec, prefix=prefix, frame=wrapper.add_frame())
    body_map = {canonical: source for source, canonical in handle.body_map.items()
                if spec.body(source) is not None and spec.body(canonical) is None}
    return Visual(part, prefix, spec.worldbody.name, body_map=body_map,
                  generated_geom_names=path != handle.source_path)


def attach_entities(spec, scene, sample, physics_assets, visual_assets, roles, *,
                    render_only, split_slots, slot_modes, backend):
    """Compose role-specific assets, leaving MjSpec editable through stage 2."""
    validate_scene_scales(scene, backend)
    parts, ordinary, slots, split_owner, visuals = {}, {}, {}, {}, []

    def add(key, entity, fixed, values, pose, slot="", choice=0, present=True):
        prefix = f"__entity{len(parts)}:"
        handle = physics_assets[key]
        scale = sampled_scale(key, values, backend)
        part = Part(key, entity, scale_ir(handle.ir, scale, preserve_density=True), prefix, prefix + "root", slot, choice, fixed,
                    present=present, scale=scale)
        parts[key] = part
        if not present:
            return part
        if not render_only:
            path = handle.file("mjcf")
            attach_physics(spec, path, part, pose, handle)
        if "render" in roles:
            visual = visual_assets[key].file("mjcf")
            if render_only or visual != path:
                visuals.append(attach_visual(spec, visual, part, visual_assets[key]))
                part.has_separate_visuals = True
        return part

    for entity in (*scene.robots, *scene.objects):
        values = sample.values[entity.name]
        ordinary[entity.name] = add(entity.name, entity.name,
            entity.fixed_base if hasattr(entity, "fixed_base") else entity.fixed, values,
            values["base_pose" if "base_pose" in values else "pose"][0])
    for slot in scene.slots:
        if not render_only and slot_modes[slot.name] == "native":
            raise ValueError(f"mujoco: native slots are unsupported ({slot.name!r})")
        slots[slot.name] = []
        values = sample.values[slot.name]
        for i, obj in enumerate(slot.choices):
            entity = slot_entity(slot.name, obj.name) if slot.name in split_slots else slot.name
            if entity != slot.name:
                split_owner[entity] = slot.name, i
            local = values["choices"][obj.name]
            slots[slot.name].append(add(slot_asset_key(slot.name, obj.name), entity, obj.fixed,
                local, compose_pose(values["pose"][0], local["pose"][0]), slot.name, i,
                present=render_only or slot_modes.get(slot.name) != "reload" or i == values["choice"][0]))
    return parts, ordinary, slots, split_owner, visuals
