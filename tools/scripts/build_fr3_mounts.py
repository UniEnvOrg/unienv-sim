"""Author FR3 adapters with Blender's Exact boolean solver (units below: mm).

Run from the repository with the cip-render Python (bpy 5.3):
  python tools/scripts/build_fr3_mounts.py [--evidence PATH]
The OBJ exporter writes metres, Z up; no engine-specific coordinate conversion.
The optional evidence folder receives editable .blend snapshots and CPU renders.
"""
# SPDX-License-Identifier: Apache-2.0

import argparse
from itertools import pairwise
from math import cos, radians, sin
from pathlib import Path
from shutil import copyfile

import bpy
import bmesh
from mathutils import Vector
import numpy as np
import trimesh


ROOT = Path(__file__).resolve().parents[2] / 'library/robots/parts/mounts'
C, D = cos(radians(22.5)), sin(radians(22.5))
PL = (1, 0, 0, 0)
# z=0 is the FR3 mating face; +Z toward the EEF. The pilot/rim may project
# behind it, but is not included in the collision envelope of the adapter.


def active(obj):
    bpy.ops.object.select_all(action='DESELECT')
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj


def lathe(profile, sides=96, xy=(0, 0)):
    # A beveled, closed tool blank or cutter from (height, radius) stations.
    rings = [[(round(xy[0] + r * cos(2 * np.pi * i / sides), 7), round(xy[1] + r * sin(2 * np.pi * i / sides), 7), z)
              for i in range(sides)] for z, r in profile]
    faces = [tuple(reversed(range(sides)))]
    for a, b in pairwise(range(len(rings))):
        for i in range(sides):
            j = (i + 1) % sides
            faces.append((a * sides + i, a * sides + j, b * sides + j, b * sides + i))
    faces.append(tuple(range((len(rings)-1) * sides, len(rings) * sides)))
    mesh = bpy.data.meshes.new('profile')
    mesh.from_pydata(sum(rings, []), [], faces)
    mesh.update()
    obj = bpy.data.objects.new('profile', mesh)
    bpy.context.collection.objects.link(obj)
    return obj


def disk(radius, z0, z1, *, bevel=0.5, n=96):
    return lathe([(z0, radius-bevel), (z0+bevel, radius), (z1-bevel, radius),
                  (z1, radius-bevel)] if bevel else [(z0, radius), (z1, radius)], n)


def box(x0, x1, y0, y1, z0, z1, *, bevel=0):
    bpy.ops.mesh.primitive_cube_add(size=1, location=((x0+x1)/2, (y0+y1)/2, (z0+z1)/2))
    obj = bpy.context.object
    obj.scale = (x1-x0, y1-y0, z1-z0)
    bpy.ops.object.transform_apply(location=True, rotation=False, scale=True)
    if bevel:
        mod = obj.modifiers.new('Corner breaks', 'BEVEL')
        mod.width = bevel
        mod.segments = 2
        bpy.ops.object.modifier_apply(modifier=mod.name)
    return obj


def boolean(blank, tool, op):
    active(blank)
    modifier = blank.modifiers.new(op, 'BOOLEAN')
    modifier.operation, modifier.solver, modifier.object = op, 'EXACT', tool
    bpy.ops.object.modifier_apply(modifier=modifier.name)
    bpy.data.objects.remove(tool, do_unlink=True)
    return blank


def cut(blank, tool):
    return boolean(blank, tool, 'DIFFERENCE')


def join(blank, tool):
    return boolean(blank, tool, 'UNION')


def drill(blank, xy, d, z0, z1, n=32):
    cut(blank, lathe([(z0, d/2), (z1, d/2)], n, xy))


def circle(radius, angles):
    return [(round(radius*cos(radians(a)), 9), round(radius*sin(radians(a)), 9)) for a in angles]


def a50(blank, upper, *, lip=False, pilot_bore=0, side_exit=False):
    if lip:
        # Capture the 63h8 FR3 rim rather than the central Ø31.50 H7 bore.
        # A shallow skirt stops short of the casting and leaves the face at z=0.
        drill(blank, (0, 0), 63.2, -4, 0, 96)
    elif pilot_bore:
        join(blank, disk(15.6, -1.5, 1, bevel=0.25))
    drill(blank, circle(25, [45])[0], 6.10, -0.5, 4.5)  # Ø6 pin socket
    for xy in circle(25, [0, 90, 180, 270]):
        drill(blank, xy, 6.6, -1, upper + 2)
        drill(blank, xy, 11.5, 4, upper + 2)
    if side_exit:
        # Link7 X6 at -135° = flange -90°. Shallow cable trench on the rear.
        cut(blank, box(-5, 5, -45, 0, -2, 2.4, bevel=0.45))
    if pilot_bore:
        drill(blank, (0, 0), pilot_bore, -3, upper + 3, 64)


