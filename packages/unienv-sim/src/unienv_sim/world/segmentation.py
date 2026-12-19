"""Canonical scene segmentation IDs, independent of native models and environment rows."""
from __future__ import annotations

import numpy as np

from ..assets.overrides import _patterns
from ..state.layout import slot_asset_key, slot_entity

BACKDROP = "_backdrop"
GEOMETRIC_LEVELS = ("entity", "link", "visual")
SEG_OUTPUTS = frozenset(f"seg_{level}" for level in (*GEOMETRIC_LEVELS, "class"))


def segmentation_sources(outputs, native_levels):
    """One geometric source per routed camera; class needs link or finer."""
    if not outputs:
        return {}
    finest = max(GEOMETRIC_LEVELS.index("link" if key == "seg_class" else key[4:]) for key in outputs)
    source = next((level for level in GEOMETRIC_LEVELS[finest:] if level in native_levels), None)
    return None if source is None else dict.fromkeys(outputs, f"seg_{source}")


class SegmentationTable:
    """IDs keyed by asset key, canonical link name and canonical visual name.

    Slot choices have separate asset keys but share the slot's entity ID. Allocate for
    every choice, including choices missing from the current native model (reload mode).
    """

    def __init__(self, scene, assets, visual_variants=(), *, backdrops=()):
        self.labels = {level: {0: "background"} for level in (*GEOMETRIC_LEVELS, "class")}
        self.entities = {}
        self.links = {}
        self.visuals = {}
        link_entities, link_classes, visual_links = [0], [None], [0]
        slots = {slot.name: slot for slot in scene.slots}
        specs = {spec.name: spec for spec in (*scene.robots, *scene.objects, *scene.deformables)}

        def add(level, label):
            labels = self.labels[level]
            label_id = len(labels)
            labels[label_id] = label
            return label_id

        for entity in scene.entity_names():
            entity_id = add("entity", entity)
            choices = ((slot_asset_key(entity, obj.name), slot_entity(entity, obj.name), obj)
                       for obj in slots[entity].choices) if entity in slots else ((entity, entity, specs[entity]),)
            for key, label, spec in choices:
                self.entities[key] = entity_id
                handle = assets[key]
                overrides = handle.overrides
                rules = _patterns(overrides.links, (link.name for link in handle.ir.links), "links", lambda *_: None)
                variants = [{link.name: link.visuals for link in variant[key].ir.links}
                            for variant in visual_variants if key in variant]
                for link in handle.ir.links:
                    link_label = f"{label}/{link.name}"
                    link_id = add("link", link_label)
                    self.links[key, link.name] = link_id
                    semantic = spec.semantic
                    for patch in rules[link.name]:
                        if patch.semantic is not None:
                            semantic = patch.semantic
                    if semantic is not None and (not isinstance(semantic, str) or not semantic):
                        raise ValueError(f"{link_label!r}: semantic must be a nonempty string or None")
                    link_entities.append(entity_id)
                    link_classes.append(semantic)
                    visual_names = ({"surface": None} if handle.ir.deformable_rest else
                                    dict.fromkeys(visual.name for visual in link.visuals))
                    for variant in variants:
                        visual_names.update((visual.name, None) for visual in variant.get(link.name, ()))
                    for visual_name in visual_names:
                        self.visuals[key, link.name, visual_name] = add("visual", f"{link_label}/{visual_name}")
                        visual_links.append(link_id)
        for stain in scene.stains:
            key = stain.name
            self.entities[key] = add("entity", key)
            self.links[key, "surface"] = add("link", f"{key}/surface")
            self.visuals[key, "surface", "surface"] = add("visual", f"{key}/surface/surface")
            link_entities.append(self.entities[key])
            link_classes.append("stain")
            visual_links.append(self.links[key, "surface"])
        if backdrops:
            labels = {plan.mesh.semantic or BACKDROP for plan in backdrops}
            if len(labels) != 1:
                raise ValueError("Mesh backdrops must agree on semantics across renderers")
            semantic = labels.pop()
            entity_id = self.entities[BACKDROP] = add("entity", semantic)
            links = {}
            for plan in backdrops:
                for link in plan.handle.ir.links:
                    links.setdefault(link.name, {}).update((geom.name, None) for geom in link.visuals)
            for name, visuals in links.items():
                label = f"{semantic}/{name}"
                link_id = self.links[BACKDROP, name] = add("link", label)
                link_entities.append(entity_id)
                link_classes.append(semantic)
                for visual in visuals:
                    self.visuals[BACKDROP, name, visual] = add("visual", f"{label}/{visual}")
                    visual_links.append(link_id)
        classes = {name: add("class", name) for name in sorted(set(link_classes) - {None})}
        link_entities = np.asarray(link_entities, dtype=np.int32)
        link_classes = np.asarray([classes.get(name, 0) for name in link_classes], dtype=np.int32)
        visual_links = np.asarray(visual_links, dtype=np.int32)
        self.lookups = {
            ("link", "entity"): link_entities,
            ("link", "class"): link_classes,
            ("visual", "entity"): link_entities[visual_links],
            ("visual", "link"): visual_links,
            ("visual", "class"): link_classes[visual_links],
        }

    def geom_id(self, level, asset, link, visual=None):
        """ID for a renderer's known asset, link, or visual. No ID for unknown geometry."""
        if level == "entity":
            return self.entities.get(asset, 0)
        if level == "link":
            return self.links.get((asset, link), 0)
        if level == "visual":
            return self.visuals.get((asset, link, visual), 0)
        raise ValueError(f"Not a geometric segmentation level: {level!r}")


class NativeUsdLabels:
    """Resolve one native mesh to one visual ID, without mutating the shared table.

    Native renderers label the mesh, not its material subsets. Keep the exact
    mesh name too: the importer uses it for faces outside all subsets.
    """

    def __init__(self, table):
        self.table = table
        self.merges = {}

    def resolve(self, asset, link, mesh, visual_names):
        from ..assets.importers.usd import subset_visual_name

        prefix = subset_visual_name(mesh, "")
        names = sorted(name for name in visual_names if name == mesh or name.startswith(prefix))
        if not names:
            return None
        if len(names) > 1 and self.table is not None:
            ids = tuple(self.table.geom_id("visual", asset, link, name) for name in names)
            self.merges[ids[0]] = ids
        return names[0]


def gather_ids(table, image):
    """One lookup on the producing renderer's device; both arrays are int32."""
    if isinstance(image, np.ndarray):
        return table[image]
    # IDs are nonnegative: index_select keeps int32 and skips take's per-pixel negative-index normalization.
    if type(image).__module__.split(".")[0] == "torch":
        return table.index_select(0, image.reshape(-1)).reshape(image.shape)
    return table[image]
