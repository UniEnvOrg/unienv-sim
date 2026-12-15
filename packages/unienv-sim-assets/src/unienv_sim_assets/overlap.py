"""Intake-only exclusions for convex collision pieces that intersect at home."""
from dataclasses import replace
from functools import cached_property
from itertools import combinations, product
from types import SimpleNamespace

import numpy as np
from scipy.optimize import linprog
from scipy.spatial import ConvexHull

from unienv_sim.assets._kinematics import matrix
from unienv_sim.assets._resources import replace_ir
from unienv_sim.assets.exporters._mesh import collision_mesh
from unienv_sim.assets.exporters.primitives import collision_groups_exclude, groups_for
from unienv_sim.assets.ir import AssetIR, Plane
from unienv_sim.state.kinematics import link_pose_map


class _Piece:
    def __init__(self, vertices, groups):
        self.vertices = vertices
        self.groups = groups
        self.low = vertices.min(axis=0)
        self.high = vertices.max(axis=0)

    @cached_property
    def planes(self):
        return ConvexHull(self.vertices).equations


def _overlap(a, b, min_radius):
    extent = np.minimum(a.high, b.high) - np.maximum(a.low, b.low)
    if np.any(extent <= 2 * min_radius):
        return False
    # Qhull's normals are unit length. Maximize r for n·center + offset + r <= 0
    # on all faces of both hulls. A free (possibly negative) radius makes a
    # disjoint pair feasible too, so solver failure is never taken as a miss.
    planes = np.vstack((a.planes, b.planes))
    result = linprog([0., 0., 0., -1.], np.c_[planes[:, :3], np.ones(len(planes))], -planes[:, 3],
                     bounds=(None, None), method='highs', options={'primal_feasibility_tolerance': 1e-10})
    if not result.success:
        raise ValueError(f'Cannot measure collider intersection: {result.message}')
    return -result.fun > min_radius


def home_overlap_pairs(ir: AssetIR, *, min_radius: float = 1e-7) -> list[tuple[str, str]]:
    """Return new non-adjacent link exclusions at the default joint coordinates.

    Test the convex hull of each enabled IR collider separately, never the
    convex hull of a whole link. Curved primitives use the exporter tessellation.
    A pair qualifies only if an unfiltered intersection contains a ball of
    radius strictly greater than ``min_radius`` metres. Planes have no volume.
    """
    if not np.isfinite(min_radius) or min_radius < 0:
        raise ValueError('min_radius must be finite and nonnegative')
    filt = ir.collision_filter
    excluded = {tuple(sorted(pair)) for pair in filt.exclude_pairs}
    excluded.update(tuple(sorted((j.parent, j.child))) for j in ir.joints)
    poses = link_pose_map(ir)
    out = SimpleNamespace(ir=ir, fail=lambda code, message, **kw: ValueError(f'{code}: {message}'))
    pieces = {}
    for link in ir.links:
        world = matrix(poses[link.name])
        for geom in link.collisions:
            if isinstance(geom.geometry, Plane):
                continue
            pose = world @ matrix(geom.origin)
            vertices = np.asarray(collision_mesh(out, geom.geometry).vertices) @ pose[:3, :3].T + pose[:3, 3]
            # A rotated planar mesh can span all three world axes but cannot contain a ball.
            if np.linalg.matrix_rank(vertices - vertices[0]) < 3:
                continue
            piece = _Piece(vertices, groups_for(filt, link.name, geom))
            pieces.setdefault(link.name, []).append(piece)
    return [(a, b) for a, b in combinations(sorted(pieces), 2) if (a, b) not in excluded
            and any(not collision_groups_exclude(filt.group_exclusions, x.groups, y.groups)
                    and _overlap(x, y, min_radius) for x, y in product(pieces[a], pieces[b]))]


def apply_home_overlap_filters(ir: AssetIR) -> tuple[AssetIR, list[tuple[str, str]]]:
    """Append home-overlap pairs to the IR and report only the added pairs.

    These exclusions persist throughout the joint range: the filtered parts
    may pass through one another. Record the new pairs in package attribution.
    """
    pairs = home_overlap_pairs(ir)
    if not pairs:
        return ir, pairs
    filt = ir.collision_filter
    return replace_ir(ir, collision_filter=replace(filt, exclude_pairs=filt.exclude_pairs + tuple(pairs))), pairs
