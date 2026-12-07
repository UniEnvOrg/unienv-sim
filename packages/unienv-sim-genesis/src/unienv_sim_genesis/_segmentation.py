"""Genesis native segmentation palettes and canonical scene ID bindings."""
from collections import Counter
from contextlib import contextmanager
from xml.etree import ElementTree as ET

import numpy as np
import torch

from genesis.vis.rasterizer_context import SegmentationColorMap
from unienv_sim.world.segmentation import GEOMETRIC_LEVELS, SEG_OUTPUTS, gather_ids

_NATIVE_LEVEL = {"entity": "entity", "link": "link", "visual": "geom"}


def source_visuals(path):
    """Read the link-local order and mesh identity of the visuals Genesis will load."""
    if path is None:  # native plane, which has at most one visual
        return {}
    return {link.attrib["name"]: [(vis.get("name"), mesh.get("filename") if mesh is not None else None)
                                 for vis in link.findall("visual")
                                 for mesh in (vis.find("geometry/mesh"),)]
            for link in ET.parse(path).findall("link")}


def _visual_names(link, source, canonical):
    if source is None:
        if len(link.vgeoms) <= 1 and len(canonical.visuals) == len(link.vgeoms):
            return [visual.name for visual in canonical.visuals]
        raise ValueError(f"Cannot bind Genesis native visuals on {link.name!r}")
    # The URDF parser preserves visual order but emits a native vgeom for each
    # submesh/material. A repeated path has the same number of parts per use.
    paths = [v.desc.vmesh.metadata.get("mesh_path") for v in link.vgeoms]
    occurrences = Counter(path for _, path in source if path is not None)
    counts = Counter(paths)
    expanded = [(name, path) for name, path in source
                for _ in range(1 if path is None else counts[path] // occurrences[path])]
    if [path for _, path in expanded] != paths or any(not counts[path] for path in occurrences):
        raise ValueError(f"Cannot bind Genesis native visuals on {link.name!r} to canonical URDF visuals")
    return [name for name, _ in expanded]


class Segmentation:
    def __init__(self, world, routes):
        self.world = world
        self.levels = {variant: {key[4:] for route in routes.values() for key, v in route
                                 if key in SEG_OUTPUTS and v == variant}
                       for variant in ("raster", "batch")}
        levels = set.union(*self.levels.values())
        self.finest = next((level for level in reversed(GEOMETRIC_LEVELS) if level in levels), None)
        self.native_level = _NATIVE_LEVEL[self.finest] if self.finest else "entity"
        self.ids = {level: {} for level in levels}
        self.lookups = {}
        self.palettes = {}
        self.batch_mixed = {}

    def bind(self, native, key, canonical, source):
        if not self.finest:
            return
        table = self.world.segmentation
        link = native.get_link(canonical.name)
        if "entity" in self.ids:
            self.ids["entity"][native.idx] = table.geom_id("entity", key, canonical.name)
        if "link" in self.ids:
            self.ids["link"][native.idx, link.idx] = table.geom_id("link", key, canonical.name)
        if "visual" in self.ids:
            names = _visual_names(link, source, canonical)
            for vgeom, name in zip(link.vgeoms, names, strict=True):
                core_id = table.geom_id("visual", key, canonical.name, name)
                if not core_id:
                    raise ValueError(f"Cannot map Genesis visual {name!r} on {key}/{canonical.name} "
                                     "to a canonical visual for seg_visual")
                self.ids["visual"][native.idx, link.idx, vgeom.idx] = core_id

    def bind_soft(self, native, key, *, fem=False):
        table = self.world.segmentation
        for level, ids in self.ids.items():
            core = table.geom_id(level, key, "surface", "surface")
            ids[native.idx] = core
            if fem and level != "entity":
                ids[native.idx, 0] = core

    def finalize(self, visualizer):
        def project(key, level):
            if key == -1:
                return key
            if level == "entity":
                return key[0] if isinstance(key, tuple) else key
            return key[:2] if level == "link" and isinstance(key, tuple) else key

        def lookup(variant, level, palette, *, reduce=False):
            # Genesis compact ID 0 is background for both variants. Raster's
            # native codes are stable even when recon creates new mesh nodes;
            # derive every requested level with a lookup, not a node-map swap.
            keys = (palette.idxc_map[i] for i in range(len(palette.idxc_map)))
            lut = np.array([self.ids[level].get(project(key, level) if reduce else key, 0)
                            for key in keys], dtype=np.int32)
            self.lookups[variant, level] = torch.as_tensor(lut, device=self.world.device)

        if self.levels["raster"]:
            for level in self.levels["raster"]:
                lookup("raster", level, visualizer.context.seg_color_map, reduce=True)
        if self.levels["batch"]:
            retriever = visualizer.batch_renderer._geom_retriever
            native_keys = [retriever.get_seg_key(vgeom) for vgeom in retriever.rigid_solver.vgeoms]
            for level in self.levels["batch"]:
                keys = [project(key, level) for key in native_keys]
                if len(self.levels["batch"]) > 1:
                    # Madrona always returns raw geom hits. If its camera batch
                    # mixes levels, compose its palette and our core ID mapping
                    # here, rather than rendering the whole batch per palette.
                    core_ids = np.array([0, *(self.ids[level].get(k, 0) for k in keys)], dtype=np.int32)
                    self.batch_mixed[level] = torch.as_tensor(core_ids, device=self.world.device)
                if level == self.finest:
                    lookup("batch", level, retriever.seg_color_map)
                    continue
                palette = SegmentationColorMap(to_torch=True)
                indices = [palette.seg_key_to_idxc(key) for key in keys]
                self.palettes["batch", level] = (retriever, torch.tensor(indices, dtype=torch.int32,
                                                                        device=self.world.device))
                lookup("batch", level, palette)
            if self.batch_mixed:
                indices = torch.arange(1, 1 + len(native_keys), dtype=torch.int32, device=self.world.device)
                self.palettes["batch", "mixed"] = (retriever, indices)

    @contextmanager
    def use(self, variant, level, visualizer=None):
        if variant == "raster" and level is not None and visualizer is not None:
            context = visualizer.context
            attr = "seg_idxc_rgb_arr_to_idxc_arr"
            # Scope this to our render call so native cameras/users still
            # receive Genesis's usual compact-index arrays.
            original = vars(context).get(attr)
            setattr(context, attr, lambda rgb: rgb)
            try:
                yield
            finally:
                if original is None:
                    delattr(context, attr)
                else:
                    setattr(context, attr, original)
            return
        binding = self.palettes.get((variant, level))
        if binding is None:
            yield
        else:
            retriever, indices = binding
            original, retriever.geom_idxc = retriever.geom_idxc, indices
            try:
                yield
            finally:
                retriever.geom_idxc = original

    def pack(self, variant, level, codes, *, mixed=False):
        # Both pinned Genesis variants encode background as compact index zero.
        lookup = self.batch_mixed[level] if mixed else self.lookups[variant, level]
        return gather_ids(lookup, codes.to(torch.int32))
