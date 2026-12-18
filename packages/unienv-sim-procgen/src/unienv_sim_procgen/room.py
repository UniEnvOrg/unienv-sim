"""Generate one digest-pinned, simulator-independent room recipe."""

import json
from dataclasses import replace
from math import cos, radians, sin, tan
from random import Random

from unienv_sim.assets.manifest import read_local_package
from unienv_sim.physics.materials import material_class
from unienv_sim_assets import load, resolve
from unienv_sim_assets.layout import decode_layout

from .catalog import canonical
from .placement import (
    NoFit,
    bounds,
    ceiling_items,
    dimensions,
    furniture,
    kitchen_shape,
    scatter,
    separated,
    shell,
)
from .settle import settle


def look(program, scene, catalog, rng, seed):
    def pick(prefix, palette):
        options = [catalog.media[prefix + name] for name in palette if prefix + name in catalog.media]
        if not options:
            raise ValueError(f'No pinned {prefix} in palette {palette}')
        return options[seed % len(options)]

    materials = {
        slot: pick('material/', palette)
        for slot, palette in [
            ('floor', program.floors),
            ('wall', program.walls),
            ('ceiling', program.ceilings),
        ]
    }
    w, d, h = scene['size']
    paint = {'ceiling': [0.75, 0.75, 0.75], 'baseboard': [0.68, 0.68, 0.68]}
    if materials['wall'] == catalog.media.get('material/white_plaster_02'):
        paint['wall'] = list(program.paints[seed % len(program.paints)])
    # Distribute the target task illuminance over the long axis, assuming
    # 65% luminaire utilisation. Keep the sun a secondary window accent.
    count = 2 if w * d >= 15 else 1
    nx, ny = (count, 1) if w >= d else (1, count)
    lamps = [
        {
            'position': [w * ((x + 0.5) / nx - 0.5), d * ((y + 0.5) / ny - 0.5), h - 0.04],
            'size': [0.9, 0.75],
            'power': round(program.lux * w * d / (nx * ny * 0.65)),
            'temperature_k': program.temperature,
        }
        for x in range(nx)
        for y in range(ny)
    ]
    # Match the sun disk in Kloofendal (pixel 614, 119 of the 1024x512
    # lat-long sky). Distant lights emit along local -Z towards the south-west.
    azimuth, elevation = radians(36.03515625), radians(47.98828125)
    yaw, tilt = azimuth / 2, (radians(90) - elevation) / 2
    lights = {
        'ceiling': lamps,
        'dome': pick('hdri/', program.sky),
        'dome_intensity': 60.0,
        'exposure_ev100': program.exposure,
        'sun': {
            'pose': {
                'position': [w * cos(azimuth), w * sin(azimuth), w * tan(elevation)],
                'quat': [
                    cos(yaw) * cos(tilt),
                    -sin(yaw) * sin(tilt),
                    cos(yaw) * sin(tilt),
                    sin(yaw) * cos(tilt),
                ],
            },
            'temperature_k': 5500.0,
            'illuminance': rng.randint(180, 350),
        },
    }
    return paint, materials, lights


def physics(placements, materials):
    surfaces = {}
    for slot, ref in materials.items():
        _, package = read_local_package(resolve(ref, offline=True).path)
        if package['kind'] != 'material':
            raise ValueError(f'{slot}: not a material package')
        name = package['metadata']['physical_class']
        mat = material_class(name)
        surfaces[slot] = {
            'class': name,
            'static_friction': mat.static_friction,
            'dynamic_friction': mat.dynamic_friction,
            'restitution': mat.restitution,
            'source': 'derived:material_class:' + name,
        }
    return {'shell': surfaces, **{p.name: p.item.physics for p in placements}}


def plan(program, catalog, rng, seed):
    """Return the shell, furniture, scatter and receptacles before baking."""
    return _plan(program, catalog, rng, seed)[:4]


