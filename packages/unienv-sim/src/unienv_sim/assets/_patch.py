"""Compose override documents and apply static patches with bundle resources."""
from __future__ import annotations

from dataclasses import fields, replace

from ._resources import bind
from .ir import CollisionFilter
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
    result, diagnostics = apply_overrides(ir, overrides)
    if hasattr(ir, "_bundle_paths"):
        bind(result, ir._bundle_paths)
    return result, diagnostics
