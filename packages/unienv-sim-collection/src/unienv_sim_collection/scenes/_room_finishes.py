"""Visual finish choices for baked workstation reservations."""

from functools import lru_cache
from hashlib import sha256
import json
from random import Random


# Exact reviewed pins and unique link/visual pairs, not placement-name heuristics.
# desk_a01's slab is separate from the metal frame and the black inset. Its
# existing U runs down the long axis. Oak and maple are U-grain; the available
# walnut runs along V and would require baking a rotated set of textures.
_DESK_TOPS = {
    ('hf://UniEnvOrg/unienv-sim-assets/objects/simready/desk_a01@0.2.1'
     '#sha256:8e8ff27b38d7233fbd910e072fec2aefee14a31054cc2256082e799b08262070'): (
        ('desk_01_obj_00', 'desk_01_mesh_00__m_opaque__plastic__glossy_white_a01'),
    ),
}
_DESK_PRIORS = {'laminate': 3, 'oak': 3, 'maple': 1}


# Relative weights, not survey frequencies. The order is part of table_finish_v1.
_TABLE_PRIORS = {
    'kitchen': {'laminate': 4, 'quartz': 2, 'granite': 2, 'butcher_block': 3, 'stainless': 1},
    'office': {'laminate': 4, 'oak': 3, 'walnut': 2, 'melamine': 1},
    'living_room': {'oak': 4, 'walnut': 4, 'maple': 2, 'granite': 1},
}


def sampled_table(layout, name):
    rng = _finish_rng(layout, name, 'table_finish_v1')
    program = layout.generator['name'].rsplit('/', 1)[-1]
    weights = _TABLE_PRIORS.get(program, _TABLE_PRIORS['living_room'])
    finish = rng.choices(tuple(weights), weights=tuple(weights.values()))[0]
    frame = rng.choice(('powder_coat', 'stainless'))
    return finish, frame


def _finish_rng(layout, name, domain):
    from unienv_sim_assets.layout import layout_digest

    encoded = json.dumps([layout_digest(layout), name, domain], allow_nan=False, sort_keys=True, separators=(',', ':'))
    return Random('sha256:' + sha256(encoded.encode()).hexdigest())


def desk_finishes(layout):
    """Per-reservation candidates, independent of whether a recorded visual was edited."""
    surfaces = {s.surface for s in getattr(layout, 'workstations', ()) if s.mode == 'furniture'}
    choices = {}
    for p in layout.placements:
        if p.name in surfaces and not p.dynamic and p.ref in _DESK_TOPS:
            rng = _finish_rng(layout, p.name, 'desk_finish_v1')
            choices[p.name] = rng.choices(tuple(_DESK_PRIORS), weights=tuple(_DESK_PRIORS.values()))[0]
    return choices


def _slab(finish):
    from ._table_parts import _batch

    return _batch('desk_top', finish, (0., 0.)).material


def desk_geoms(ref, finish):
    from unienv_sim.assets import GeomOverride

    return {f'{link}/{name}': GeomOverride(material=_slab(finish)) for link, name in _DESK_TOPS[ref]}


@lru_cache(maxsize=len(_DESK_TOPS))
def _originals(ref):
    from unienv_sim_assets import load

    ir = load(ref, offline=True).ir
    return {(link.name, v.name): v.material for link in ir.links for v in link.visuals}


def recorded_desks(layout, scene, choices):
    """Respect both edits baked into a recording and ObjectSpec material overrides."""
    refs = layout.parts
    materials = {}
    for obj in scene.objects:
        if obj.name not in choices or not obj.fixed:
            continue
        ref = refs[obj.name]
        asset = obj.asset.with_overrides(obj.overrides) if obj.overrides else obj.asset
        tops = _DESK_TOPS[ref]
        # Replay addresses visuals by name across all links. Refuse a
        # missing slab or ambiguous name rather than repainting other parts.
        names = {name for _, name in tops}
        visuals = [(link.name, v.name, v.material) for link in asset.ir.links for v in link.visuals if v.name in names]
        if len(visuals) != len(names) or {(link, name) for link, name, _ in visuals} != set(tops):
            continue
        original = _originals(ref)
        if all(material == original[link, name] for link, name, material in visuals):
            materials[obj.name] = {name: _slab(choices[obj.name]) for _, name in tops}
    return materials