def allegro():
    blank = disk(37.5, -3.5, 10)
    stem = disk(19, 9, 50, bevel=0.6)
    for a, b in [(-27, -17.4), (17.4, 27)]:
        cut(stem, box(a, b, -21, 21, 8, 51))
    join(blank, stem)
    a50(blank, 10, lip=True)
    drill(blank, (0, 0), 22, -1, 51, 80)
    for xy in circle(15, [45, 90, 135, 225, 270, 315]):
        drill(blank, xy, 2.5, 44, 51)  # M3 tap minor diameter, no helical threads
    return blank, [disk(37.5, 0, 10, n=24, bevel=0), disk(19, 10, 50, n=24, bevel=0)], (0, 0, 50, *PL)


def aloha():
    blank = disk(33, 0, 9)
    # The mounting annulus is ~Ø19.5; cylindrical shoulder projects 0.45 mm
    # into the measured Ø12.2 × ~0.6 recess, leaving the contact face at z=9.
    join(blank, disk(6.0, 8.5, 9.45, bevel=0.15))
    a50(blank, 9, pilot_bore=6, side_exit=True)
    for xy in circle(8, range(0, 360, 45)):
        drill(blank, xy, 1.6, 5, 10)  # M2 taps matched to horn tessellation
    return blank, [disk(33, 0, 9, n=24, bevel=0)], (0, 0, 9, *PL)


def leap():
    blank = disk(33, 0, 10)
    join(blank, box(-18, 18, -25, 25, 9, 22, bevel=1))
    join(blank, box(-22, 22, -43, 43, 20, 26, bevel=0.9))
    a50(blank, 26, pilot_bore=14, side_exit=True)
    # Four fasteners point into a revised printed proximal end cap. Outboard
    # ears put screw heads beyond the A50 disc, with straight tool access.
    for x in [-12, 12]:
        for y in [-33, 33]:
            drill(blank, (x, y), 3.4, 19, 27)
            drill(blank, (x, y), 6.0, 19, 23.2)
    # Keep the measured proximal aperture clear; do not count it as a bolt hole.
    drill(blank, (-17.0, -3.75), 7.5, 14, 27)
    cut(blank, box(-32, -17, -7.5, 0, 15, 28, bevel=0.5))
    hulls = [disk(33, 0, 10, n=24, bevel=0), box(-18, 18, -25, 25, 10, 20),
             box(-22, 22, -43, 43, 20, 26)]
    return blank, hulls, (0, 0, 26, *PL)


def wuji():
    # Distal face supports the four OEM ears. No 92 mm transverse cantilever:
    # that number belonged to the withdrawn dorsal layout.
    blank = lathe([(-1.5, 15.4), (-1.25, 15.6), (0, 15.6), (0, 32.5), (0.5, 33), (7, 33), (10, 40), (13.3, 40), (14, 39.3)])
    # In flange coordinates the rotated OEM slots are on the diagonals;
    # the A50 holes stay cardinal.
    a50(blank, 14)
    cut(blank, box(-5, 5, -42, -16, -1, 2.4, bevel=0.45))
    for xy in circle(28.5, [45, 135, 225, 315]):
        drill(blank, xy, 5.0, 6, 15)  # M6 threaded, usable depth 8 mm
    # A 11×30 shallow keyed boss fits the OEM centre window; its cable lumen
    # stays open. There is no native pin hole in the OEM slotted plate.
    join(blank, box(-5.5, 5.5, -15, 15, 13.5, 15.2, bevel=0.28))
    drill(blank, (0, 0), 9.0, -3, 16, 48)
    hulls = [disk(33, 0, 7, n=24, bevel=0), lathe([(7, 33), (10, 40), (14, 40)], 16)]
    return blank, hulls, (0, 0, 14, C, 0, 0, D)


def umi():
    blank = disk(33, 0, 10)
    join(blank, box(25.20, 32, -20, 20, 6, 28.5, bevel=0.8))
    a50(blank, 31, pilot_bore=13, side_exit=True)
    # Local UMI y=-22.2 is the flush side of the two rear bosses. Screw centres
    # are x=±13.3, z=-18.1 in the tessellation (legacy placeholders use ±13.7).
    # Drill across the bridge, not into the A50 bolts beneath it.
    for y in [-13.3, 13.3]:
        for lo, hi, diam in [(24, 35, 3.7), (29.1, 35, 6.5)]:
            tool = lathe([(lo, diam/2), (hi, diam/2)], 40)
            # Map cutter Z→X and cutter X→−Z.
            tool.rotation_euler[1] = radians(90)
            tool.location = (0, y, 23.9)
            cut(blank, tool)
    cut(blank, box(24, 35, -5, 5, 14, 33, bevel=0.6))
    hulls = [disk(33, 0, 10, n=24, bevel=0),
             box(25.2, 32, -20, -5, 10, 28.5), box(25.2, 32, 5, 20, 10, 28.5)]
    return blank, hulls, (25.2, 0, 23.9, 0.5, -0.5, -0.5, 0.5)


