"""Native geom bindings shared by the two MuJoCo-family plugins."""
import re

import numpy as np

from unienv_sim.world.segmentation import GEOMETRIC_LEVELS, SEG_OUTPUTS


def palettes(renderer, ngeom):
    levels = {key[4:] for route in getattr(renderer, "_render_routes", {}).values()
              for key, _ in route if key in SEG_OUTPUTS}
    return {level: np.zeros(ngeom, dtype=np.int32) for level in GEOMETRIC_LEVELS if level in levels}


def bind_geom_ids(table, maps, model, part, link, gids, visual):
    for level in maps.keys() - {"visual"}:
        maps[level][gids] = table.geom_id(level, part.key, link)
    if "visual" not in maps:
        return
    source = visual if visual is not None else part
    for gid in gids:
        geom = model.geom(int(gid))
        name = geom.name.removeprefix(source.prefix)
        # The exporter may emit multiple native geoms for one IR visual (one
        # per material group). Each generated name ends with the IR name.
        if source.generated_geom_names:
            match = re.fullmatch(r"visual_\d+_(.*)", name)
            canonical = match[1] if match else None
        else:
            canonical = name
        label = table.geom_id("visual", part.key, link, canonical)
        if not label:
            mid = int(model.geom_matid[gid])
            if geom.rgba[3] > 0 and (mid < 0 or model.mat_rgba[mid, 3] > 0):
                raise ValueError(f"Cannot map visible MuJoCo geom {name!r} on {part.key}/{link} "
                                 "to a canonical visual for seg_visual")
        maps["visual"][gid] = label
