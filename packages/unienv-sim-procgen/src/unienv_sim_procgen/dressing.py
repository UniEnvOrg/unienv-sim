"""Versioned, deterministic, visual-only contributions for a baked room."""

from dataclasses import asdict, dataclass, replace
from hashlib import sha256
from math import floor
from random import Random

from unienv_sim import Asset, AssetIR, Lighting
from unienv_sim.assets import Link
from unienv_sim.recording import recorded_replay_fingerprint, replay_fingerprint
from unienv_sim_assets.layout import WALLS, ProceduralShell, RoomLayoutV2, decode_layout
from unienv_sim_collection.scenes._table_mesh import Mesh
from unienv_sim_collection.scenes.shell import oriented_shell_boxes, procedural_shell, surface

from ._dressing_light import calibrated_lighting
from .catalog import canonical
from .dressing_palette import FINISHES, PAINTS


@dataclass(frozen=True)
class RoomDressing:
    asset: Asset
    lighting: Lighting
    shell_fingerprint: str
    manifest: dict


def _digest(data):
    return 'sha256:' + sha256(canonical(data).encode()).hexdigest()


def _choices(program, shell, rng):
    paint = rng.choice(PAINTS)
    paint_pct, paper_pct = {'office': (70, 15), 'living_room': (55, 30)}.get(program, (100, 0))
    roll = rng.randrange(100)
    feature = rng.choice(tuple(WALLS)) if paint_pct <= roll < paint_pct + paper_pct else None
    wood = roll >= paint_pct + paper_pct
    finishes = {wall: 'wainscot' if wood else 'wallpaper' if wall == feature else 'paint' for wall in WALLS}
    # The replacement must fully hide the existing 95 mm board including
    # the eased top edge. It never changes the shell's physical envelope.
    height = max(shell.baseboard + .004, rng.randint(70, 140) / 1000)
    trim = None if rng.random() >= .6 else rng.choice(PAINTS[:4])
    slots = ['paint']
    if feature:
        slots.append('wallpaper')
    if wood or not trim:
        slots.append('wainscot')
    return dict(paint=asdict(paint), lrv=paint.lrv, walls=finishes,
                baseboard_height=height, chair_rail=rng.randint(850, 1000) / 1000 if wood else None,
                trim=asdict(trim) if trim else 'wood', materials={k: rng.choice(FINISHES[k]) for k in slots})


def _mesh(name, ref, pigment=None, gain=1.):
    mat, tile = surface(ref, name)
    if pigment:
        color = next(p.linear for p in PAINTS if p.name == pigment['name'])
        mat = replace(mat, base_color=(*(gain * c for c in color), 1.), metallic=0.,
                      base_color_texture=None, occlusion_texture=None)
    return Mesh(name, mat, tile, (0., 0.))


def _skin(mesh, axis, sign, face, lo, hi, bottom, top):
    """Same increasing along-wall/Z coordinates and tile seams as tiled_box."""
    if top - bottom < 1e-8 or hi - lo < 1e-8:
        return
    uv = [(lo, bottom), (hi, bottom), (hi, top), (lo, top)]
    if (axis == 0) != (sign > 0):
        uv.reverse()
    across = face - sign * .0015
    points = [(x, across, z) if axis == 0 else (across, x, z) for x, z in uv]
    mesh.patch(points, uv, (0., -sign, 0.) if axis == 0 else (-sign, 0., 0.))