DESIGNS = {
    'allegro': ('0.2.0', allegro, 'Inria-pattern 50 mm wrist riser: Ø75 base, Ø63 rim register, 6×M3 on Ø30 and Ø22 bore.'),
    'aloha': ('0.2.0', aloha, 'A50 to measured ViperX prop: Ø16 eight-hole circle and Ø12.2 centring recess.'),
    'leap_v1': ('0.1.0', leap, 'A50 to LEAP v1 proximal end cap; proposed non-OEM four-insert pattern.'),
    'wuji2': ('0.1.0', wuji, 'A50 clocking plate for the Wuji Hand 2.2 OEM right stack, with separate Ø57 four-slot pattern.'),
    'umi_gripper': ('0.1.0', umi, 'A50 to the two rear bosses on the simulated Menagerie UMI hand-held housing, not the WSG-50.'),
}
# Existing ALOHA mount ID is aloha_fr3_adapter, not aloha_gripper_fr3_adapter.


def triangulated(obj):
    mesh = obj.data
    bm = bmesh.new()
    bm.from_mesh(mesh)
    bmesh.ops.remove_doubles(bm, verts=list(bm.verts), dist=1e-4)
    bmesh.ops.dissolve_degenerate(bm, edges=list(bm.edges), dist=1e-5)
    bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    bm.to_mesh(mesh)
    bm.free()
    mesh.calc_loop_triangles()
    verts = np.array([obj.matrix_world @ v.co for v in mesh.vertices]) * 0.001
    triangles = np.array([t.vertices[:] for t in mesh.loop_triangles])
    # Exact Boolean should leave a valid manifold. Retain material cavities
    # instead of silently wrapping the visual vertices in a convex hull.
    solid = trimesh.Trimesh(vertices=verts, faces=triangles, process=True)
    solid.remove_unreferenced_vertices()
    if not solid.is_volume or len(solid.split(only_watertight=False)) != 1:
        raise ValueError(f'{obj.name}: expected one closed solid (watertight={solid.is_watertight})')
    return solid


def fmt(xs):
    return ' '.join(f'{x+0.:.9g}' for x in xs)


def obj_text(solid):
    return '\n'.join(['# UniEnv, Apache-2.0; Blender model exported in metres, +Z towards EEF',
                      *(f'v {fmt(v)}' for v in solid.vertices),
                      *('f %d %d %d' % tuple(f + 1) for f in solid.faces), ''])


def emit(name, version, note, blank, hulls, child):
    ident = f'{name}_fr3_adapter'
    dst = ROOT / ident
    dst.mkdir(exist_ok=True)
    copyfile(ROOT.parents[3] / 'LICENSE', dst / 'LICENSE')
    solid = triangulated(blank)
    (dst / 'detail.obj').write_text(obj_text(solid))
    properties = solid.mass_properties
    eigenvalues, eigenvectors = np.linalg.eigh(properties.inertia * 2700)
    if np.linalg.det(eigenvectors) < 0:
        eigenvectors[:, 2] *= -1
    from mathutils import Matrix
    quat = Matrix(eigenvectors).to_quaternion()
    inertial = (f'<inertial pos="{fmt(properties.center_mass)}" quat="{fmt(quat)}" '
                f'mass="{properties.mass*2700:.9g}" diaginertia="{fmt(eigenvalues)}" />')
    mesh = ['<mesh name="detail" file="detail.obj" />']
    geoms = ['<geom name="adapter_visual" type="mesh" mesh="detail" material="aluminium" '
             'group="2" contype="0" conaffinity="0" density="0" />']
    files = ['adapter.xml', 'detail.obj', 'LICENSE']
    for i, obj in enumerate(hulls):
        collision = triangulated(obj)
        assert collision.is_convex and len(collision.vertices) <= 64
        file = f'hull_{i}.obj'
        (dst / file).write_text(obj_text(collision))
        files.append(file)
        mesh.append(f'<mesh name="hull_{i}" file="{file}" />')
        geoms.append(f'<geom name="adapter_collision_{i}" type="mesh" mesh="hull_{i}" group="3" rgba="0 0 0 0" />')
        bpy.data.objects.remove(obj, do_unlink=True)
    (dst / 'adapter.xml').write_text('\n'.join([f'<mujoco model="{ident}">', '  <asset>',
        '    <material name="aluminium" rgba="0.39 0.43 0.48 1" metallic="0.78" roughness="0.35" />',
        *('    ' + x for x in mesh), '  </asset>', '  <worldbody>', '    <body name="plate">',
        '      ' + inertial, *('      ' + x for x in geoms), '    </body>', '  </worldbody>', '</mujoco>', '']))
    face = ', '.join(map(str, [*(i/1000 for i in child[:3]), *child[3:]]))
    listing = '\n'.join(f'"{x}" = "repo:{x}"' for x in files)
    (dst / 'package.toml').write_text(f'''id = "robots/parts/mounts/{ident}"
version = "{version}"
kind = "mount"

[frame]
up = "+z"
front = "+x"
origin = "base"

[sources]
"*" = "adapter.xml"

[interface]
role = "mount"
frames = {{ parent = {{ link = "plate" }}, child = {{ link = "plate", pose = [{face}] }} }}

[files]
{listing}

[licenses]
"**" = "Apache-2.0"

[attribution]
text = "Original UniEnv geometry authored in Blender using tools/scripts/build_fr3_mounts.py. {note} See FR3-mount-audit.md for sources and fit limitations."
notices = ["LICENSE"]

[attribution.materials]
aluminium = {{ metallic = 0.78, roughness = 0.35, rationale = "UniEnv satin aluminium estimate; no vendor texture." }}
''')
    print(f'{ident}: {len(solid.faces)} visual triangles, {len(hulls)} convex meshes, {properties.mass*2700:.4f} kg', flush=True)


