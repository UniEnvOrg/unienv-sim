"""Author the ZED housings and DROID wrist bracket in Blender (CPU, mm to m).

Run with a Python that has bpy and trimesh. No upstream CAD is imported.
The outputs are original geometry for simulation, not fabrication drawings.
"""
# SPDX-License-Identifier: Apache-2.0

from math import cos, radians, sin
from pathlib import Path

import bpy
import numpy as np
from mathutils import Matrix

from build_fr3_mounts import box, cut, drill, join, lathe, obj_text, triangulated

ROOT = Path(__file__).resolve().parents[2] / 'library/robots/parts'
TILT = radians(20.03)
FORWARD = np.array([-sin(TILT), 0., cos(TILT)])
UP = np.array([cos(TILT), 0., sin(TILT)])
LEFT = np.cross(UP, FORWARD)
# Mechanical camera mount (rear centre). Projected pocket plane and midpoint
# relative to the screw ring datum were measured from the DROID dimensions.
POCKET = -24.08 * FORWARD + 78.9 * UP + 8.25 * LEFT
CRADLE = np.stack([FORWARD, LEFT, UP], axis=1)


def shaped(name, vertices, faces):
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(vertices, [], faces)
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(obj)
    return obj


def rounded_x(name, xmin, xmax, width, height, radius, *, scale_back=1.):
    """Round a rectangle in YZ, extrude in +X. Normals point outwards."""
    ring = [(sy * (width/2-radius) + radius*cos(t), sz * (height/2-radius) + radius*sin(t))
            for sy, sz, start in [(1, 1, 0), (-1, 1, 90), (-1, -1, 180), (1, -1, 270)]
            for t in np.linspace(radians(start), radians(start+90), 9)]
    n = len(ring)
    points = [(xmin, y*scale_back, z*scale_back) for y, z in ring] + [(xmax, y, z) for y, z in ring]
    return shaped(name, points, [tuple(range(n-1, -1, -1)), tuple(range(n, 2*n)),
                  *((i, (i+1) % n, n+(i+1) % n, n+i) for i in range(n))])


def save(obj, package, filename, *, collision=False):
    solid = triangulated(obj)
    if not solid.is_volume:
        raise ValueError(f'Degenerate or open generated solid: {filename}')
    dst = ROOT / package
    dst.mkdir(parents=True, exist_ok=True)
    (dst / filename).write_text(obj_text(solid, collision=collision).replace(", +Z towards EEF", ""))
    bpy.data.objects.remove(obj, do_unlink=True)
    return solid


def zed():
    mini = 'cameras/zed_mini'
    hull = rounded_x('mini_case', 0., 14.44, 124.50, 26.5, 4., scale_back=.992)
    # A little rectangular side cut shows the USB-C port without copying the connector.
    cut(hull, box(5.46, 8.96, -64., -60., -4.75, 4.75, bevel=.4))
    save(hull, mini, 'case.obj')
    save(rounded_x('mini_face', 14., 14.64, 120.2, 23.17, 3.8), mini, 'face.obj')
    ext = 'cameras/zed_2'
    case = rounded_x('zed2_case', 0., 31.5, 174.9, 29.8, 12.3, scale_back=.988)
    for y, dia, depth in ((-18., 2.5, 9.0), (0., 5.1, 7.), (18., 2.5, 9.0)):
        drill(case, (16.9, y), dia, -16.5, -14.9+depth)
    save(case, ext, 'case.obj')
    save(rounded_x('zed2_face', 31.1, 31.9, 172.8, 27.8, 12.), ext, 'face.obj')


def bracket():
    dst = 'mounts/droid_zed_mini_wrist_mount'
    # The wrist ears sit around the rear of the circular housing. Two 3 mm
    # bores at 30.2 mm pitch are not holes on the Robotiq's mounting flange.
    xy = [(29., -17.5), (36., -21.), (46., -30.), (54., -31.),
          (54., 31.), (46., 30.), (36., 21.), (29., 17.5)]
    n = len(xy)
    foot = shaped('ears', [(x, y, z) for z in (0., 3.) for x, y in xy],
                  [tuple(range(n-1, -1, -1)), tuple(range(n, 2*n)),
                   *((i, (i+1) % n, n+(i+1) % n, n+i) for i in range(n))])
    drill(foot, (0., 0.), 69.2, -1., 4., n=128)
    for y in (-15.1, 15.1):
        drill(foot, (37.69, y), 3., -1., 4., n=40)
    # Two sloped ribs connect the measured attachment plane to the cradle.
    # Overall silhouette follows the guide photos; the rib profile is original.
    section = [(42., .85), (54., .85), (75., -6.), (81., 5.5), (60., 14.), (50., 6.), (42., 2.9)]
    n = len(section)
    for y0, y1 in [(-28., -11.), (10.5, 26.)]:
        # XZ outline is counterclockwise projected into XZ; +Y has the reverse winding.
        rib = shaped('rib', [(x, y, z) for y in (y0, y1) for x, z in section],
                     [tuple(range(n)), tuple(reversed(range(n, 2*n))),
                      *((i, n+i, n+(i+1) % n, (i+1) % n) for i in range(n))])
        join(foot, rib)
    # 131.5-mm two-piece envelope, 125.5-mm chamber; 27-mm chamber height
    # for the 26.5-mm housing. A short wrap leaves the raised lenses clear.
    cage = rounded_x('cage', -4.7, 17., 131.5, 33., 3.3)
    cut(cage, rounded_x('pocket', .0, 19., 125.5, 27., 3.4))
    # Visual joint at the original 30.5 mm end retainer. Do not divide the
    # simulated rigid solid: the fastened pair is one physical asset.
    cut(cage, box(8.5, 18., 35.1, 35.6, -18., 18.))
    # The retainer's Ø3 longitudinal clamp bore was measured on part 1.
    # Use an original paired lug and an approximate hex seat on the fixed side.
    for y0, y1 in ((25., 35.), (35.5, 41.2)):
        join(cage, box(-11.0, -3.9, y0, y1, -6., 6., bevel=.35))
    cx, cz = -7.89, .02
    for y0, y1, rad, sides in ((24., 42., 1.5, 48), (24., 28.5, 3.18, 6)):
        tool = lathe([(-y1, rad), (-y0, rad)], sides, (cx, cz))
        tool.matrix_world = Matrix.Rotation(radians(90), 4, 'X')
        cut(cage, tool)
    cage.matrix_world = Matrix(np.block([[CRADLE, POCKET[:, None]], [np.array([[0., 0., 0., 1.]])]]))
    join(foot, cage)
    solid = save(foot, dst, 'bracket.obj')
    # Generate piecewise convex contacts without filling the camera pocket
    # with a solid convex hull. Leaves mount/camera contact filtering to graft.
    poses = [(42.6, 0., 1.5, 5., 21.5, 1.5), (57., 0., 4.8, 10., 16., 4.),
             (69., 0., 1., 10., 48., 4.)]
    for i, (x, y, z, hx, hy, hz) in enumerate(poses):
        save(box(x-hx, x+hx, y-hy, y+hy, z-hz, z+hz), dst, f'hull_{i}.obj', collision=True)
    # Print a reproducible mass datum for the authoring XML (printed polymer).
    print('Bracket @ 1240 kg/m³:', solid.mass * 1240, solid.center_mass.tolist(),
          (solid.moment_inertia * 1240).tolist())


if __name__ == '__main__':
    bpy.ops.wm.read_factory_settings(use_empty=True)
    zed()
    bracket()
