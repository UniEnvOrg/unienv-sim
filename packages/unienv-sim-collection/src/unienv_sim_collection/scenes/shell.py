"""Load-time construction of the baked v2 shell and light rig (no sampling)."""

from itertools import product

from unienv_sim.assets import (
    Asset,
    AssetIR,
    Box,
    CollisionGeom,
    ContactParams,
    Link,
    PBRMaterial,
    TriangleMesh,
    VisualGeom,
    read_manifest,
)
from unienv_sim.assets.importers.primitives import compose_pose
from unienv_sim.assets.manifest import read_local_package
from unienv_sim.scene import DistantLight, DomeLight, Lighting, Pose, RectLight
from unienv_sim_assets import resolve


def surface(ref, slot, expected_class):
    package = resolve(ref)
    _, data = read_local_package(package.path)
    meta = data['metadata']
    if data['kind'] != 'material' or meta['physical_class'] != expected_class:
        raise ValueError(f'{slot}: material does not match baked physical class')
    manifest = read_manifest(package.path)
    maps = {}
    for channel, path in meta['maps'].items():
        if path not in manifest.hashes:
            raise ValueError(f'{slot}: unpinned texture path {path}')
        maps[channel] = str(package.path / path)
    return (
        PBRMaterial(
            slot,
            base_color_texture=maps['base_color'],
            normal_texture=maps['normal'],
            metallic=1.0,
            metallic_roughness_texture=maps.get('orm'),
            occlusion_texture=maps.get('orm', maps.get('ao')),
            metallic_texture=maps.get('metallic'),
            roughness_texture=maps.get('roughness'),
        ),
        meta['tile_size_m'],
    )


def tiled_box(size, center, tile):
    """Box primitive with outward winding and continuous metre-based UVs across cuts."""
    vertices = tuple(product(*[(-s / 2, s / 2) for s in size]))
    faces, uv = [], []
    for axis in range(3):
        # Keep vertical V on both pairs of walls.
        u, v = ((1, 2), (2, 0), (0, 1))[axis]
        for sign in (-1, 1):

            def index(a, b, axis=axis, u=u, v=v, sign=sign):
                row = [0] * 3
                row[axis], row[u], row[v] = sign, a, b
                return sum((x > 0) << (2 - i) for i, x in enumerate(row))

            quad = [index(-1, -1), index(1, -1), index(1, 1), index(-1, 1)][::sign]
            for tri in (quad[:3], [quad[0], quad[2], quad[3]]):
                faces.append(tuple(tri))
                axes = (v, u) if axis == 1 else (u, v)
                uv.append(tuple(tuple((vertices[i][j] + center[j]) / tile for j in axes) for i in tri))
    return TriangleMesh(vertices, tuple(faces), texcoords=tuple(uv))


def shell_boxes(shell):
    w, d, h = shell.size
    t = 0.10
    yield 'floor', (w, d, t), (0.0, 0.0, -t / 2)
    yield 'ceiling', (w, d, t), (0.0, 0.0, h + t / 2)
    for axis, sign, opening in ((0, 1, None), (0, -1, shell.door), (1, -1, None), (1, 1, shell.window)):
        length, span = (w, d) if axis == 0 else (d, w)

        def segment(a, b, low, high, trim=False, *, axis=axis, sign=sign, span=span):
            depth = 0.018 if trim else t
            along = (a + b) / 2
            across = sign * (span / 2 + (-depth if trim else depth) / 2)
            dims = (b - a, depth) if not axis else (depth, b - a)
            pos = (along, across) if not axis else (across, along)
            return 'baseboard' if trim else 'wall', (*dims, high - low), (*pos, (high + low) / 2)

        if not opening:
            yield segment(-length / 2, length / 2, 0, h)
        else:
            width, height, *bottom = opening
            z = bottom[0] if bottom else 0.0
            yield segment(-length / 2, -width / 2, 0, h)
            yield segment(width / 2, length / 2, 0, h)
            if z:
                yield segment(-width / 2, width / 2, 0, z)
            yield segment(-width / 2, width / 2, z + height, h)
        if shell.baseboard:
            if opening and axis == 0:
                yield segment(-length / 2, -opening[0] / 2, 0, shell.baseboard, True)
                yield segment(opening[0] / 2, length / 2, 0, shell.baseboard, True)
            else:
                yield segment(-length / 2, length / 2, 0, shell.baseboard, True)


def build_shell(shell, materials, physics):
    visuals, collisions = [], []
    for index, (role, size, pos) in enumerate(shell_boxes(shell)):
        slot = 'wall' if role == 'baseboard' and role not in materials else role
        name = f'{role}_{index}'
        mat, tile = materials[slot]
        row = physics[slot]
        visuals.append(VisualGeom(name + '_visual', tiled_box(size, pos, tile), Pose(pos), mat))
        collisions.append(
            CollisionGeom(
                name, Box(size), Pose(pos), ContactParams(row['dynamic_friction'], row['restitution'])
            )
        )
    return Asset(
        AssetIR('shell', 'base', (Link('base', visuals=tuple(visuals), collisions=tuple(collisions)),))
    )


def lighting(data, offset):
    dome = resolve(data['dome'])
    if read_local_package(dome.path)[1]['kind'] != 'hdri':
        raise ValueError('Expected HDRI package')
    sky = read_manifest(dome.path).sources['*']
    lamps = [
        RectLight(
            f'ceiling_{i}',
            pose=compose_pose(offset, Pose(tuple(row['position']))),
            temperature_k=row['temperature_k'],
            power=row['power'],
            size=tuple(row['size']),
        )
        for i, row in enumerate(data['ceiling'])
    ]
    sun = data['sun']
    pose = Pose(**{k: tuple(v) for k, v in sun['pose'].items()})
    lamps.append(
        DistantLight(
            'sun',
            pose=compose_pose(offset, pose),
            temperature_k=sun['temperature_k'],
            illuminance=sun['illuminance'],
        )
    )
    return Lighting(
        lights=lamps,
        dome=DomeLight(texture=str(sky), intensity=data['dome_intensity']),
        exposure_ev100=data['exposure_ev100'],
    )
