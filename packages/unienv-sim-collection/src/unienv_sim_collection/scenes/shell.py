"""Load-time construction of the baked v2 shell and light rig (no sampling)."""

from dataclasses import replace
from itertools import product
from math import ceil, floor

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
from unienv_sim_assets.layout import WALLS

WALL_THICKNESS = 0.10


def surface(ref, slot, expected_class=None):
    package = resolve(ref)
    _, data = read_local_package(package.path)
    meta = data['metadata']
    if data['kind'] != 'material' or (expected_class is not None and meta['physical_class'] != expected_class):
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
    """Subdivide box faces at room-space tile boundaries.

    Some native texture readers return the fallback sample outside [0,1]
    even for a repeat sampler. Split UV seams explicitly; keep one box for
    collision and the same UV phase on either side of each opening.
    """

    def cuts(axis):
        lo, hi = ((center[axis] + direction * size[axis] / 2) / tile for direction in (-1, 1))
        for k in range(floor(lo), ceil(hi)):
            start, end = max(k, lo), min(k + 1, hi)
            if end - start > 1e-9:
                yield ((start * tile - center[axis], start - k), (end * tile - center[axis], end - k))

    vertices, normals, faces, uv = [], [], [], []
    for axis in range(3):
        u, v = ((1, 2), (0, 2), (0, 1))[axis]
        for sign, (a, b), (c, d) in product((-1, 1), cuts(u), cuts(v)):
            normal = tuple(sign if j == axis else 0.0 for j in range(3))
            start = len(vertices)
            coords = []
            for (x, s), (y, t) in ((a, c), (b, c), (b, d), (a, d)):
                vertex = [0.0] * 3
                vertex[axis], vertex[u], vertex[v] = sign * size[axis] / 2, x, y
                vertices.append(tuple(vertex))
                coords.append((s, t))
            winding = -sign if axis == 1 else sign
            for tri in ((0, 1, 2), (0, 2, 3)):
                faces.append(tuple(start + i for i in tri[::winding]))
                uv.append(tuple(coords[i] for i in tri[::winding]))
                normals.append((normal,) * 3)
    return TriangleMesh(tuple(vertices), tuple(faces), normals=tuple(normals), texcoords=tuple(uv))


def shell_boxes(shell):
    for role, size, pos, _ in oriented_shell_boxes(shell):
        yield role, size, pos


def oriented_shell_boxes(shell):
    """Shell segmentation with the along-wall axis (including hallway returns)."""
    w, d, h = shell.size
    t = WALL_THICKNESS
    yield 'floor', (w, d, t), (0.0, 0.0, -t / 2), None
    yield 'ceiling', (w, d, t), (0.0, 0.0, h + t / 2), None
    for wall, (axis, sign) in WALLS.items():
        length, span = (w, d) if axis == 0 else (d, w)
        is_door = wall == shell.door_wall and shell.door is not None
        opening = shell.door if is_door else shell.window if wall == shell.window_wall else None
        offset = shell.door_offset if is_door else shell.window_offset

        def box(role, size, pos, *, axis=axis, transverse=False):
            if axis:
                size = (size[1], size[0], size[2])
                pos = (pos[1], pos[0], pos[2])
            return role, size, pos, 1 - axis if transverse else axis

        if is_door and (depth := shell.hallway_depth):
            # Enclose the transverse hall, including the threshold.
            back = sign * (span / 2 + t + depth)
            center = back - sign * (depth + t) / 2
            yield box('floor', (length, depth + t, t), (0.0, center, -t / 2))
            yield box('ceiling', (length, depth + t, t), (0.0, center, h + t / 2))
            yield box('wall', (length, t, h), (0.0, back + sign * t / 2, h / 2))
            for side in (-1, 1):
                yield box(
                    'wall',
                    (t, depth, h),
                    (side * (length + t) / 2, back - sign * depth / 2, h / 2),
                    transverse=True,
                )
            if shell.baseboard:
                yield box(
                    'baseboard',
                    (length, 0.018, shell.baseboard),
                    (0.0, back - sign * 0.009, shell.baseboard / 2),
                )

        def segment(a, b, low, high, trim=False, *, box=box, sign=sign, span=span):
            depth = 0.018 if trim else t
            along = (a + b) / 2
            across = sign * (span / 2 + (-depth if trim else depth) / 2)
            return box(
                'baseboard' if trim else 'wall',
                (b - a, depth, high - low),
                (along, across, (high + low) / 2),
            )

        if not opening:
            yield segment(-length / 2, length / 2, 0, h)
        else:
            width, height, *bottom = opening
            z = bottom[0] if bottom else 0.0
            lo, hi = offset - width / 2, offset + width / 2
            yield segment(-length / 2, lo, 0, h)
            yield segment(hi, length / 2, 0, h)
            if z:
                yield segment(lo, hi, 0, z)
            yield segment(lo, hi, z + height, h)
            if shell.baseboard:
                band = min(0.055, (length - width) / 2 - abs(offset), h - z - height)
                for edge in (lo - band, hi):
                    if z + height > shell.baseboard:
                        yield segment(edge, edge + band, max(z, shell.baseboard), z + height, True)
                yield segment(lo - band, hi + band, z + height, z + height + band, True)
                if z:
                    sill = min(band, z)
                    yield box(
                        'baseboard',
                        (width + 2 * band, 0.06, sill),
                        (offset, sign * (span / 2 - 0.03), z - sill / 2),
                    )
        if shell.baseboard:
            if is_door:
                yield segment(-length / 2, lo, 0, shell.baseboard, True)
                yield segment(hi, length / 2, 0, shell.baseboard, True)
            else:
                yield segment(-length / 2, length / 2, 0, shell.baseboard, True)


def procedural_shell(recipe):
    """Materialize the exact shell used by live construction and replay binding."""
    physics = recipe.physics['shell']
    materials = {k: surface(v, k, physics[k]['class']) for k, v in recipe.materials.items()}
    return build_shell(recipe.shell, materials, physics)


def build_shell(shell, materials, physics):
    visuals, collisions = [], []
    for index, (role, size, pos) in enumerate(shell_boxes(shell)):
        slot = 'wall' if role == 'baseboard' and role not in materials else role
        name = f'{role}_{index}'
        mat, tile = materials[slot]
        if role in shell.paint:
            # Opaque pigment replaces albedo, retaining plaster relief and roughness.
            mat = replace(
                mat,
                name=role,
                base_color=(*shell.paint[role], 1.0),
                base_color_texture=None,
                occlusion_texture=None,
                metallic=0.0,
            )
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