def _visuals(shell, choices):
    refs = choices['materials']
    trim = choices['trim']
    batches = {'paint': _mesh('wall_paint', refs['paint'], choices['paint']),
               'trim': (_mesh('trim', refs['wainscot']) if trim == 'wood'
                        else _mesh('trim', refs['paint'], trim))}
    rail = choices['chair_rail']
    if rail:
        batches['panel'] = _mesh('wall_panel', refs['wainscot'])
    if 'wallpaper' in refs:
        if refs['wallpaper'] in FINISHES['paint']:
            for i, gain in enumerate((.92, .76)):
                batches[i] = _mesh(f'wall_paper_{i}', refs['wallpaper'], choices['paint'], gain)
        else:
            batches['paper'] = _mesh('wall_paper', refs['wallpaper'])
    height = choices['baseboard_height']
    # For rooms authored without boards use the same opening segmentation
    # to add trim; this copy is never passed to the physical shell builder.
    trimmed = shell if shell.baseboard else replace(shell, baseboard=height)
    for role, size, pos, axis in oriented_shell_boxes(trimmed):
        if role not in ('wall', 'baseboard'):
            continue
        if role == 'baseboard':
            extent, center = list(size), list(pos)
            # Keep the sill and casing clear of the aperture. Extend only
            # the inward face by 3 mm; keep the shell's back plane intact.
            inward = -1 if pos[1-axis] > 0 else 1
            extent[1-axis] += .003
            center[1-axis] += inward * .0015
            if abs(pos[2] - size[2]/2) < 1e-8:
                extent[2], center[2] = height, height / 2
            elif abs(pos[2] - size[2]/2 - trimmed.baseboard) < 1e-8:
                # A door jamb meets the *new* baseboard at its top.
                delta = height - trimmed.baseboard
                extent[2] -= delta
                center[2] += delta / 2
            batches['trim'].block(center, extent, radius=.001)
            continue
        sign = 1 if pos[1-axis] > 0 else -1
        face = pos[1-axis] - sign * size[1-axis]/2
        lo, hi = (pos[axis] + s * size[axis]/2 for s in (-1, 1))
        bottom, top = (pos[2] + s * size[2]/2 for s in (-1, 1))
        wall = next(k for k, v in WALLS.items() if v == (axis, sign))
        if rail:
            _skin(batches['panel'], axis, sign, face, lo, hi, bottom, min(rail, top))
            if bottom < rail < top:
                center, extent = list(pos), list(size)
                center[1-axis], center[2] = face - sign * .008, rail
                extent[1-axis], extent[2] = .014, .020
                batches['trim'].block(center, extent, radius=.0015)
            bottom = max(rail, bottom)
        if choices['walls'][wall] == 'wallpaper' and abs(abs(face) - shell.size[1-axis]/2) < 1e-8:
            if 'paper' in batches:
                _skin(batches['paper'], axis, sign, face, lo, hi, bottom, top)
                continue
            # Tonal, 144 mm repeat. Cut, don't stack coplanar strips.
            for i in range(floor(lo / .072), floor(hi / .072) + 1):
                _skin(batches[i % 2], axis, sign, face, max(lo, i * .072), min(hi, (i + 1) * .072), bottom, top)
        else:
            _skin(batches['paint'], axis, sign, face, lo, hi, bottom, top)
    return tuple(batch.visual() for batch in batches.values() if batch.faces)


def dress_room(layout, *, version='v1', keep_out=None) -> RoomDressing:
    """Dress a pinned procedural layout. V1 skins and trim need no keep-out volumes."""
    if version != 'v1':
        raise ValueError(f'Unknown room dressing version: {version!r}')
    recipe = decode_layout(layout, pinned=True) if isinstance(layout, dict) else layout
    if not isinstance(recipe, RoomLayoutV2) or not isinstance(recipe.shell, ProceduralShell):
        raise ValueError('Room dressing requires a baked procedural shell')
    generator = recipe.generator
    program = generator['name'].rsplit('/', 1)[-1]
    digest = _digest(asdict(recipe))
    seed = _digest(['room_dressing', generator['name'], program, generator['seed'], digest, version])
    choices = _choices(program, recipe.shell, Random(seed))
    rig, photometry = calibrated_lighting(recipe, program)
    visual = Link('base', visuals=_visuals(recipe.shell, choices))
    asset = Asset(AssetIR('room_dressing', 'base', (visual,)))
    fingerprint = recorded_replay_fingerprint(procedural_shell(recipe), version=3)
    manifest = dict(name='room_dressing', version=version, layout_digest=digest, program=program,
                    lighting=photometry, shell_fingerprint=fingerprint, asset_digest=replay_fingerprint(asset.ir, version=3),
                    **choices)
    manifest['digest'] = _digest(manifest)
    return RoomDressing(asset, rig, fingerprint, manifest)