def evidence(blank, name, folder):
    # Work at mm scale to preserve the same boolean tolerances in the .blend.
    scene = bpy.context.scene
    scene.unit_settings.system = 'METRIC'
    scene.unit_settings.scale_length = 0.001
    blank.name = f'{name} · machined envelope'
    mat = bpy.data.materials.new('Satin anodised aluminium')
    mat.diffuse_color = (0.38, 0.42, 0.48, 1)
    mat.use_nodes = True
    shader = mat.node_tree.nodes.get('Principled BSDF')
    shader.inputs['Base Color'].default_value = mat.diffuse_color
    shader.inputs['Metallic'].default_value = 0.70
    shader.inputs['Roughness'].default_value = 0.34
    blank.data.materials.append(mat)
    scene.render.engine = 'CYCLES'
    scene.cycles.device = 'CPU'
    scene.cycles.samples = 24
    scene.cycles.use_denoising = True
    scene.render.threads_mode = 'FIXED'
    scene.render.threads = 12
    scene.render.resolution_x = scene.render.resolution_y = 680
    scene.render.resolution_percentage = 100
    scene.world = bpy.data.worlds.new("Studio fill")
    scene.world.color = (0.25, 0.25, 0.25)
    for point, power, size in [((55, -85, 130), 750000, 95), ((-100, 0, -95), 550000, 80), ((25, 125, -25), 600000, 70)]:
        bpy.ops.object.light_add(type='AREA', location=point)
        bpy.context.object.data.energy = power
        bpy.context.object.data.size = size
        bpy.context.object.rotation_euler = (-Vector(point)).to_track_quat('-Z', 'Y').to_euler()
    bpy.ops.object.camera_add()
    camera = scene.camera = bpy.context.object
    camera.data.type = 'ORTHO'
    camera.data.ortho_scale = 109
    camera.data.clip_end = 1000
    centre = Vector((0, 0, max(v.co.z for v in blank.data.vertices) / 2))
    print(f'Blender {bpy.app.version_string}: {scene.render.engine} device={scene.cycles.device}', flush=True)
    for side, p in [('FR3', (75, -92, -133)), ('EEF', (78, -78, 142))]:
        camera.location = centre + Vector(p)
        camera.rotation_euler = (centre-camera.location).to_track_quat('-Z', 'Y').to_euler()
        scene.render.filepath = str(folder / f'{name}_{side}.png')
        bpy.ops.render.render(write_still=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(folder / f'{name}.blend'))


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--evidence', type=Path)
    ap.add_argument('--only', nargs='+', choices=DESIGNS, default=list(DESIGNS))
    args = ap.parse_args()
    if args.evidence:
        args.evidence.mkdir(parents=True, exist_ok=True)
    for name in args.only:
        bpy.ops.wm.read_factory_settings(use_empty=True)
        version, design, note = DESIGNS[name]
        blank, hulls, child = design()
        emit(name, version, note, blank, hulls, child)
        if args.evidence:
            evidence(blank, name, args.evidence.absolute())


if __name__ == '__main__':
    main()
