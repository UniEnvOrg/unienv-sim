"""Per-row base-color overrides on MuJoCo-family visual geoms."""
from collections.abc import Mapping
import re

import numpy as np

from unienv_sim.components import VisualMaterials as VisualMaterialsContract
from unienv_sim.viz.api import _numpy


class VisualMaterials(VisualMaterialsContract):
    """Set a linear base color on a rendered rigid entity or named visual geom.

    Other material channels remain authored. Texture replacements require a
    rebuild. Slots are not supported because their visual/parking state is managed
    separately. The renderer is local; this is not a simulation or replay field.
    """

    def __init__(self, world, name, *, variant=None):
        self.world, self.name, self.variant = world, name, variant

    def _renderer(self):
        pipeline = self.world.render_pipeline
        if pipeline is None or not self.world._compiled:
            raise ValueError("VisualMaterials needs a built render role")
        variant = self.variant or ("raytrace" if self.world.backend_name == "mjwarp" else None)
        if variant is None:
            variants = {r[1] for routes in pipeline._routes.values() for r in routes.values()
                        if r is not None and r[0] == self.world.backend_name}
            if len(variants) != 1:
                raise ValueError("VisualMaterials needs a renderer variant when rendering is mixed")
            variant = next(iter(variants))
        renderer = pipeline._renderer_for((self.world.backend_name, variant))
        if not hasattr(renderer, "_set_visual_base_color"):
            raise ValueError("VisualMaterials requires a local MuJoCo-family renderer")
        return renderer, variant

    def set_material(self, entity, geom, params: Mapping, mask=None):
        if set(params) != {"base_color"}:
            raise ValueError("VisualMaterials supports base_color only; other channels need a rebuild")
        renderer, variant = self._renderer()
        ids = self.world._ids(mask)
        color = _numpy(params["base_color"]).astype(np.float32)
        if color.shape == (4,):
            color = np.broadcast_to(color, (len(ids), 4))
        if color.shape != (len(ids), 4) or not np.all(np.isfinite(color) & (color >= 0) & (color <= 1)):
            raise ValueError("VisualMaterials base_color must be RGBA in [0, 1], broadcast or row-packed")
        gids = mesh_geom_ids(renderer, entity, geom)
        if len(ids):
            renderer._set_visual_base_color(variant, ids, gids, color)


def mesh_geom_ids(renderer, entity, geom):
    if entity not in renderer._ordinary:
        raise ValueError(f"VisualMaterials needs an ordinary rigid entity, got {entity!r}")
    part = renderer._ordinary[entity]
    source, gids = renderer._material_geoms[entity]
    if geom is not None:
        m = renderer._host if hasattr(renderer, "_host") else renderer._model

        def canonical(i):
            name = m.geom(int(i)).name.removeprefix(source.prefix)
            if source.generated_geom_names:
                match = re.fullmatch(r"visual_\d+_(.*)", name)
                return match[1] if match else None
            return name

        gids = np.asarray([i for i in gids if canonical(i) == geom], dtype=np.intp)
    if not len(gids):
        raise ValueError(f"VisualMaterials found no visible geometry {part.key}/{geom or '*'}")
    return gids


def explicit_rgba(color):
    # This exact RGBA sentinel means "inherit the native material" in MJCF.
    # A one-ULP offset selects explicit gray, without changing display precision.
    color = np.array(color, copy=True)
    inherited = np.all(color == [.5, .5, .5, 1.], axis=-1)
    color[inherited, 0] = np.nextafter(np.float32(.5), np.float32(1.))
    return color
