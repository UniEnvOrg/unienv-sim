"""Repartition the *visual* triangles of pinned, single-colour arm STLs.

All coordinates below are link-local mm. No cutting, remeshing or
new geometry: copy each triangle exactly once (STL, or OBJ for mask UVs).
The original external STLs remain authoritative for contact.
"""
import struct
from io import BytesIO
from xml.etree import ElementTree as ET

import numpy as np


# Axial seams in the pinned xArm tessellation: (Y range, centre X, radius).
# Link-local Y is the next joint axis. Limit to the barrel, not the elbow
# that folds back across the same plane. The base and tool have their own STL.
_XARM = {
    'link1': (33.4, 76, 0, 48.5),
    'link2': (-192, -142.4, 0, 43),
    'link3': (-68, -25.9, 52.5, 43),
    'link4': (-170, -127.9, 77.5, 43),
    'link5': (4.7, 18.1, 0, 38),
}


def xarm_regions(name, tri):
    lo, hi, cx, radius = _XARM[name]
    x, y, z = tri.transpose(2, 0, 1)
    collar = ((lo <= y) & (y <= hi) & (np.hypot(x - cx, z) <= radius)).all(axis=1)
    return np.where(collar, 'collar', 'white')


def r1_regions(name, tri):
    # The pinned CAD export stores disconnected components as contiguous
    # runs. Zero-based face intervals select the sensor assembly, visor, LED
    # and motors. Local thresholds select the cap and band UV patches.
    colors = np.full(len(tri), 'silver', dtype='U16')
    x, y, z = tri.mean(axis=1).T
    if name == 'base_link':
        colors[:7998] = 'chassis'
        colors[7998:8358] = 'graphite'
        colors[12718:] = 'graphite'
        colors[12718:15626] = 'glass'
    elif name == 'head_yaw_Link':
        colors[21869:] = 'glass'
        ear = (np.abs(y) > 50) & (np.hypot(x - 5.7, z + 17) < 24.5)
        colors[ear] = 'graphite'
    elif name == 'waist_yaw_link':
        colors[:1244] = 'graphite'
        colors[11830:14083] = 'graphite'
        colors[40710:] = 'indicator'
    elif 'shoulder_roll' in name:
        colors[(x > 1) & (np.hypot(y, z) < 32)] = 'cap'
        colors[tri[:, :, 2].min(axis=1) < -105] = 'band'
    elif 'shoulder_yaw' in name:
        outer = y if name.startswith('left_') else -y
        colors[(outer > 15) & (np.hypot(x - 16.19, z + 82.86) < 33)] = 'cap'
        colors[outer < -32.85] = 'graphite'
        colors[tri[:, :, 2].max(axis=1) > -3.45] = 'band'
    elif 'elbow' in name:
        colors[tri[:, :, 0].max(axis=1) > 109.07] = 'band'
    return colors


def _mask(material):
    from PIL import Image

    # No edge loop at the circular insert. Mask the projected end face
    # instead of approximating a circle with a jagged strip of triangles.
    y, x = np.indices((256, 256)) - 127.5
    if material == 'cap':
        value = np.where(x * x + y * y < 64**2, 117, 255)
    else:
        value = np.where(x < 0, 69, 255)  # band edge at u = 0.5
    value = value.astype('uint8')
    png = BytesIO()
    Image.fromarray(value).convert('RGB').save(png, format='PNG')
    return png.getvalue()


