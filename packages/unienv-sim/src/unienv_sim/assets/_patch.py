"""Private build-time override stand-in; prefer overrides.apply_overrides when implemented."""
from __future__ import annotations

from dataclasses import fields, replace
import re

from ..scene.dist import Dist
from ._resources import bind, replace_ir
from .convert import Diagnostic
from .ir import Actuator, CollisionFilter, PBRMaterial
from .overrides import AssetOverrides, apply_overrides


def merge_filter(base, patch):
    if patch is None:
        return base
    groups = dict(base.groups)
    for key, members in patch.groups.items():
        groups[key] = tuple(dict.fromkeys((*groups.get(key, ()), *members)))
    return CollisionFilter(groups, tuple(dict.fromkeys((*base.group_exclusions, *patch.group_exclusions))),
                           tuple(dict.fromkeys((*base.exclude_pairs, *patch.exclude_pairs))), patch.parent_child_collisions)


def merge(base, patch):
    def mapped(a, b):
        result = dict(a)
        for key, value in b.items():
            if key in result:
                changes = {f.name: getattr(value, f.name) for f in fields(value) if getattr(value, f.name) is not None}
                if "material" in changes and result[key].material is not None:
                    current = result[key].material
                    material = changes["material"]
                    changes["material"] = replace(current, **{f.name: getattr(material, f.name) for f in fields(material)
                                                               if getattr(material, f.name) is not None})
                value = replace(result[key], **changes)
            result[key] = value
        return result

    cf = (merge_filter(base.collision_filter, patch.collision_filter) if base.collision_filter is not None
          else patch.collision_filter)
    frames = {f.name: f for f in (*base.add_frames, *patch.add_frames)}
    return AssetOverrides(*(mapped(getattr(base, name), getattr(patch, name))
                            for name in ("links", "geoms", "joints", "actuators")),
                          add_frames=tuple(frames.values()), collision_filter=cf,
                          scale=patch.scale if patch.scale is not None else base.scale)


def patch_ir(ir, overrides):
    if overrides == AssetOverrides():
        return ir, ()
    try:
        result, diagnostics = apply_overrides(ir, overrides)
        if hasattr(ir, "_bundle_paths"):
            bind(result, ir._bundle_paths)
        return result, diagnostics
    except NotImplementedError:
        return _stand_in(ir, overrides)


def _stand_in(ir, overrides):
    def scalar(value):
        return value if value is not None and not isinstance(value, Dist) else None

    def updates(patch, names):
        return {name: v for name in names if (v := scalar(getattr(patch, name))) is not None}

    def matching(table, name):
        for key, patch in getattr(overrides, table).items():
            if (re.fullmatch(key[3:], name) is not None) if key.startswith("re:") else key == name:
                used.add((table, key))
                yield patch

    def material(base, patch):
        return replace(base or PBRMaterial(), **updates(patch, [f.name for f in fields(patch)])) if patch else base

    used = set()
    links = []
    for link in ir.links:
        inertial, visual, collision = link.inertial, list(link.visuals), list(link.collisions)
        for patch in matching("links", link.name):
            if inertial:
                kw = updates(patch, ("mass", "com", "inertia"))
                if "mass" in kw and "inertia" not in kw and inertial.mass > 0:
                    kw["inertia"] = tuple(x * kw["mass"] / inertial.mass for x in inertial.inertia)
                inertial = replace(inertial, **kw)
            elif scalar(patch.mass) is not None or patch.inertia is not None or patch.com is not None:
                from .ir import Inertial

                inertial = Inertial(scalar(patch.mass) or 0., patch.com or (0.,)*3, patch.inertia or (0.,)*6)
            visual = [replace(g, material=material(g.material, patch.material)) for g in visual]
            collision = [replace(g, contact=replace(g.contact, **updates(patch, ("friction", "restitution")))) for g in collision]
        res = []
        for is_visual, geoms in ((True, visual), (False, collision)):
            group = []
            for geom in geoms:
                enabled = True
                for p in matching("geoms", f"{link.name}/{geom.name}"):
                    if p.enabled is not None:
                        enabled = p.enabled
                    geom = replace(geom, **updates(p, ("geometry", "origin")))
                    if is_visual:
                        geom = replace(geom, material=material(geom.material, p.material))
                    else:
                        geom = replace(geom, contact=replace(geom.contact, **updates(p, ("friction", "restitution"))),
                                       **updates(p, ("groups",)))
                if enabled:
                    group.append(geom)
            res.append(tuple(group))
        links.append(replace(link, inertial=inertial, visuals=res[0], collisions=res[1]))
    joints, actuators = [], list(ir.actuators)
    for joint in ir.joints:
        for p in matching("joints", joint.name):
            joint = replace(joint, **updates(p, ("limits", "damping", "friction", "armature", "default_position")))
        joints.append(joint)
        for p in matching("actuators", joint.name):
            indices = [i for i, a in enumerate(actuators) if a.joint == joint.name]
            kw = updates(p, ("kind", "kp", "kd", "effort_limit", "velocity_limit", "ctrl_range"))
            if not indices and p.kind:
                actuators.append(Actuator(joint.name, joint.name, **kw))
            for i in indices:
                actuators[i] = replace(actuators[i], **kw)
    diagnostics = tuple(Diagnostic("warning", "OVERRIDE_NO_MATCH", f"{table} override {key!r} matched nothing")
                        for table in ("links", "geoms", "joints", "actuators")
                        for key in getattr(overrides, table) if (table, key) not in used)
    frames = {f.name: f for f in (*ir.frames, *overrides.add_frames)}
    result = replace_ir(ir, links=tuple(links), joints=tuple(joints), actuators=tuple(actuators),
                        frames=tuple(frames.values()), collision_filter=merge_filter(ir.collision_filter, overrides.collision_filter))
    if overrides.scale is not None:
        from ._scale import scale_ir

        result = scale_ir(result, overrides.scale)
    return result, diagnostics
