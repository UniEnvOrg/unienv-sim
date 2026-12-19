"""Versioned, deterministic, visual-only contributions for a baked room."""

from dataclasses import asdict, dataclass, replace
from hashlib import sha256
from random import Random

from unienv_sim import Asset, AssetIR, Lighting
from unienv_sim.assets import Link
from unienv_sim.recording import recorded_replay_fingerprint, replay_fingerprint
from unienv_sim_assets.layout import WALLS, ProceduralShell, RoomLayoutV2, decode_layout, layout_digest
from unienv_sim_collection.scenes.shell import oriented_shell_boxes, procedural_shell

from ._dressing_light import calibrated_lighting, surface_luminance
from ._dressing_mesh import finish_mesh as _mesh, skin as _skin
from ._dressing_v2 import exposed_wall, furnish, reservations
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
    rail = rng.randint(850, 1000) / 1000 if wood else None
    refs = {'paint': rng.choice(FINISHES['paint'])}
    if feature:
        refs['wallpaper'] = rng.choice(FINISHES['wallpaper'])
    if wood:
        # Recessed panels take the trim pigment over a near-white base.
        # Mouldings always use plain wood or paint, never panel textures.
        beadboard, panel = FINISHES['wainscot']
        refs['wainscot'] = panel if trim else beadboard
    refs['trim'] = refs['paint'] if trim else rng.choice(FINISHES['wood_trim'])
    return dict(paint=asdict(paint), lrv=paint.lrv, walls=finishes, baseboard_height=height,
                chair_rail=rail, trim=asdict(trim) if trim else 'wood', materials=refs)


def _visuals(shell, choices, reserved=None):
    refs = choices['materials']
    trim = None if choices['trim'] == 'wood' else choices['trim']
    rail = choices['chair_rail']
    batches = {'paint': _mesh('wall_paint', refs['paint'], choices['paint']),
               'trim': _mesh('trim', refs['trim'], trim)}
    if rail:
        batches['panel'] = _mesh('wall_panel', refs['wainscot'], trim)
    if 'wallpaper' in refs:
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
            # V2 hugs the physical profile and leaves a reserved sill bare.
            extra = .003 if reserved is None else .0005
            inward = -1 if pos[1-axis] > 0 else 1
            extent[1-axis] += extra
            center[1-axis] += inward * extra / 2
            if reserved is not None and extent[1-axis] > .04 and reserved.intersects(center, extent):
                choices['drops'].append(dict(kind='sill', reason='reserved'))
                continue
            if abs(pos[2] - size[2]/2) < 1e-8:
                extent[2], center[2] = height, height / 2
            elif abs(pos[2] - size[2]/2 - trimmed.baseboard) < 1e-8:
                # A door jamb meets the *new* baseboard at its top.
                delta = height - trimmed.baseboard
                extent[2] -= delta
                center[2] += delta / 2
            batches['trim'].block(center, extent, radius=min(extra, .001))
            continue
        sign = 1 if pos[1-axis] > 0 else -1
        face = pos[1-axis] - sign * size[1-axis]/2
        lo, hi = (pos[axis] + s * size[axis]/2 for s in (-1, 1))
        bottom, top = (pos[2] + s * size[2]/2 for s in (-1, 1))
        wall = next(k for k, v in WALLS.items() if v == (axis, sign))
        primary = abs(abs(face) - shell.size[1-axis]/2) < 1e-8
        rect = (lo, hi, bottom, top)
        for left, right, low, high in exposed_wall(rect, wall, choices) if primary else [rect]:
            if rail:
                _skin(batches['panel'], axis, sign, face, left, right, low, min(rail, high))
                if low < rail < high:
                    center, extent = list(pos), list(size)
                    if (left, right) != (lo, hi):
                        center[axis], extent[axis] = (left + right)/2, right-left
                    center[1-axis], center[2] = face - sign * .008, rail
                    extent[1-axis], extent[2] = .014, .020
                    batches['trim'].block(center, extent, radius=.0015)
                low = max(rail, low)
            batch = 'paper' if choices['walls'][wall] == 'wallpaper' and primary else 'paint'
            _skin(batches[batch], axis, sign, face, left, right, low, high)
    return tuple(batch.visual() for batch in batches.values() if batch.faces)


def dress_room(layout, *, version='v1', keep_out=None) -> RoomDressing:
    """Dress a pinned procedural layout from the primed local asset cache.

    V2 adds glazing, fixtures, shelves and fitted kitchen details. ``keep_out``
    is an iterable of ((xmin, ymin, zmin), (xmax, ymax, zmax)) boxes in the
    room frame, in metres, before any scene offset. These supplement baked
    workstation reservations. V1 skins and trim ignore keep-out volumes.
    V3 keeps V2's room choices, adjusts sunlit exposure and lists desk
    finish candidates in the manifest.
    The replay helper applies them only to unmodified desk tops.
    """
    if version not in ('v1', 'v2', 'v3'):
        raise ValueError(f'Unknown room dressing version: {version!r}')
    recipe = decode_layout(layout, pinned=True) if isinstance(layout, dict) else layout
    if not isinstance(recipe, RoomLayoutV2) or not isinstance(recipe.shell, ProceduralShell):
        raise ValueError('Room dressing requires a baked procedural shell')
    generator = recipe.generator
    program = generator['name'].rsplit('/', 1)[-1]
    digest = layout_digest(recipe)
    # The V3 desk finish is seeded separately, never re-roll the room.
    room_version = 'v2' if version == 'v3' else version
    seed = _digest(['room_dressing', generator['name'], program, generator['seed'], digest, room_version])
    rng = Random(seed)
    choices = _choices(program, recipe.shell, rng)
    reserved, additions = None, ()
    if room_version == 'v2':
        reserved = reservations(recipe, keep_out)
        if recipe.shell.baseboard:
            # Keep the top cap off the physical board to avoid coplanar flicker.
            choices['baseboard_height'] = recipe.shell.baseboard + .0004
        additions = furnish(recipe, choices, rng, reserved)
    luminance = None
    if version == 'v3':
        from unienv_sim_collection.scenes._room_finishes import desk_finishes

        choices['desk_finishes'] = desk_finishes(recipe)
        luminance = surface_luminance(recipe, choices['desk_finishes'])
    rig, photometry = calibrated_lighting(recipe, program, luminance=luminance)
    visual = Link('base', visuals=_visuals(recipe.shell, choices, reserved) + additions)
    if room_version == 'v2':
        # A single link can only yield one seg_class ID. Supply a finer lookup
        # keyed by the names in seg_visual without changing the renderer contract.
        choices['visual_classes'] = {
            geom.name: ('cabinet' if geom.name.startswith('wall_cabinet_') else geom.name.partition('_')[0])
            for geom in visual.visuals
        }
    asset = Asset(AssetIR('room_dressing', 'base', (visual,)))
    fingerprint = recorded_replay_fingerprint(procedural_shell(recipe), version=3)
    manifest = dict(name='room_dressing', version=version, layout_digest=digest, program=program,
                    lighting=photometry, shell_fingerprint=fingerprint, asset_digest=replay_fingerprint(asset.ir, version=3),
                    **choices)
    manifest['digest'] = _digest(manifest)
    return RoomDressing(asset, rig, fingerprint, manifest)
