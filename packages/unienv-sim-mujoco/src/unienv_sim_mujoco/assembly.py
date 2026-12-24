"""MuJoCo-family native scene and asset assembly.

The native entity/address map lives alongside this in ``model.py``.  Keep the
CPU stepping, collision masking and GPU render paths out of scene assembly.
"""

from collections.abc import Iterator, Mapping
from dataclasses import dataclass

from unienv_sim.assets.scaling import scale_ir
from unienv_sim.scene.sample import SceneSample
from unienv_sim.state.kinematics import compose_pose
from unienv_sim.state.layout import slot_asset_key, slot_entity, split_asset_key
from unienv_sim.world.segmentation import BACKDROP

from .model import Part, _materialize_mesh_fits, attach_physics, native_spec
from .scaling import sampled_scale, scale_spec, validate_scene_scales


@dataclass
class Visual:
    part: object
    prefix: str
    root_name: str
    wrapper_name: str
    # (geom ids, canonical body ids), bound after compile
    ids: tuple = ()
    body_map: dict = None
    generated_geom_names: bool = False

    def body_name(self, link: str) -> str:
        source = self.body_map.get(link, link)
        return self.prefix + (self.wrapper_name if source == self.root_name else source)


def attach_visual(parent, path, part, handle, *, pose=None):
    spec = native_spec(path)
    if spec.flexes or spec.skins:
        raise ValueError(f"mujoco.gl: flex/skin visuals are unsupported for {part.key!r}")
    _materialize_mesh_fits(spec, parent)
    prefix = part.prefix + "vis:"
    for attr in ("keys", "sensors", "actuators", "equalities", "tendons", "excludes", "pairs", "joints", "cameras", "lights", "sites"):
        for element in list(getattr(spec, attr)):
            spec.delete(element)
    for body in spec.bodies:
        body.mocap = False
    for geom in spec.geoms:
        geom.contype = geom.conaffinity = 0
    scale_spec(spec, part.scale, part.key)
    placement = {} if pose is None else {"pos": pose.position, "quat": pose.quat}
    wrapper_name = "root"
    while spec.body(wrapper_name) is not None and wrapper_name != spec.worldbody.name:
        wrapper_name += ":"
    wrapper = parent.worldbody.add_body(name=prefix + wrapper_name, **placement)
    parent.attach(spec, prefix=prefix, frame=wrapper.add_frame())
    body_map = {canonical: source for source, canonical in handle.body_map.items()
                if spec.body(source) is not None and spec.body(canonical) is None}
    return Visual(part, prefix, spec.worldbody.name, wrapper_name, body_map=body_map,
                  generated_geom_names=path != handle.source_path)


def attach_entities(spec, scene, sample, physics_assets, visual_assets, roles, *,
                    render_only, split_slots, slot_modes, backend, backdrop_geometry=None, part_factory=Part, record_option=lambda entity, item: None):
    """Compose role-specific assets, leaving MjSpec editable through stage 2."""
    validate_scene_scales(scene, backend)
    parts, ordinary, slots, split_owner, visuals = {}, {}, {}, {}, []

    def add(key, entity, fixed, values, pose, slot="", choice=0, present=True, *, disable_gravity=False):
        prefix = f"__entity{len(parts)}:"
        handle = physics_assets[key]
        scale = sampled_scale(key, values, backend)
        # Keep the scene wrapper outside the authored link-name namespace.
        wrapper = prefix + "root"
        names = {link.name for link in handle.ir.links} | set(handle.body_map)
        while wrapper.removeprefix(prefix) in names:
            wrapper += ":"
        part = part_factory(key, entity, scale_ir(handle.ir, scale, preserve_density=True), prefix, wrapper, slot, choice, fixed,
                    present=present, scale=scale)
        parts[key] = part
        if not present:
            return part
        if not render_only:
            composition = handle.composition
            path = None if composition is not None and composition.realization == "verbatim" else handle.file("mjcf")
            attach_physics(spec, path, part, pose, handle, backend=backend, disable_gravity=disable_gravity,
                           record_option=lambda item: record_option(key, item))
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
            values["base_pose" if "base_pose" in values else "pose"][0], disable_gravity=entity.disable_gravity)
    for slot in scene.slots:
        if backend != "mjwarp" and not render_only and slot_modes[slot.name] == "native":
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
                present=render_only or slot_modes.get(slot.name) != "reload" or i == values["choice"][0],
                disable_gravity=obj.disable_gravity))
    backdrop = None
    if "render" in roles and BACKDROP in visual_assets:
        handle = visual_assets[BACKDROP]
        # Materialize the render target first so link/geom naming is from the
        # chosen source. It is not a Part owned by the physics world.
        path = handle.file("mjcf")
        part = Part(BACKDROP, BACKDROP, handle.ir, "__backdrop:", "", fixed=True)
        backdrop = attach_visual(spec, path, part, handle, pose=backdrop_geometry["mesh_pose"])
    return parts, ordinary, slots, split_owner, visuals, backdrop


def _sampled_parts(world, sample, *, part_order: bool, sampled_choices_only: bool) -> Iterator[tuple[Part, Mapping]]:
    if part_order:
        for key, part in world._parts.items():
            values = (sample.values.get(part.slot, {}).get("choices", {}).get(split_asset_key(key)[1], {})
                      if part.slot else sample.values.get(key, {}))
            yield part, values
        return
    for name, values in sample.values.items():
        if name in world._ordinary:
            yield world._ordinary[name], values
        elif name in world._slots:
            choices = values.get("choices", {})
            if sampled_choices_only:
                for choice, fields in choices.items():
                    yield world._parts[slot_asset_key(name, choice)], fields
            else:
                for part in world._slots[name]:
                    yield part, choices.get(split_asset_key(part.key)[1], {})


def iter_sampled_properties(world, sample: SceneSample, *, part_order: bool = False,
                            sampled_choices_only: bool = False, fields=None, fixed=False) -> Iterator[tuple[Part, str, object]]:
    """Yield active property writes in the adapter's established sample order."""
    for part, values in _sampled_parts(world, sample, part_order=part_order, sampled_choices_only=sampled_choices_only):
        if part.present:
            for prop in ("mass", "friction", "restitution"):
                if fields is not None and (((part.key, prop) in fields) == fixed):
                    continue
                if prop in values and values[prop][0] is not None:
                    yield part, prop, values[prop]