def _plan(program, catalog, rng, seed):
    # Latin hypercube over consecutive batches: independent shuffled
    # tenths on each axis, jittered within each bin. No batch state.
    batch, index = divmod(seed, 10)
    strata = Random(f'{batch}:{program.name}')
    size = dimensions(program, rng)
    for axis, (low, high) in enumerate((program.width, program.depth)):
        order = list(range(10))
        strata.shuffle(order)
        size[axis] = round(low + ((high - low) * order[index] + size[axis] - low) / 10, 3)
    shape = kitchen_shape(program, size, rng) if dict(program.furniture).get('corner_120') else 'L'

    def decorate(quotas):
        for tag, count in quotas:
            if tag in program.variable_decor and count > 1:
                count = rng.randint(count - 1, count)
            yield tag, count

    program = replace(
        program, furniture=tuple(decorate(program.furniture)), scatter=tuple(decorate(program.scatter))
    )
    ceiling = [i for i in catalog.items if i.category == 'ceiling_mounted']
    # Stock programs keep one footprint. Required stations may resample after
    # exhausting the usual placement budget; disclose that bias in the bake.
    required = program.workstation and program.workstation.required
    for attempt in range(96 * (9 if required else 1)):
        if attempt and not attempt % 96:
            size = dimensions(program, rng)
            if dict(program.furniture).get('corner_120'):
                shape = kitchen_shape(program, size, rng)
        station, shortfall = [], {}
        scene = shell(program, rng, catalog, size=size)
        try:
            fixed = furniture(program, scene, catalog, rng, shape=shape, station=station)
            blocks = station[0].blocks if station else ()
            objects, receptacles = scatter(program, scene, fixed, catalog, rng, reserved=blocks, shortfall=shortfall)
        except NoFit as error:
            last = error
            continue
        fixed.extend(ceiling_items(program, scene, fixed + objects, ceiling, rng, reserved=blocks))
        return scene, fixed, objects, receptacles, station, shortfall, attempt // 96
    raise ValueError(f'{program.name}: cannot fit after retries: {last}') from last


def room(program, catalog, seed):
    rng = Random(seed)
    scene, fixed, objects, receptacles, station, shortfall, resamples = _plan(program, catalog, rng, seed)
    placements, version = settle(scene, fixed + objects)
    if station:
        reservation = station[0]
        row = reservation.row
        # Only supporting modules may have inaccessible doors/drawers.
        row['blocked_articulations'] = {}
        for p in fixed:
            if p.name in row['supports'] and p.item.kind == 'fixture':
                ir = load(p.item.ref, offline=True).ir
                joints = ir.with_pinned_scene_base().movable_joints
                if joints:
                    row['blocked_articulations'][p.name] = [j.name for j in joints]
        # Dynamic props can shift or turn while settling. Recheck their actual
        # final poses (not the stale pre-settle clearance stored by Placed).
        retained = []
        for p in placements:
            if not p.item.fixed:
                space = bounds(p.item.swept, p.quat) + p.position
                if any(not separated(space, b, 0.) for b in reservation.blocks):
                    continue
            retained.append(p)
        placements = retained
        kept = {p.name for p in placements}
        for p in objects:
            if p.name not in kept:
                tag = p.name.rsplit('_', 1)[0]
                shortfall[tag] = shortfall.get(tag, 0) + 1
    paint, materials, lighting = look(program, scene, catalog, rng, seed)
    recipe = {
        'version': 2,
        'generator': {
            'name': 'unienv-sim-procgen/' + program.name,
            'version': '0.0.2',
            'seed': seed,
            'catalog_snapshot': catalog.snapshot,
            'mujoco_version': version,
        },
        'shell': {**scene, 'paint': paint},
        'fixtures': {p.name: p.row() for p in placements if p.item.kind == 'fixture'},
        'objects': {p.name: p.row() for p in placements if p.item.kind == 'object'},
        'receptacles': receptacles,
        'materials': materials,
        'lighting': lighting,
        'physics': physics(placements, materials),
    }
    if program.workstation:
        recipe['version'] = 3
        recipe['workstations'] = [r.row for r in station]
        recipe['generator'].update(footprint_resamples=resamples, scatter_shortfall=shortfall,
                                   removed_furniture=station[0].removed if station else [])
    result = json.loads(canonical(recipe))
    decode_layout(result, pinned=True)
    return result
