"""Regenerate the two fixed UMI colliders from the pinned MIT Menagerie STLs.

Pass the verified `umi_gripper/assets` directory as the only argument. The
finger meshes already have at most 41 convex-hull support vertices. The body
and camera keep <=64 support vertices for MJX; their visual STLs are unchanged.
"""
# SPDX-License-Identifier: Apache-2.0

from pathlib import Path
import sys

import numpy as np
from scipy.spatial import ConvexHull
import trimesh

D = Path(__file__).resolve().parents[2] / 'library/robots/parts/eefs/umi_gripper'
REV = '98a70c569c4c1b6da467a20012f766ee1f8dc521'


def build(assets):
    # First keep support points along a Fibonacci sphere and all Cartesian
    # extrema, then greedily add the source vertex farthest from the hull.
    i = np.arange(32)
    phi = np.pi * (3 - np.sqrt(5)) * i
    z = 1 - (2 * i + 1) / len(i)
    r = np.sqrt(1 - z*z)
    directions = np.vstack((np.column_stack((r*np.cos(phi), r*np.sin(phi), z)), np.eye(3), -np.eye(3)))
    for name in ('base_link', 'gopro'):
        file = assets / f'{name}.stl'
        points = np.unique(trimesh.load_mesh(file).convex_hull.vertices, axis=0)
        original = ConvexHull(points)
        vertices = points[np.unique(np.argmax(points @ directions.T, axis=0))]
        while True:
            convex = ConvexHull(vertices)
            hull = trimesh.Trimesh(vertices=vertices, faces=convex.simplices, process=False)
            hull.fix_normals()
            delta = trimesh.proximity.closest_point_naive(hull, points)[1]
            error, ratio = max(delta), convex.volume / original.volume
            if error < .0009 and ratio > .96:
                break
            if len(vertices) == 64 or np.any(np.all(vertices == points[delta.argmax()], axis=1)):
                raise ValueError(f'{name}: 64 support vertices did not meet the geometric bound ({error*1000:.4f} mm, {ratio:.5f})')
            vertices = np.vstack((vertices, points[delta.argmax()]))
        label = f'# MIT collision derivative: MuJoCo Menagerie umi_gripper/assets/{name}.stl@{REV}\n'
        (D / f'{name}_collision.obj').write_text(label + trimesh.exchange.obj.export_obj(hull, digits=9).rstrip() + '\n')
        print(f'{name}: {len(vertices)} vertices, max shrinkage {error*1000:.4f} mm, volume ratio {ratio:.5f}')


if __name__ == '__main__':
    build(Path(sys.argv[1]))
