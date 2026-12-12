"""Deterministic thin-shell mass estimates for the MolmoSpaces THOR pilot."""
import numpy as np

from unienv_sim.assets import TriangleMesh
from unienv_sim.assets.importers.primitives import rotation


def _triangles(link):
    triangles, seen = [], set()
    for visual in link.visuals:
        mesh = visual.geometry
        if not isinstance(mesh, TriangleMesh):
            raise ValueError(f'{link.name}: expected triangulated source visuals')
        points = np.asarray(mesh.vertices) @ rotation(visual.origin.quat).T + visual.origin.position
        for tri in points[np.asarray(mesh.faces)]:
            # Count coincident opposite-facing copies only once, e.g. thin
            # visual panels exported twice with opposite winding.
            key = tuple(sorted(map(tuple, np.round(tri, 9))))
            if key not in seen:
                triangles.append(tri)
                seen.add(key)
    return np.asarray(triangles)


def shell_integrals(triangles):
    """Return area, area centroid, and inertia per kg about that centroid."""
    vertices = np.asarray(triangles, dtype=float)
    if vertices.ndim != 3 or vertices.shape[1:] != (3, 3) or not np.isfinite(vertices).all():
        raise ValueError('Expected finite triangles with shape (N, 3, 3)')
    edges = vertices[:, 1:] - vertices[:, :1]
    weights = .5 * np.linalg.norm(np.cross(edges[:, 0], edges[:, 1]), axis=1)
    area = weights.sum()
    if area <= 0.:
        raise ValueError('The surface must have positive area')
    weights /= area
    centroid = weights @ vertices.mean(axis=1)
    v = vertices - centroid
    sums = v.sum(axis=1)
    # For uniform area on a triangle, the diagonal barycentric second
    # moments are 1/6 and off-diagonal moments 1/12.
    second = (np.einsum('t,tvi,tvj->ij', weights, v, v) + np.einsum('t,ti,tj->ij', weights, sums, sums)) / 12
    return area, centroid, np.trace(second) * np.eye(3) - second


def estimate(ir, total_mass):
    """Allocate a cited assembly mass by unique visual triangle area, not volume."""
    if not np.isfinite(total_mass) or total_mass <= 0.:
        raise ValueError('Estimated assembly mass must be finite and positive')
    parts = {link.name: shell_integrals(_triangles(link)) for link in ir.links if link.visuals}
    area = sum(row[0] for row in parts.values())
    if not area:
        raise ValueError('The asset has no usable visual shell')
    return {name: (surface, mass, center, inertia * mass)
            for name, (surface, center, inertia) in parts.items() if (mass := total_mass * surface / area) > 0.}