def _textured_obj(name, material, triangles):
    # Nine significant digits round-trip binary STL's float32 positions.
    points, indices = np.unique(triangles.reshape(-1, 3), axis=0, return_inverse=True)
    x, y, z = points.astype(float).T * 1000
    if material == 'cap':
        if 'shoulder_roll' in name:
            u, v, radius = y, z, 21.45
        else:
            u, v, radius = x - 16.19, z + 82.86, 28.15
        uv = 0.5 + np.column_stack((u, v)) / (4 * radius)
    else:
        # 4 mm band at the upper-arm pivot (108.35 mm below shoulder)
        # and a matching seam immediately before the wrist (112.18 mm).
        if 'shoulder_roll' in name:
            distance = z + 106.35
        elif 'shoulder_yaw' in name:
            distance = -z - 2
        else:
            distance = 110.18 - x
        uv = 0.5 + np.column_stack((distance, y)) / 160
    lines = ['v %.9g %.9g %.9g' % tuple(p) for p in points]
    lines.extend('vt %.9g %.9g' % tuple(p) for p in uv)
    for face in indices.reshape(-1, 3) + 1:
        lines.append('f ' + ' '.join(f'{i}/{i}' for i in face))
    return ('\n'.join(lines) + '\n').encode('ascii')


def _regions(data, classify, name, outputs):
    count, = struct.unpack_from('<I', data, 80)
    if len(data) != 84 + count * 50:
        raise ValueError(f'Expected binary STL: {name}')
    records = np.frombuffer(data, dtype='V50', offset=84)
    tri = np.ndarray((count, 3, 3), '<f4', data, offset=96, strides=(50, 12, 4))
    colors = classify(name, tri.astype(np.float64) * 1000)
    for material in sorted(set(colors.tolist())):
        subset = records[colors == material]
        if len(subset) == count:
            raise ValueError(f'No finish boundary on {name}')
        mesh = f'{name}_{material}'.lower()
        if material in ('cap', 'band'):
            path = f'visual/{mesh}.obj'
            outputs[path] = _textured_obj(name, material, tri[colors == material])
        else:
            path = f'visual/{mesh}.stl'
            outputs[path] = data[:80] + struct.pack('<I', len(subset)) + subset.tobytes()
        yield material, mesh, path


def apply_finishes(doc, inputs, outputs, *, r1):
    assets = doc.find('asset')
    if r1:
        for name in ('cap', 'band'):
            path = f'visual/{name}.png'
            outputs[path] = _mask(name)
            ET.SubElement(assets, 'texture', name=name, type='2d', file=path)
            material = assets.find(f"material[@name='{name}']")
            ET.SubElement(material, 'layer', role='rgb', texture=name)

    # The importer names anonymous geoms by their original traversal index.
    # Pin those collider identities before one visual becomes several geoms.
    for i, geom in enumerate(doc.findall('./worldbody//geom')):
        if geom.get('group') != '2':
            geom.set('name', f'__mj_geom_{i}')
    for body in doc.findall('./worldbody//body'):
        geom = body.find('geom')
        if geom is None:
            continue
        name = geom.get('mesh')
        if r1:
            if name in ('base_link', 'head_yaw_Link', 'waist_yaw_link') or any(
                    role in name for role in ('shoulder_roll', 'shoulder_yaw', 'elbow')):
                body.remove(geom)  # original group-3 collider stays in place
            else:
                geom.set('material', _r1_finish(name))
                continue
            path = f'meshes/{name}.STL'
        else:
            if name not in _XARM:
                if name == 'link_base':
                    geom.set('material', 'collar')
                continue
            geom.set('group', '3')  # originally dual-use; hide the unsplit visual
            path = f'assets/{name}.stl'
        classify = r1_regions if r1 else xarm_regions
        for material, mesh, filename in _regions(inputs[path], classify, name, outputs):
            ET.SubElement(assets, 'mesh', name=mesh, file=filename, inertia='shell')
            ET.SubElement(body, 'geom', mesh=mesh, type='mesh', material=material, group='2',
                          contype='0', conaffinity='0', mass='0')


def _r1_finish(name):
    if 'Wheel' in name or 'caster_Roll' in name:
        return 'rubber'
    if name in ('lift_mount_link', 'lift_stage1_link'):
        return 'extrusion'
    if 'shoulder_pitch' in name or 'caster_Yaw' in name:
        return 'graphite'
    if 'wrist' in name or name in ('pelvis_link', 'lift_stage2_link'):
        return 'alloy'
    return 'silver'
