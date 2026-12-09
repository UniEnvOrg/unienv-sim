"""Locked, one-to-one Kit realizations of canonical MJCF convex mesh solids."""
from collections.abc import Mapping
from hashlib import sha256
import json
import re
from types import SimpleNamespace

import numpy as np

from .ir import Mesh

RESOLUTION = 384
BAND = .05
VOLUME_TRIALS = 4
VOLUME_SAMPLES = 1 << 14


def authored_hulls(asset):
    """Return qualified collider IDs and hashes from verified leaf package data."""
    if asset.composition is not None:
        by_part = {}
        for outer, (part, inner) in asset.composition_names.items():
            by_part.setdefault(part, {})[inner] = outer
        out = {}
        for name, part in asset.composition.parts.items():
            for (link, geom), digest in authored_hulls(part).items():
                qualified = by_part[name][link]
                out[qualified, qualified.removesuffix(link) + geom] = digest
        return out
    manifest = asset.manifest
    if manifest is None or 'package.json' not in manifest.hashes:
        return {}
    data = (manifest.path.parent / 'package.json').read_bytes()
    if sha256(data).hexdigest() != manifest.hashes['package.json'].lower():
        raise ValueError('Kit SDF: locked package.json changed after load')
    rows = json.loads(data).get('attribution', {}).get('kit_sdf')
    if rows is None:
        return {}
    if (not isinstance(rows, Mapping) or not rows or len(rows) > 32
            or any(not isinstance(digest, str) or not re.fullmatch(r'[0-9a-f]{64}', digest)
                   for digest in rows.values())):
        raise ValueError('Kit SDF: expected a bounded map of collider identities to hull SHA-256 digests')
    if asset.ir.provenance is None or asset.ir.provenance.source_format != 'mjcf':
        raise ValueError('Kit SDF: the canonical leaf must be a pinned MJCF source')
    from ._soft_equality_probe import _verify_leaf

    _verify_leaf(asset, asset._canonical_path)
    known = {f'{link.name}/{geom.name}': (link.name, geom.name)
             for link in asset.ir.links for geom in link.collisions}
    if rows.keys() - known.keys():
        raise ValueError(f'Kit SDF: unknown canonical colliders {sorted(rows.keys() - known.keys())}')
    return {known[key]: digest for key, digest in rows.items()}


def hull_triangles(points):
    """Outward triangles, canonical order, in the exact float32 USD transport."""
    from scipy.spatial import ConvexHull

    points = np.asarray(points, dtype='<f4')
    if points.ndim != 2 or points.shape[1] != 3 or len(points) > 250_000 or not np.isfinite(points).all():
        raise ValueError('Kit SDF: invalid or oversized hull input')
    points = np.unique(np.where(points == 0, np.float32(0), points), axis=0)
    outer = ConvexHull(points)
    points = points[np.sort(outer.vertices)]
    hull = ConvexHull(points)
    faces = hull.simplices.copy()
    u, v, w = points[faces].transpose(1, 0, 2).astype(float)
    flip = (np.cross(v - u, w - u) * hull.equations[:, :3]).sum(axis=1) < 0
    faces[flip] = faces[flip, ::-1]
    return points, _sorted_faces(faces)


def _sorted_faces(faces):
    faces = np.asarray(faces, dtype='<i4')
    faces = np.take_along_axis(faces, (faces.argmin(axis=1)[:, None] + np.arange(3)) % 3, axis=1)
    return faces[np.lexsort(faces.T[::-1])]


def triangle_hash(points, faces):
    """Hash the actual oriented triangle soup, not just its convex envelope."""
    points, faces = np.asarray(points, dtype='<f4'), np.asarray(faces, dtype='<i4')
    return sha256(b'UniEnv Kit SDF triangles v1\0' + len(points).to_bytes(4, 'little')
                  + points.tobytes() + _sorted_faces(faces).tobytes()).hexdigest()


def canonical_hull(ir, geom):
    from .loaded_parity import _cloud

    if not isinstance(geom.geometry, Mesh) or geom.mesh_approximation != 'convex_hull':
        raise ValueError('Kit SDF: only a canonical MJCF convex mesh can be realized')
    out = SimpleNamespace(ir=ir, backend='mujoco', fail=lambda code, detail, **_: ValueError(f'{code}: {detail}'))
    return hull_triangles(_cloud(geom.geometry, out))


def cap_hull_locks(ir):
    """Build the Kit SDF lock map for canonical convex meshes over the GPU cap.

    Count convex polygons, not tessellation triangles. Selection never depends
    on the cooked output, audit tolerances, or a live simulator.
    """
    from scipy.spatial import ConvexHull

    from .loaded_parity import _convex_polygon_count

    locks = {}
    for link in ir.links:
        for geom in link.collisions:
            if not isinstance(geom.geometry, Mesh) or geom.mesh_approximation != 'convex_hull':
                continue
            points, faces = canonical_hull(ir, geom)
            if len(points) > 64 or (len(faces) > 64 and _convex_polygon_count(ConvexHull(points)) > 64):
                locks[f'{link.name}/{geom.name}'] = triangle_hash(points, faces)
    return dict(sorted(locks.items()))


def bounded_witness(row, digest, distance, volume):
    """Recompute the witness decision from native numeric samples, never its status label."""
    if not isinstance(row, Mapping) or row.get('triangles_sha256') != digest or type(row.get('resolution')) is not int:
        return False

    def finite(values):
        return all(type(v) in (float, int) and np.isfinite(v) for v in values)

    signed = [row.get(key) for key in ('max_surface_residual_m', 'max_sampled_distance_error_m',
                                        'inside_median_m', 'outside_median_m', 'band')]
    volume_errors = row.get('paired_volume_error_fractions')
    return (row['resolution'] == RESOLUTION and finite(signed) and abs(signed[-1] - BAND) <= 1e-8
            and all(0 <= value <= distance for value in signed[:2]) and signed[2] < 0 < signed[3]
            and type(row.get('surface_samples')) is int and row['surface_samples'] >= 16
            and type(row.get('distance_samples')) is int and row['distance_samples'] == 48
            and type(row.get('volume_samples_per_trial')) is int and row['volume_samples_per_trial'] == VOLUME_SAMPLES
            and isinstance(volume_errors, list)
            and len(volume_errors) == VOLUME_TRIALS and finite(volume_errors)
            and all(abs(error) <= volume for error in volume_errors))
