"""Room-space finish batches shared by dressing versions."""

from dataclasses import replace

from unienv_sim_collection.scenes._table_mesh import Mesh
from unienv_sim_collection.scenes.shell import surface

from .dressing_palette import FINISHES, PAINTS, VERTICAL_GRAIN


def finish_mesh(name, ref, pigment=None):
    mat, tile = surface(ref, name)
    if pigment:
        color = next(p.linear for p in PAINTS if p.name == pigment['name'])
        mat = replace(mat, base_color=(*color, 1.), metallic=0.)
    # Mesh.block aligns U with each piece's longest axis; rotate for
    # V-grain scans. Centre the cut away from the texture's edge seam.
    if ref in FINISHES['wood_trim']:
        vertical = ref in VERTICAL_GRAIN
        return Mesh(name, mat, tile, (.5, 0.) if vertical else (0., .5), vertical=vertical)
    return Mesh(name, mat, tile, (0., 0.))


def skin(mesh, axis, sign, face, lo, hi, bottom, top, *, depth=.0015):
    """Same increasing along-wall/Z coordinates and tile seams as tiled_box."""
    if top - bottom < 1e-8 or hi - lo < 1e-8:
        return
    uv = [(lo, bottom), (hi, bottom), (hi, top), (lo, top)]
    if (axis == 0) != (sign > 0):
        uv.reverse()
    across = face - sign * depth
    points = [(x, across, z) if axis == 0 else (across, x, z) for x, z in uv]
    mesh.patch(points, uv, (0., -sign, 0.) if axis == 0 else (-sign, 0., 0.))
