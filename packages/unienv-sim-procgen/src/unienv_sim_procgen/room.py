"""Generate one digest-pinned, simulator-independent room recipe."""

import json
from math import cos, radians, sin, tan
from random import Random

from unienv_sim.assets.manifest import read_local_package
from unienv_sim.physics.materials import material_class
from unienv_sim_assets import resolve
from unienv_sim_assets.layout import decode_layout

from .catalog import canonical
from .placement import furniture, scatter, shell
from .settle import settle


def look(program, scene, catalog, rng, seed):
    def pick(prefix, palette):
        options = [catalog.media[prefix + name] for name in palette if prefix + name in catalog.media]
        if not options:
            raise ValueError(f'No pinned {prefix} in palette {palette}')
        return options[seed % len(options)]

    materials = {
        slot: pick('material/', palette)
        for slot, palette in [('floor', program.floors), ('wall', program.walls), ('ceiling', program.ceilings)]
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
    # lat-long sky). Distant lights emit along local -Z into the east window.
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


def room(program, catalog, seed):
    rng = Random(seed)
    scene = shell(program, rng, catalog)
    fixed = furniture(program, scene, catalog, rng)
    objects, receptacles = scatter(program, scene, fixed, catalog, rng)
    placements, version = settle(scene, fixed + objects)
    paint, materials, lighting = look(program, scene, catalog, rng, seed)
    recipe = {
        'version': 2,
        'generator': {
            'name': 'unienv-sim-procgen/' + program.name,
            'version': '0.0.1',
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
    result = json.loads(canonical(recipe))
    decode_layout(result, pinned=True)
    return result
