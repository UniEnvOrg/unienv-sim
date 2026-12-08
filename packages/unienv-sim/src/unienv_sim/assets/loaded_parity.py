"""Audit an assembled simulator world against its canonical asset, not a re-imported file."""
from collections import Counter
from dataclasses import asdict, dataclass
from itertools import combinations
from types import SimpleNamespace

import numpy as np

from ..state import fields as f
from ..state.kinematics import body_poses_from_joints, compose_pose
from ..state.layout import joint_reference_position, joint_slices, quaternion_slices
from ._loaded_model import (array, contact_evidence, link_poses, neutralize_unprobed_drives, snapshot,
                            stepped_contact_evidence)
from .importers.primitives import rotation
from .ir import Plane


@dataclass(frozen=True)
class ParityTolerances:
    position_m: float = 1e-5
    rotation_rad: float = 1e-5
    mass_kg: float = 1e-7
    inertia_kg_m2: float = 1e-8
    static_rtol: float = 1e-4
    limits: float = 1e-5
    hull_volume_rtol: float = .05
    hull_distance_m: float = .001
    response_rtol: float = .30
    response_velocity: float = .002
    silhouette_error: float = .12


class Audit:
    def __init__(self, backend, ir, tolerances):
        self.backend, self.ir, self.tol = backend, ir, tolerances
        self.items, self.counts, self.evidence = [], Counter(), {}
        self.missing_coverage = False
        self.source = {x.name: asdict(x.source) for x in (*ir.links, *ir.joints, *ir.frames, *ir.actuators)
                       if x.source is not None}

    def item(self, check, subject, status, *, detail=None, expected=None, actual=None, tolerance=None, category=None,
             cause=None, decision=None, explanation=None, limitation=None):
        if limitation is not None and status != 'unavailable':
            raise ValueError('Documented observation limits apply only to unavailable observations')
        self.missing_coverage |= status == 'unavailable' and limitation is None
        self.counts[check, status] += 1
        if status != 'passed':
            # A failed comparison has not established a fallback. Reserve the
            # approximated rung for a measured, independently explained result.
            default_category = 'approximated' if status == 'approximated' else 'refused'
            row = dict(check=check, subject=subject, status=status, cause=cause or
                       ('unexplained' if status in ('failed', 'unavailable') else 'not_applicable'),
                       category=category or default_category, detail=detail, expected=expected, actual=actual,
                       tolerance=tolerance, source=self.source.get(subject))
            if limitation is not None:
                row.update(coverage='documented_limitation', limitation=limitation)
            if decision is not None:
                row['decision'] = decision.to_metadata()
            if explanation is not None:
                row['explanation'] = explanation
            self.items.append(row)

    def compare(self, check, subject, expected, actual, *, atol=0., rtol=0., detail=None, category=None, cause=None):
        if expected is None or actual is None or (isinstance(expected, str) or isinstance(actual, str)):
            close = expected == actual
        else:
            a, b = np.asarray(expected), np.asarray(actual)
            close = a.shape == b.shape and np.isfinite(a).all() and np.isfinite(b).all() and np.allclose(a, b, atol=atol, rtol=rtol)
        self.item(check, subject, 'passed' if close else 'failed', detail=detail, expected=expected, actual=actual,
                  tolerance={'absolute': atol, 'relative': rtol}, category=category, cause=cause)

    def result(self):
        summary = {name: {status: n for (check, status), n in self.counts.items() if check == name}
                   for name in sorted({check for check, _ in self.counts})}
        return {'backend': self.backend, 'asset': self.ir.name,
                'status': 'failed' if any(status == 'failed' for _, status in self.counts) else
                          'incomplete' if self.missing_coverage else
                          'passed_with_documented_gaps' if any('limitation' in i for i in self.items) else
                          'passed_with_approximation' if any(i['status'] == 'approximated' for i in self.items) else 'passed',
                'tolerances': asdict(self.tol), 'checks': summary, 'items': self.items, 'evidence': self.evidence}


def _host_state(world, entity):
    return {key: array(value).copy() for key, value in world.state()[entity].items()}


def _configs(ir, n, seed):
    rng = np.random.default_rng(seed)
    slices = {name: slice(q, q+nq) for name, (q,nq,_,_) in joint_slices(ir).items()}
    center = np.concatenate([joint_reference_position(j) for j in ir.movable_joints]) if slices else np.empty(0)
    for sample in range(n):
        q = center.copy()
        for j in ir.movable_joints:
            s = slices[j.name]
            if s.stop - s.start == 1:
                if j.limits:
                    lo, hi = j.limits.lower, j.limits.upper
                    q[s] = rng.uniform(lo, hi) if sample else np.clip(q[s], lo, hi)
                elif sample:
                    q[s] += rng.uniform(-1, 1) if j.type != 'prismatic' else rng.uniform(-.1, .1)
            elif sample and j.type in ('floating', 'spherical'):
                quat = rng.normal(size=4); quat /= np.linalg.norm(quat)
                q[s.stop-4:s.stop] = quat
                if j.type == 'floating':
                    q[s.start:s.start+3] = rng.uniform(-.1, .1, 3)
            elif sample:
                q[s] = rng.uniform(-.1, .1, s.stop-s.start)
        for _ in range(len(ir.couplings)):
            for c in ir.couplings:
                if c.follower in slices and (c.leader is None or c.leader in slices):
                    q[slices[c.follower]] = c.offset + (0 if c.leader is None else c.multiplier*q[slices[c.leader]])
        yield q[None]


def _angle(a, b):
    a, b = a / np.linalg.norm(a), b / np.linalg.norm(b)
    return 4 * np.arctan2(min(np.linalg.norm(a-b), np.linalg.norm(a+b)), max(np.linalg.norm(a-b), np.linalg.norm(a+b)))


def _align_quaternion_signs(expected, observed, slices):
    """Compare packed position coordinates in the closest quaternion hemisphere."""
    if observed.shape != expected.shape:
        return observed
    aligned = observed.copy()
    for part in slices:
        if expected[part] @ aligned[part] < 0.:
            aligned[part] *= -1
    return aligned


def _kinematics(a, world, entity, state, samples, seed, observe, model):
    sites = model.get('sites')
    ir = a.ir
    orientations = tuple(quaternion_slices(ir))
    for n, config in enumerate(_configs(ir, samples, seed)):
        if config.size:
            world.write_state({entity: {f.JOINT_POS: config}})
        actual = _host_state(world, entity)
        poses = actual.get(f.BODY_POSE)
        if poses is None:
            poses = observe()
            if poses is None:
                welded = model.get('unavailable_cause', {}).get('inertia') == 'native_welded_ownership'
                a.item('kinematics', entity, 'unavailable',
                       cause='native_welded_ownership' if welded else 'native_observation_unavailable',
                       detail=('fixed assembly is welded to the scene; no native per-link poses' if welded
                               else 'backend does not expose loaded link poses'))
                return
            poses = np.asarray(poses)
        q = actual.get(f.JOINT_POS, config)
        expected = body_poses_from_joints(ir, state[f.ROOT_POSE], config)
        if config.size:
            want, measured = config[0], q[0]
            aligned = _align_quaternion_signs(want, measured, orientations) if orientations else measured
            a.compare('joint_state', str(n), want.tolist(), aligned.tolist(), atol=a.tol.limits,
                      detail='equivalent quaternion signs are aligned before comparison' if orientations else None)
        links = {link.name: i for i, link in enumerate(ir.links)}
        rows = [(name, expected[:, i], poses[:, i]) for name, i in links.items()]
        for fr in ir.frames:
            local = np.asarray((*fr.origin.position, *fr.origin.quat))
            i = links[fr.link]
            if sites is not None:
                site = sites.get(fr.name)
                if site is None or site['link'] not in links:
                    a.item('kinematics.frame', fr.name, 'failed', detail='authored name has no native site on a bound link')
                    continue
                actual_local = np.asarray((*site['position'], *site['quaternion']))
                actual_link = links[site['link']]
            else:
                # Some backends expose attachments only as IR offsets. In
                # that case verify their composition with native link poses.
                actual_local, actual_link = local, i
            rows.append((fr.name, compose_pose(expected[:, i], local), compose_pose(poses[:, actual_link], actual_local)))
        for name, want, got in rows:
            a.compare('kinematics.position', name, 0., float(np.linalg.norm(want[0,:3]-got[0,:3])),
                      atol=a.tol.position_m, detail=f'configuration {n}; metres')
            a.compare('kinematics.orientation', name, 0., float(_angle(want[0,3:], got[0,3:])),
                      atol=a.tol.rotation_rad, detail=f'configuration {n}; radians')


def _newton_inertia_approximation(model, link, reference, native):
    """Match the observed tensor to documented Newton 1.6.1 import rules."""
    if (model.get('newton_version') != '1.6.1' or native.shape != reference.shape or not np.isfinite(native).all()
            or not np.isfinite(reference).all()):
        return None
    lo, _, hi = np.linalg.eigvalsh(reference)
    threshold = max(1e-6 * hi, 1e-10)
    if lo > 0. and lo < threshold:
        corrected = reference + np.eye(3) * (threshold - lo + 1e-6)
        if np.allclose(native, corrected, atol=3e-12, rtol=1e-5):
            return ('native_inertia_regularization',
                    'Newton adds (max(1e-6 Imax, 1e-10) - Imin + 1e-6) to each principal moment',
                    {'prediction': corrected.tolist(), 'residual': (native - corrected).tolist(),
                     'canonical_residual': (native - reference).tolist(),
                     'tolerance': {'absolute': 3e-12, 'relative': 1e-5}})
    return None


def _unspecified_usd_inertia(model, link, reference, native):
    # USD MassAPI defines zero diagonal inertia as unspecified. On a fixed
    # root a new tensor is observable, but no trajectory can validate it.
    if (model.get('usd_mass_api') and not reference.any() and link.name in model.get('fixed_links', ())
            and link.inertial.mass > 0. and link.collisions and native.shape == reference.shape
            and np.isfinite(native).all() and np.allclose(native, native.T, atol=1e-12, rtol=0.)
            and np.linalg.eigvalsh(native)[0] > 0.):
        return ('native_zero_inertia_unspecified',
                'USD MassAPI treats zero diagonal inertia as unspecified on a world-fixed link',
                {'canonical_residual': (native - reference).tolist(), 'prediction': None})
    return None


def _static(a, model):
    for feature, why in model.get('unavailable', {}).items():
        limitation = model.get('documented_unavailable', {}).get(feature)
        cause = ('upstream_observation_unavailable' if limitation else
                 model.get('unavailable_cause', {}).get(feature, 'native_observation_unavailable'))
        a.item(feature, a.ir.name, 'unavailable', detail=why, cause=cause, limitation=limitation)
    for link in a.ir.links:
        if link.inertial is None or 'inertia' in model.get('unavailable', {}) or 'model' in model.get('unavailable', {}):
            continue
        if link.name in model.get('static_links', ()):
            a.item('inertia', link.name, 'skipped', cause='not_applicable', detail='static scenery has no dynamic mass tensor')
            continue
        observed = model.get('bodies', {}).get(link.name)
        if observed is None:
            a.item('inertia', link.name, 'failed', detail='link missing from native mass mapping')
            continue
        i = link.inertial
        a.compare('inertia.mass', link.name, i.mass, observed['mass'], atol=a.tol.mass_kg, rtol=a.tol.static_rtol)
        a.compare('inertia.com', link.name, i.com, observed['com'], atol=a.tol.position_m, rtol=a.tol.static_rtol)
        x,y,z,xy,xz,yz = i.inertia
        reference = np.asarray([[x,xy,xz],[xy,y,yz],[xz,yz,z]])
        # Diagonalizing and rotating a float32 tensor can mix large principal
        # moments into nominally tiny cross-terms. Bound that roundoff by
        # eight ulps *of the principal scale*, not of the tiny matrix entry.
        precision = 8 * np.finfo(np.float32).eps * np.linalg.norm(reference, ord=2) if model.get('float32_inertia') else 0.
        atol, rtol = max(a.tol.inertia_kg_m2, precision), a.tol.static_rtol
        native = np.asarray(observed['tensor'])
        explanation = None
        if native.shape == reference.shape and not np.allclose(reference, native, atol=atol, rtol=rtol):
            explanation = (_unspecified_usd_inertia(model, link, reference, native)
                           or _newton_inertia_approximation(model, link, reference, native))
        if explanation is None:
            a.compare('inertia.tensor', link.name, reference.tolist(), observed['tensor'],
                      atol=atol, rtol=rtol, detail='tensor about COM in the link frame')
        else:
            cause, detail, evidence = explanation
            a.item('inertia.tensor', link.name, 'approximated' if evidence['prediction'] is not None else 'unavailable',
                   cause=cause, detail=detail, explanation=evidence,
                   expected=reference.tolist(), actual=observed['tensor'], tolerance={'absolute': atol, 'relative': rtol})
    for j in a.ir.movable_joints:
        if j.type not in ('revolute','continuous','prismatic'):
            continue
        if j.name not in model.get('joints', {}):
            if 'joint_limits' not in model.get('unavailable', {}) and 'model' not in model.get('unavailable', {}):
                a.item('joint_limits', j.name, 'unavailable', cause='native_observation_unavailable',
                       detail='no native scalar limit observation')
            continue
        for s, want, got in zip(('lower','upper'), (j.limits.lower,j.limits.upper) if j.limits else (None,None), model['joints'][j.name]):
            a.compare(f'joint_limits.{s}', j.name, want, got, atol=a.tol.limits)


def _cloud(shape, out):
    from .exporters._mesh import collision_mesh

    from ._resources import resolve
    from .ir import Mesh

    # MuJoCo's OBJ cooker includes position records that are not referenced by
    # any triangle; trimesh's OBJ loader drops them. For MJCF-origin colliders
    # compare the same authored point cloud, without changing portable meshes.
    ir = getattr(out, 'ir', None)
    if (isinstance(shape, Mesh) and ir is not None and ir.provenance is not None
            and ir.provenance.source_format == 'mjcf' and getattr(out, 'backend', None) in {'mujoco', 'mjwarp', 'mjx'}):
        path = resolve(out.ir, shape.path)
        if path.suffix.lower() == '.obj':
            with path.open(encoding='utf-8', errors='replace') as stream:
                rows = [line.split()[1:4] for line in stream if line.lstrip().startswith(('v ', 'v\t'))]
            if rows:
                vertices = np.asarray(rows, dtype=float)
                ref = shape.reference
                return ((vertices - ref.position) @ rotation(ref.quat)) * shape.scale
    return np.asarray(collision_mesh(out, shape).vertices)


def _pose_cloud(vertices, p, q):
    return np.asarray(vertices) @ rotation(q).T + p


def _native_cloud(r):
    from .ir import Box, Capsule, Cylinder, Ellipsoid, Sphere
    v = r.get('hull')
    if v is None:
        size = r['size']
        kind = r['type']
        constructors = {'box': lambda: Box(tuple(np.asarray(size[:3])*2)), 'sphere': lambda: Sphere(size[0]),
                        'capsule': lambda: Capsule(size[0], size[1]*2), 'cylinder': lambda: Cylinder(size[0], size[1]*2),
                        'ellipsoid': lambda: Ellipsoid(tuple(size[:3]))}
        if kind not in constructors:
            return None
        v = _cloud(constructors[kind](), SimpleNamespace(memo={}))
    return _pose_cloud(v, r['position'], r['quaternion'])


def _signed_hull_distance(points, vertices, hull):
    """Euclidean signed distance to a convex hull, positive outside."""
    from trimesh import Trimesh
    from trimesh.proximity import closest_point, closest_point_naive

    equations = hull.equations
    signed = np.full(len(points), -np.inf)
    # An imported CAD hull can have millions of facets. Bound the dense
    # point × plane product, and the candidate triangle working set below.
    plane_batch = max(1, 262_144 // max(1, len(points)))
    for offset in range(0, len(equations), plane_batch):
        planes = equations[offset:offset + plane_batch]
        distance = points @ planes[:, :3].T
        distance += planes[:, 3]
        np.maximum(signed, np.max(distance, axis=1), out=signed)
    outside = np.flatnonzero(signed > 1e-10)
    if len(outside):
        mesh = Trimesh(vertices=vertices, faces=hull.simplices, process=False)
        batch = max(1, min(32, 100_000 // len(hull.simplices)))
        proximity = closest_point
        for offset in range(0, len(outside), batch):
            subset = outside[offset:offset + batch]
            try:
                signed[subset] = proximity(mesh, points[subset])[1]
            except ImportError:
                proximity = closest_point_naive
                signed[subset] = proximity(mesh, points[subset])[1]
    return signed


def _hull_distance(u, v, h1, h2, seed):
    rng = np.random.default_rng(seed)
    pts = rng.uniform(np.minimum(u.min(0), v.min(0)), np.maximum(u.max(0), v.max(0)), (48, 3))
    extra = [cloud[h.vertices[rng.choice(len(h.vertices), min(48, len(h.vertices)), replace=False)]]
             for cloud, h in ((u, h1), (v, h2))]
    pts = np.concatenate((pts, *extra))
    distances = [_signed_hull_distance(pts, cloud, h) for cloud, h in ((u, h1), (v, h2))]
    return float(np.max(np.abs(distances[0] - distances[1])))


def collision_hull_metrics(expected, actual, before, after):
    """Build-time hull evidence for a link's original and replacement colliders."""
    def cloud(ir, geoms):
        out = SimpleNamespace(ir=ir, memo={}, fail=lambda code, message, **_: ValueError(f"{code}: {message}"))
        return np.concatenate([_pose_cloud(_cloud(g.geometry, out), g.origin.position, g.origin.quat) for g in geoms])

    metrics = {"canonical_count": len(before), "variant_count": len(after)}
    if not before or not after or any(isinstance(g.geometry, Plane) for g in (*before, *after)):
        return {**metrics, "unavailable": "an empty collider set or plane has no solid hull"}
    try:
        from scipy.spatial import ConvexHull, QhullError
    except ImportError:
        return {**metrics, "unavailable": "install unienv-sim[mesh] for solid hull metrics"}
    try:
        u, v = cloud(expected, before), cloud(actual, after)
        h1, h2 = ConvexHull(u), ConvexHull(v)
        multi = len(before) > 1 or len(after) > 1
        distance = None if multi else _hull_distance(u, v, h1, h2, 0)
    except (QhullError, ValueError, OSError, ImportError) as exc:
        return {**metrics, "unavailable": str(exc)}
    if multi:
        return {**metrics, "canonical_envelope_volume_m3": float(h1.volume), "variant_envelope_volume_m3": float(h2.volume),
                "unavailable": "piecewise distance unmeasured; volumes are convex envelopes, not collider-set volumes"}
    return {**metrics, "canonical_hull_volume_m3": float(h1.volume), "variant_hull_volume_m3": float(h2.volume),
            "max_sampled_signed_distance_difference_m": distance}


def _convex_polygon_count(hull):
    """Count support planes, not the triangles returned by Qhull."""
    points = hull.points[hull.vertices]
    normals = hull.equations[:, :3]
    extent = np.linalg.norm(np.ptp(points, axis=0))
    offsets = (hull.equations[:, 3] + normals @ points.mean(axis=0)) / extent
    # Merge adjacent coplanar triangles with a conservative angular/offset
    # threshold. Counting tessellation triangles would misclassify a box.
    roots = list(range(len(normals)))

    def root(i):
        while roots[i] != i:
            roots[i] = roots[roots[i]]
            i = roots[i]
        return i

    for i, row in enumerate(hull.neighbors):
        for j in row:
            if j > i and np.linalg.norm(normals[i] - normals[j]) <= 1e-4 and abs(offsets[i] - offsets[j]) <= 1e-5:
                roots[root(j)] = root(i)
    return len({root(i) for i in range(len(roots))})


def _physx_hull_cap(canonical, loaded):
    n, m = len(canonical.vertices), len(loaded.vertices)
    if not 4 <= m < n or m > 64:
        return None
    if 2 * n - 4 <= 64:  # Euler's upper bound rules out both caps.
        return None
    faces = _convex_polygon_count(canonical)
    if n <= 64 and faces <= 64:
        return None
    cooked_faces = _convex_polygon_count(loaded)
    if cooked_faces > 64:
        return None
    return {'ledger': 'docs/backends/upstream/isaaclab.yaml:asset_parity.physx_convex_cooking',
            'canonical_vertices': n, 'cooked_vertices': m,
            'canonical_polygons': faces, 'cooked_polygons': cooked_faces,
            'gpu_vertex_cap': 64, 'gpu_polygon_cap': 64}


def _physx_thin_hull(canonical, loaded):
    # Separate the thin-hull cooker fallback from vertex/polygon reduction.
    # Compare the projections in the *same* plane and normal, so a small
    # ordinary hull or a different/misplaced collider cannot qualify on volume.
    before, after = (h.points[h.vertices] for h in (canonical, loaded))
    if len(before) > 64 or _convex_polygon_count(canonical) > 64 or len(after) > 64:
        return None
    _, _, axes = np.linalg.svd(before - before.mean(axis=0), full_matrices=False)
    p, q = before @ axes.T, after @ axes.T
    size, cooked = np.ptp(p, axis=0), np.ptp(q, axis=0)
    offset = ((q.max(axis=0) + q.min(axis=0)) - (p.max(axis=0) + p.min(axis=0))) * .5
    # The witnessed cooker increases the minor extent by around 0.7 mm.
    # This also covers sub-millimetre splinters, but not ordinary hulls
    # reduced by general cooking tolerances or solids with shifted centers.
    growth = cooked[2] - size[2]
    if not (0. < size[2] <= .0004 and max(size[:2]) >= 100. * size[2]
            and .0005 <= growth <= .0009 and cooked[2] >= 2. * size[2]
            and abs(offset[2]) <= cooked[2] * .5
            and np.all((cooked[:2] >= size[:2] * .75) & (cooked[:2] <= size[:2] + .001))
            and np.all(np.abs(offset[:2]) <= size[:2] * .25 + .00025) and loaded.volume >= 2. * canonical.volume):
        return None
    return {'ledger': 'docs/backends/upstream/isaaclab.yaml:asset_parity.physx_thin_convex_cooking',
            'canonical_vertices': len(before), 'cooked_vertices': len(after), 'normal': axes[2].tolist(),
            'canonical_extents_m': size.tolist(), 'cooked_extents_m': cooked.tolist(),
            'bounds_center_offset_m': offset.tolist()}


def _physx_cooking_loss(source_geom, shape, canonical, loaded):
    from .ir import Mesh

    if (not isinstance(source_geom.geometry, Mesh) or source_geom.mesh_approximation in ('mesh', 'convex_decomposition')
            or shape['type'] != 'convex_mesh' or 'canonical_slot' not in shape):
        return None
    if evidence := _physx_hull_cap(canonical, loaded):
        cause = 'physx_gpu_hull_cap'
        detail = 'GPU convex cooking reduced a hull whose vertex or polygon count exceeds the cap'
    elif evidence := _physx_thin_hull(canonical, loaded):
        cause = 'physx_degenerate_hull_inflation'
        detail = 'GPU convex cooking thickened a near-planar collider whose counts are below the GPU cap'
    else:
        return None
    return cause, detail, dict(evidence, native_shape=shape.get('shape_path'))


def _collisions(a, model, seed):
    from scipy.spatial import ConvexHull, QhullError
    from scipy.optimize import linear_sum_assignment

    if pairs := model.get('explicit_pairs'):
        a.evidence['native_explicit_contact_pairs'] = pairs
        native_source = a.evidence.get('asset_selection', {}).get(f'{a.backend}:physics', {})
        canonical = a.ir.provenance
        source = native_source.get('source') or {}
        same_mjcf = (native_source.get('native') and canonical is not None and canonical.source_format == 'mjcf'
                     and canonical.source_hash == source.get('source_hash'))
        a.item('collision_filter.explicit_pairs', a.ir.name, 'unavailable' if same_mjcf else 'failed', actual=pairs,
               cause='canonical_representation_gap' if same_mjcf else None,
               detail='native explicit pairs separate from mask graph; the canonical IR cannot express per-pair contact overrides')
    if 'welded_geom_count' in model:
        a.compare('collision_geometry.assembly_count', a.ir.name,
                  sum(len(link.collisions) for link in a.ir.links), model['welded_geom_count'])
    if 'geoms' not in model:
        return
    out = SimpleNamespace(ir=a.ir, backend=a.backend, memo={}, fail=lambda code, message, **_: ValueError(f'{code}: {message}'))
    for link in a.ir.links:
        native = model['geoms'].get(link.name, [])
        expected = link.collisions
        a.compare('collision_geometry.count', link.name, len(expected), len(native))
        if not native or not expected:
            continue
        if max(len(native), len(expected)) > 256:
            a.item('collision_geometry', link.name, 'unavailable', cause='oracle_geometry_budget',
                   detail='too many shapes for unambiguous correspondence')
            continue
        want = [_pose_cloud(_cloud(g.geometry, out), g.origin.position, g.origin.quat)
                if not isinstance(g.geometry, Plane) else None for g in expected]
        # Reuse decoded meshes within a link, then release them. The hull
        # probes below retain only positions, not scene meshes and materials.
        if hasattr(out, 'meshes'):
            out.meshes.clear()
        got = [_native_cloud(r) if r['type'] != 'plane' else None for r in native]
        def center_distance(u, v):
            if u is None or v is None:
                return 0. if u is None and v is None else 1e9
            return np.linalg.norm((u.min(0)+u.max(0))-(v.min(0)+v.max(0))) + np.linalg.norm(np.ptp(u, axis=0)-np.ptp(v, axis=0))
        # Match any unavailable native representation by its original geom
        # identity before assigning other hulls geometrically. Otherwise an
        # omitted shape can steal the correspondence of a measurable one.
        canonical_slots = {g['canonical_slot']: j for j, g in enumerate(native) if 'canonical_slot' in g}
        decided = [(i, canonical_slots[i]) for i in range(len(expected)) if i in canonical_slots]
        used_i, used_j = ({i for i, _ in decided}, {j for _, j in decided})
        unmatched_i = [i for i in range(len(want)) if i not in used_i]
        unmatched_j = [j for j in range(len(got)) if j not in used_j]
        if unmatched_i and unmatched_j:
            decided.extend((unmatched_i[i], unmatched_j[j]) for i, j in zip(*linear_sum_assignment(
                [[center_distance(want[i], got[j]) for j in unmatched_j] for i in unmatched_i])))
        for i,j in decided:
            u,v = want[i],got[j]
            subject = f'{link.name}/{expected[i].name}'
            limitation = native[j].get('observation_limit')
            if limitation:
                a.item('collision_geometry', subject, 'unavailable', cause='upstream_observation_unavailable',
                       detail='RepX contains this shape and its filter data but no solver geometry',
                       limitation=f'docs/backends/upstream/isaaclab.yaml:{limitation}')
                continue
            if isinstance(expected[i].geometry, Plane):
                a.compare('collision_geometry.plane', subject, 'plane', native[j]['type'])
                if native[j]['type'] == 'plane':
                    a.compare('collision_geometry.plane_origin', subject, expected[i].origin.position, native[j]['position'], atol=a.tol.position_m)
                    a.compare('collision_geometry.plane_normal', subject, rotation(expected[i].origin.quat)[:,2].tolist(),
                              rotation(native[j]['quaternion'])[:,2].tolist(), atol=a.tol.rotation_rad)
                continue
            if v is None:
                a.item('collision_geometry', subject, 'unavailable', cause='native_observation_unavailable',
                       detail='native shape has no hull observation')
                continue
            try:
                h1,h2 = ConvexHull(u),ConvexHull(v)
            except QhullError:
                a.item('collision_geometry', subject, 'unavailable', cause='oracle_degenerate_hull',
                       detail='degenerate hull has no signed solid distance')
                continue
            # Keep the volume and signed-distance gates even for documented
            # approximations. The result retains the actual out-of-gate metric.
            distance = _hull_distance(u, v, h1, h2, seed)
            volume_gate = 1e-10 + a.tol.hull_volume_rtol * h1.volume
            metrics = (('volume', h1.volume, h2.volume, volume_gate, None),
                       ('signed_distance', 0., distance, a.tol.hull_distance_m,
                        '48 uniform probes plus up to 48 vertices from each convex hull'))
            cooking = None
            if (a.backend == 'isaaclab' and model.get('collision_source') == 'PhysX RepX'
                    and (abs(h1.volume - h2.volume) > volume_gate or distance > a.tol.hull_distance_m)):
                cooking = _physx_cooking_loss(expected[i], native[j], h1, h2)
            for metric, target, actual, atol, detail in metrics:
                check = f'collision_geometry.{metric}'
                if cooking and abs(target - actual) > atol:
                    cause, reason, evidence = cooking
                    a.item(check, subject, 'approximated', expected=target, actual=actual,
                           tolerance={'absolute': atol, 'relative': 0.}, cause=cause, detail=reason,
                           explanation=dict(evidence, canonical_volume_m3=h1.volume, cooked_volume_m3=h2.volume,
                                            signed_distance_m=distance, residual=actual-target))
                else:
                    a.compare(check, subject, target, actual, atol=atol, detail=detail)
    if 'filters' not in model:
        return
    rules = a.ir.collision_filter
    excluded = {frozenset(pair) for pair in rules.exclude_pairs}
    parent = {frozenset((j.parent,j.child)) for j in a.ir.joints}
    groups = {frozenset(pair) for pair in rules.group_exclusions}
    by_name = {link.name:link for link in a.ir.links}
    native = {frozenset((u,v)): value for u,v,value in model['filters']}
    def names(link, geom):
        return set(geom.groups) | {g for g,members in rules.groups.items() if link in members or f'{link}/{geom.name}' in members}
    for u,v in combinations([l.name for l in a.ir.links if l.collisions],2):
        pair = frozenset((u,v))
        eligible = pair not in excluded and (rules.parent_child_collisions or pair not in parent) and any(
            not any(frozenset((x,y)) in groups for x in names(u,c) for y in names(v,d))
            for c in by_name[u].collisions for d in by_name[v].collisions)
        a.compare('collision_filter', f'{u}/{v}', eligible, native.get(pair, False), detail='at least one cross-link collider pair eligible')


def _inertial_matrix(ir, q, root):
    """Independent canonical M(q) via geometric Jacobians, for scalar joints only."""
    center = body_poses_from_joints(ir, root, q)[0]
    shapes = len(ir.links),3,q.shape[1]
    linear, angular = np.zeros(shapes), np.zeros(shapes)
    step = 1e-5
    for col in range(q.shape[1]):
        offset = np.zeros_like(q); offset[0,col] = step
        minus, plus = [body_poses_from_joints(ir, root, s)[0] for s in (q-offset,q+offset)]
        for row, link in enumerate(ir.links):
            if not link.inertial:
                continue
            ra,rb = rotation(minus[row,3:]),rotation(plus[row,3:])
            delta = (rb-ra) @ rotation(center[row,3:]).T/(2*step)
            angular[row,:,col] = (delta[2,1],delta[0,2],delta[1,0])
            linear[row,:,col] = (plus[row,:3]-minus[row,:3]+(rb-ra)@link.inertial.com)/(2*step)
    matrix = np.diag(np.asarray([j.armature for j in ir.movable_joints], dtype=float))
    for row,l in enumerate(ir.links):
        if l.inertial:
            m = l.inertial.mass
            x,y,z,xy,xz,yz = l.inertial.inertia
            r=rotation(center[row,3:]); t=r@np.array([[x,xy,xz],[xy,y,yz],[xz,yz,z]])@r.T
            matrix += m * linear[row].T@linear[row] + angular[row].T@t@angular[row]
    return matrix


def _impulse_response(effective, projection, impulse, friction, elapsed):
    """Implicit damping with bounded Coulomb friction impulse, in independent DOFs."""
    # Minimize the post-impulse kinetic energy over the friction impulse
    # bounds. Coordinate descent is exact in the decoupled case and avoids
    # treating a below-breakaway input as a change in actuator behavior.
    inverse = np.linalg.solve(effective, projection.T)
    v = np.linalg.solve(effective, impulse)
    bounds = elapsed * np.asarray(friction)
    if not np.any(bounds):
        return projection @ v
    k = np.sum(projection * inverse.T, axis=1)
    p = np.zeros(len(k))
    active = np.flatnonzero((bounds > 0) & (k > 1e-14))
    for _ in range(256):
        change = 0.
        for j in active:
            updated = np.clip(p[j] - (projection[j] @ v) / k[j], -bounds[j], bounds[j])
            delta = updated - p[j]
            p[j] = updated
            v += inverse[:, j] * delta
            change = max(change, abs(delta))
        if change < 1e-11:
            break
    return projection @ v


def _regularized_response(rows, mass, damping, friction, projection, *, passive_damping=None):
    """Try the native diagonal-impedance law without borrowing native M or drive gains."""
    if not rows or not rows['jacobian']:
        return None
    jac = np.asarray(rows['jacobian'])
    resistance = np.asarray(rows['resistance'])
    equality = np.asarray([v is None for v in rows['friction_bounds']])
    box = np.asarray([np.inf if v is None else v for v in rows['friction_bounds']])
    if (np.any(resistance <= 0.) or not np.isfinite(resistance).all()
            or not np.allclose(jac[equality] @ projection, 0., atol=1e-7, rtol=0)
            or np.linalg.matrix_rank(jac[equality], tol=1e-7) != mass.shape[0] - projection.shape[1]):
        return None
    # Compare every observed friction row to the canonical DOF and bound.
    # Otherwise a dropped or changed friction setting could explain itself.
    drag_jac = np.eye(len(friction))[friction > 0.]
    if (jac[~equality].shape != drag_jac.shape or not np.allclose(jac[~equality], drag_jac, atol=1e-7, rtol=0)
            or not np.allclose(box[~equality], friction[friction > 0.], atol=1e-9, rtol=1e-7)):
        return None
    if rows.get('integration') == 'explicit':
        integration_damping = 0.
    elif rows.get('integration') == 'passive_damping_implicit':
        if passive_damping is None:
            return None
        integration_damping = np.diag(passive_damping)
    else:
        integration_damping = damping

    def predict(force, dt):
        effective = mass + dt * integration_damping
        constraint_mass = effective if rows.get('implicit_constraint_mass') else mass
        inverse = np.linalg.solve(constraint_mass, jac.T)
        hessian = jac @ inverse + np.diag(resistance)
        free = np.linalg.solve(constraint_mass, force)
        linear = jac @ free
        # Eliminate the unconstrained equality variables exactly before
        # solving the box-constrained friction problem. A stiff equality
        # block can otherwise stall coordinate descent even at rest.
        eq = hessian[np.ix_(equality, equality)]
        cross = hessian[np.ix_(equality, ~equality)]
        drag = hessian[np.ix_(~equality, ~equality)]
        relax = np.linalg.solve(eq, cross)
        eq_force = np.linalg.solve(eq, -linear[equality])
        drag -= cross.T @ relax
        gradient = linear[~equality] + cross.T @ eq_force
        bounds = box[~equality]
        drag_force = np.zeros(len(bounds))
        for _ in range(256):
            previous = drag_force.copy()
            for j in range(len(drag_force)):
                drag_force[j] = np.clip(drag_force[j] - (drag[j] @ drag_force + gradient[j]) / drag[j, j],
                                        -bounds[j], bounds[j])
            if np.max(np.abs(drag_force - previous), initial=0.) < 1e-10:
                break
        else:
            return None
        forces = np.zeros(len(jac))
        forces[~equality] = drag_force
        forces[equality] = eq_force - relax @ drag_force
        return dt * np.linalg.solve(effective, force + jac.T @ forces)

    return predict


def _compare_impedance(authored, loaded):
    """Compare by canonical Jacobian and friction-bound identity, not row order."""
    if authored is None:
        return {'verified': False, 'reason': 'independent authored MJCF constraint rows unavailable'}
    reference, rows = np.asarray(authored['jacobian']), np.asarray(loaded['jacobian'])
    if reference.shape != rows.shape or not len(rows):
        return {'verified': False, 'reason': 'native and authored row layouts differ'}
    unused = set(range(len(rows)))
    residuals, expected, actual = [], [], []
    for i, row in enumerate(rows):
        bound = loaded['friction_bounds'][i]
        matches = [j for j in unused if ((bound is None and authored['friction_bounds'][j] is None) or
                   (bound is not None and authored['friction_bounds'][j] is not None and
                    np.isclose(bound, authored['friction_bounds'][j], atol=1e-9, rtol=1e-6))) and
                   (np.allclose(reference[j], row, atol=1e-8, rtol=1e-6) or
                    np.allclose(reference[j], -row, atol=1e-8, rtol=1e-6))]
        if len(matches) != 1:
            return {'verified': False, 'reason': 'impedance row has no unique authored equivalent', 'row': i}
        j, = matches
        unused.remove(j)
        expected.append(authored['resistance'][j])
        actual.append(loaded['resistance'][i])
        residuals.append(actual[-1] - expected[-1])
    return {'verified': bool(np.allclose(actual, expected, atol=1e-8, rtol=1e-3)),
            'expected': expected, 'actual': actual, 'residuals': residuals,
            'tolerance': {'absolute': 1e-8, 'relative': 1e-3}}


def _contact_free(observation):
    return observation is not None and observation.get('active_contacts') == 0


def _explained_response(ideal, measured, prediction, atol, rtol):
    return (np.isclose(measured, prediction, atol=atol / 4, rtol=rtol / 4)
            and abs(measured - prediction) <= .25 * abs(measured - ideal))


def _integrator_control(evidence, drive, q, dt, delta, ideal, measured, atol, rtol):
    """An out-of-gate measurement can use a corresponding repeatable ablation."""
    if not evidence or drive not in evidence['actuators']:
        return None
    from hashlib import sha256

    original, alternate = evidence['actuators'][drive]
    if 'reference_position' in evidence:
        pose_matches = np.array_equal(q, evidence['reference_position'])
    else:
        pose_matches = sha256(','.join(f'{x:.10f}' for x in q).encode()).hexdigest() == evidence['reference_position_sha256']
    if (not pose_matches or dt != evidence['dt_s'] or abs(delta - evidence['command_delta']) > 1e-9
            or abs(measured - original) > 1e-6 or not np.isclose(ideal, alternate, atol=atol, rtol=rtol)):
        return None
    if evidence['case'] == 'talos' and not (np.isclose(ideal, alternate, atol=atol / 4, rtol=rtol / 4)
                                           and abs(ideal - alternate) <= .25 * abs(ideal - measured)):
        return None
    result = dict(evidence, canonical_rad_s=ideal, native_default_reference_rad_s=original,
                  control_rad_s=alternate, canonical_residual=measured - ideal, control_residual=alternate - ideal)
    if 'frictionless_rad_s' in evidence:
        result['frictionless_residual'] = evidence['frictionless_rad_s'] - evidence['frictionless_canonical_rad_s']
        if abs(result['frictionless_residual']) > 1e-6:
            return None
    return result


def _step_response(a, world, entity, initial, contacts=lambda: None, *, seed=0, neutralize=lambda: None,
                   stepped_contacts=None):
    ir = a.ir
    drives = list(enumerate(ir.actuators))
    if not drives:
        a.item('actuator_response', entity, 'skipped', cause='no_actuators', detail='canonical IR has no actuators')
        return
    joints = ir.movable_joints
    if ir.loop_closures or any(j.type not in ('revolute', 'continuous', 'prismatic') for j in joints):
        a.item('actuator_response', entity, 'unavailable', cause='oracle_joint_topology',
               detail='small-signal oracle requires a scalar tree without loop closures')
        return
    # The public native observations do not expose the live resistance
    # at this pose for these adapters. Keep the measured hard-oracle result.
    if a.backend in ('genesis', 'isaaclab-newton') and (ir.couplings or any(j.friction for j in joints)):
        feature = 'asset_parity.live_constraint_rows'
        a.item('actuator_response.impedance', entity, 'unavailable', cause='upstream_observation_unavailable',
               detail='No public readback of same-pose live constraint impedance',
               limitation=f'docs/backends/upstream/{a.backend}.yaml:{feature}')
    col = {j.name: k for k, j in enumerate(joints)}
    affine = {c.follower: c for c in ir.couplings}
    independent = {j: i for i, j in enumerate(name for name in col if name not in affine)}
    projection = np.zeros((len(joints), len(independent)))
    for name, row in col.items():
        scale, seen = 1., set()
        while name in affine and name not in seen:
            seen.add(name)
            c = affine[name]
            name, scale = c.leader, scale * c.multiplier
        if name in independent:
            projection[row, independent[name]] = scale
    # Authored zero/power-off poses can be folded into self-contact (Panda)
    # or even outside the hard stops. Probe the same deterministic interior
    # pose on every backend, not its individual reset position.
    q = np.asarray(initial[f.JOINT_POS], dtype=np.float64).copy()
    for j in joints:
        if j.limits and j.name not in affine:
            lo, hi = j.limits.lower, j.limits.upper
            i = col[j.name]
            q[0, i] = (lo + hi) * .5
    # Try the midpoint first; if it intersects, search other interior poses
    # before declaring missing coverage. Do not choose a pose by its response.
    rng = np.random.default_rng(seed)

    def interior_pose(start, *, jitter):
        result = start.copy()
        if jitter:
            for j in joints:
                if j.limits and j.name not in affine:
                    lo, hi = j.limits.lower, j.limits.upper
                    result[0, col[j.name]] = lo + (hi - lo) * rng.uniform(.15, .85)
        for _ in affine:
            for follower, c in affine.items():
                result[0, col[follower]] = c.offset + (c.multiplier * result[0, col[c.leader]]
                                                       if c.leader is not None else 0.)
        if jitter and any(j.limits and not j.limits.lower <= result[0, col[j.name]] <= j.limits.upper for j in joints):
            return None
        return result

    trials, regularization = [], None
    for attempt in range(9):
        candidate = interior_pose(q, jitter=bool(attempt))
        if candidate is None:
            continue
        q = candidate
        world.write_state({entity: {f.JOINT_POS: q, f.JOINT_VEL: np.zeros_like(q)}})
        evidence = contacts()
        if evidence is None:
            break
        regularization = evidence.pop('regularization', None)
        trials.append({'attempt': attempt, **evidence})
        if not evidence['penetrating_pairs']:
            break  # A None value explicitly records that contact wasn't observed.
    a.evidence['actuator_probe_q'] = q[0].tolist()
    impedance = None
    if regularization and regularization['jacobian']:
        from unienv_sim_mujoco._parity import authored_rows

        authored = authored_rows(ir, q[0], np.asarray(initial[f.ROOT_POSE])[0], fixed=world.scene.robots[0].fixed_base)
        impedance = _compare_impedance(authored, regularization)
        a.evidence['actuator_probe_impedance'] = {'native': regularization, 'authored': authored, 'comparison': impedance}
    if trials:
        a.evidence['actuator_probe_contacts'] = trials
        if trials[-1]['penetrating_pairs']:
            a.item('actuator_response', entity, 'unavailable', cause='oracle_contact_at_all_poses',
                   detail='native collision probe found contact at every sampled interior pose; the linear oracle has no contact Jacobian')
            return
    native_drives = neutralize()
    if native_drives:
        a.evidence['actuator_probe_native_baseline'] = native_drives
        if native_drives['unresolved']:
            a.item('actuator_response', entity, 'unavailable', cause='oracle_unrepresented_native_drive',
                   actual=native_drives['unresolved'],
                   detail='native-only drive law has no neutral small-signal baseline in the canonical oracle')
            return
        if native_drives['neutralized']:
            a.item('actuator_response.native_only', entity, 'unavailable', cause='canonical_representation_gap',
                   actual=[item['name'] for item in native_drives['neutralized']],
                   detail='native-only tendon commands set to an audit-only neutral baseline; no canonical drive to compare')
    matrix = _inertial_matrix(ir, q, initial[f.ROOT_POSE])
    reduced = projection.T @ matrix @ projection
    if not reduced.size or np.linalg.matrix_rank(reduced) != len(independent):
        a.item('actuator_response', entity, 'unavailable', cause='oracle_singular_inertia',
               detail='canonical generalized inertia is singular')
        return
    damping = np.asarray([j.damping for j in joints], dtype=float)
    passive_damping = damping.copy()
    friction = np.asarray([j.friction for j in joints], dtype=float)
    by_kind = {kind: [(k, d) for k, d in drives if d.kind == kind] for kind in ('position', 'velocity', 'effort')}
    baseline = {}
    for kind, entries in by_kind.items():
        baseline[kind] = np.asarray([[q[0, col[d.joint]] if kind == 'position' else 0. for _, d in entries]])
        if kind != 'effort':
            for _, d in entries:
                damping[col[d.joint]] += d.kd

    damping = np.diag(damping)
    if native_drives:
        for term in native_drives['native_tendon_damping']:
            # Verify the geometry before using this native-only damping as a
            # boundary condition. It must be the direction of a canonical
            # fixed tendon, though its unbound drive cannot be certified.
            velocity = np.zeros(len(joints))
            for joint, coeff in term['terms'].items():
                velocity[col[joint]] = coeff
            directions = []
            for tendon in ir.tendons:
                direction = np.zeros(len(joints))
                for joint, coeff in tendon.joints:
                    direction[col[joint]] += coeff
                directions.append(direction)
            if not any(np.linalg.norm(direction) and np.allclose(
                    velocity, (velocity @ direction) / (direction @ direction) * direction,
                    atol=1e-9, rtol=1e-7) for direction in directions):
                a.item('actuator_response', term['name'], 'unavailable', cause='oracle_unrepresented_native_drive',
                       detail='native-only tendon damping does not follow a canonical fixed tendon')
                return
            damping += term['rate'] * np.outer(velocity, velocity)
    explain = _regularized_response(regularization, matrix, damping, friction, projection,
                                    passive_damping=passive_damping) if impedance and impedance['verified'] else None
    def step(kind=None, column=0, delta=0.):
        world.write_state({entity: {f.JOINT_POS: q, f.JOINT_VEL: np.zeros_like(q)}})
        for k, entries in by_kind.items():
            if entries:
                target = baseline[k].copy()
                if k == kind:
                    target[0, column] += delta
                world.set_actuator_targets(entity, k, target, actuator_ids=[i for i, _ in entries])
        elapsed = world.step()
        return _host_state(world, entity)[f.JOINT_VEL][0], elapsed

    # Determine the baseline once. Keep the response local: if the command
    # cannot overcome a dry-friction bound within this perturbation, the
    # probe has inadequate signal rather than evidence of a changed drive.
    rest, dt = step()
    if a.backend in ('isaaclab', 'isaaclab-newton') and stepped_contacts is not None:
        # Search poses by observed baseline force, not by agreement with
        # the oracle. A zero net force does not certify contact absence.
        trials = []
        for attempt in range(9):
            readback = stepped_contacts()
            trials.append({'attempt': attempt, 'q': q[0].tolist(), 'observation': readback})
            if not readback or not (readback.get('net_normal_force_n') or readback.get('strongest_contacts')):
                break
            if attempt == 8:
                a.evidence['actuator_probe_stepped_contacts'] = trials
                a.item('actuator_response', entity, 'unavailable', cause='oracle_contact_at_all_poses',
                       detail='Native solver reported nonzero contact forces at every admissible interior baseline pose; '
                              'the scalar oracle does not model those contact impulses')
                return
            candidate = interior_pose(q, jitter=True)
            for _ in range(8):
                if candidate is not None:
                    break
                candidate = interior_pose(q, jitter=True)
            if candidate is None:
                a.evidence['actuator_probe_stepped_contacts'] = trials
                a.item('actuator_response', entity, 'unavailable', cause='oracle_contact_at_all_poses',
                       detail='Native solver reported nonzero contact forces before exhaustion of admissible interior poses')
                return
            q[:] = candidate
            # Refresh independent inertia and the baseline at this pose; do
            # not choose a pose by agreement with any canonical response.
            matrix = _inertial_matrix(ir, q, initial[f.ROOT_POSE])
            reduced = projection.T @ matrix @ projection
            if not reduced.size or np.linalg.matrix_rank(reduced) != len(independent):
                a.item('actuator_response', entity, 'unavailable', cause='oracle_singular_inertia',
                       detail='canonical generalized inertia is singular at a contact-screened pose')
                return
            explain = None  # PhysX has no observable constraint impedance rows.
            baseline['position'][0] = [q[0, col[d.joint]] for _, d in by_kind['position']]
            rest, dt = step()
        a.evidence['actuator_probe_stepped_contacts'] = trials
        a.evidence['actuator_probe_q'] = q[0].tolist()
    control = trials[-1].get('integrator_control') if a.backend == 'genesis' and trials else None
    baseline_contacts = stepped_contacts() if (explain or control) and stepped_contacts is not None else None
    for kind, entries in by_kind.items():
        for column, (_, d) in enumerate(entries):
            i = col[d.joint]
            joint = joints[i]
            # Small perturbation about the baseline, choosing the direction
            # with room inside any authored joint or control clamp.
            x = baseline[kind][0, column]
            lo, hi = (-np.inf, np.inf)
            if kind == 'position' and joint.limits:
                lo, hi = joint.limits.lower, joint.limits.upper
            if d.ctrl_range and d.gear:
                control_to_canonical = d.gear * d.effort_gain if kind == 'effort' else d.control_scale / d.gear
                lower, upper = sorted(np.asarray(d.ctrl_range) * control_to_canonical)
                lo, hi = max(lo, lower), min(hi, upper)
            span = (.002 if joint.type == 'prismatic' else .01) if kind == 'position' else (.05 if kind == 'velocity' else .1)
            gain = {'position': d.kp, 'velocity': d.kd,
                    'effort': 1.}[kind]
            if kind == 'effort':
                span = max(span, 2.5 * friction[i])
            sign = 1. if hi-x >= x-lo else -1.
            room = hi-x if sign > 0 else x-lo
            caps = (d.effort_limit, joint.limits.effort if joint.limits else None)
            cap = min((v for v in caps if v is not None), default=np.inf)
            # Baseline effort bias consumes headroom even at the equilibrium.
            cap = max(0., cap - abs(d.effort_bias))
            command_bound = min(room * .5, .1 * cap / abs(gain) if gain else np.inf)
            if kind == 'velocity' and joint.limits and joint.limits.velocity is not None:
                command_bound = min(command_bound, joint.limits.velocity * .1)
            delta = sign * min(span, command_bound)
            if room <= 0 or x < lo or x > hi or abs(delta) < 1e-8 or not np.any(projection[i]):
                a.item('actuator_response', d.name, 'unavailable', cause='oracle_no_interior_command',
                       detail='no interior small-signal command or DOF')
                continue
            # First-order step with implicit linear damping on *all* DOFs;
            # preserve dynamic coupling and affine mimic constraints.
            effective = reduced + dt * (projection.T @ damping @ projection)
            dv = _impulse_response(effective, projection, projection[i] * gain * delta * dt, friction, dt)
            if abs(dv[i]) <= a.tol.response_velocity and gain != 0.:
                # Choose excitation from the *canonical* response, not from
                # agreement with the simulator. Search a bounded local range
                # (same pose and dt); never approach the joint or force clamps.
                limit = min(4 * span, command_bound)
                try_delta = delta
                while abs(dv[i]) <= a.tol.response_velocity and abs(try_delta) < limit:
                    try_delta = sign * min(limit, 2 * abs(try_delta))
                    dv = _impulse_response(effective, projection, projection[i] * gain * try_delta * dt, friction, dt)
                delta = try_delta
                if abs(dv[i]) <= a.tol.response_velocity:
                    a.item('actuator_response', d.name, 'unavailable', cause='oracle_signal_below_resolution',
                           expected=float(dv[i]), tolerance={'absolute': a.tol.response_velocity, 'relative': 0.},
                           detail=f'canonical response below resolution at the bounded command step {delta:g}')
                    continue
            observed, elapsed = step(kind, column, delta)
            if not np.isclose(dt, elapsed, rtol=1e-6):
                a.item('actuator_response', d.name, 'unavailable', cause='inconsistent_step_duration',
                       detail='baseline and perturbed integrations advanced different durations')
                continue
            ideal, measured = float(dv[i]), float(observed[i] - rest[i])
            if native_drives and native_drives['neutralized']:
                native_drives.setdefault('portable_drive_probes', {})[d.name] = {
                    'dt_s': dt, 'command_delta': delta, 'canonical_delta_velocity': ideal,
                    'measured_delta_velocity': measured, 'residual': measured - ideal,
                }
            detail = f'{kind}, one native step ({dt:g} s), command step {delta:g}; canonical M(q), gains and dry friction'
            atol, rtol = a.tol.response_velocity, a.tol.response_rtol
            # Keep the same argument order as Audit.compare: relative
            # tolerance is measured against the observation, not the oracle.
            if not np.isclose(ideal, measured, atol=atol, rtol=rtol):
                perturbed_contacts = stepped_contacts() if stepped_contacts is not None else None
                mismatch = {'canonical_delta_velocity': ideal, 'baseline_velocity': float(rest[i]),
                            'perturbed_velocity': float(observed[i]), 'command_delta': delta, 'elapsed_s': dt,
                            'perturbed_contacts': perturbed_contacts}
                if regularization:
                    mismatch['native_impedance_rows'] = len(regularization['jacobian'])
                    mismatch['native_impedance_verified'] = explain is not None
                a.evidence.setdefault('actuator_probe_mismatches', {})[d.name] = mismatch
                if a.backend == 'isaaclab-newton' and perturbed_contacts and perturbed_contacts.get('strongest_contacts'):
                    a.item('actuator_response', d.name, 'unavailable', cause='oracle_perturbed_contact',
                           expected=ideal, actual=measured, tolerance={'absolute': atol, 'relative': rtol},
                           detail='A measured per-contact solver force invalidates the contact-free oracle',
                           explanation=perturbed_contacts)
                    continue
            else:
                mismatch = None
            if mismatch is not None and _contact_free(baseline_contacts) and _contact_free(perturbed_contacts):
                ablation = _integrator_control(control, d.name, q[0], dt, delta, ideal, measured, atol, rtol)
                if ablation is not None:
                    a.item('actuator_response', d.name, 'approximated', cause='native_friction_integration',
                           expected=ideal, actual=measured, tolerance={'absolute': atol, 'relative': rtol},
                           detail='The native default remains enabled; the same-pose control isolates the friction response residual',
                           explanation=dict(ablation, baseline_contacts=baseline_contacts, perturbed_contacts=perturbed_contacts))
                    del a.evidence['actuator_probe_mismatches'][d.name]
                    continue
            if (explain and mismatch is not None and _contact_free(baseline_contacts)
                    and _contact_free(perturbed_contacts)):
                force = np.zeros(len(joints))
                force[i] = gain * delta
                predicted = explain(force, dt)
                if predicted is not None:
                    relaxed = float(predicted[i])
                    mismatch.update(native_prediction=relaxed, native_residual=measured - relaxed)
                    # Certification must be tighter than the gate it explains,
                    # and improve on the ideal law, not just hit a broad band.
                    if _explained_response(ideal, measured, relaxed, atol, rtol):
                        a.item('actuator_response', d.name, 'approximated', cause='native_constraint_regularization',
                               expected=ideal, actual=measured, tolerance={'absolute': atol, 'relative': rtol},
                               detail=f'{detail}; regularized prediction {relaxed:.9g} from native constraint impedance',
                               explanation={'model': 'native_diagonal_constraint_impedance', 'prediction': relaxed,
                                            'residual': measured - relaxed, 'canonical_residual': measured - ideal,
                                            'tolerance': {'absolute': atol / 4, 'relative': rtol / 4},
                                            'command_delta': delta, 'elapsed_s': dt,
                                            'baseline_contacts': baseline_contacts,
                                            'perturbed_contacts': perturbed_contacts})
                        del a.evidence['actuator_probe_mismatches'][d.name]
                        continue
            a.compare('actuator_response', d.name, ideal, measured, atol=atol, rtol=rtol, detail=detail)


def _audit_kit_repx(a, adapter, host, seed):
    """Final observation of a world owned by the one-pair audit process."""
    from ..remote.launch import HostCallUncertain

    try:
        if host is not None:
            observed = adapter._loaded_parity('asset', 'terminal_repx')
        else:
            from unienv_sim_isaaclab._repx import snapshot_disposable_kit_world

            observed = snapshot_disposable_kit_world(adapter, 'asset')
        for feature, detail in observed.get('unavailable', {}).items():
            a.item(feature, a.ir.name, 'unavailable', detail=detail,
                   cause=observed.get('unavailable_cause', {}).get(feature, 'native_observation_unavailable'))
        a.evidence['physx_repx'] = {k: v for k, v in observed.items() if k != 'geoms'}
        # Keep the observed vertex counts even when the shape comparison
        # passes (its detailed numeric rows are otherwise reduced to counts).
        if 'geoms' in observed:
            a.evidence['physx_repx']['shapes'] = {
                link: [{'type': g['type'], 'cooked_vertex_count': len(g['hull']) if 'hull' in g else None,
                        'shape': g.get('shape_path'), 'canonical_slot': g.get('canonical_slot'),
                        'original_name': g.get('original_name')} for g in shapes]
                for link, shapes in observed['geoms'].items()
            }
        _collisions(a, observed, seed)
        # Only word1's nonzero incidence is comparable. The value itself is
        # an opaque runtime identity, not the serialized pair table.
        exclusions = {link for pair in a.ir.collision_filter.exclude_pairs for link in pair}
        if 'geoms' in observed:
            for link in a.ir.links:
                expected = len(link.collisions) if link.name in exclusions else 0
                native = observed['geoms'].get(link.name, ())
                count = sum(shape['filter_words'][1] != 0 for shape in native)
                a.compare('collision_filter.shape_pair_membership', link.name, expected, count,
                          detail='number of solver shapes carrying a per-shape pair-filter identity, not the pair table')
    except HostCallUncertain:
        raise
    except Exception as exc:
        a.item('collision_geometry', a.ir.name, 'unavailable', detail=f'RepX: {type(exc).__name__}: {exc}')


def _rigid_probe_options(backend, ir):
    # The actuator transient oracle uses ideal bounded dry friction. Use the
    # native unregularized friction pass where the MuJoCo rigid solver offers
    # it; this is a harness-only option, not a world default.
    has_dry_friction = any(joint.friction > 0 for joint in ir.movable_joints)
    if backend not in {'mujoco', 'mjwarp'} or not has_dry_friction:
        return {}
    return {'option': {'noslip_iterations': 3}}


def _observe_actuators(a, world, initial, *, host, seed, contact_sensor):
    adapter = world._composed_world

    def read(op, local):
        return lambda: adapter._loaded_parity('asset', op) if host is not None else local(adapter, 'asset')

    _step_response(a, world, 'asset', initial, read('contacts', contact_evidence), seed=seed,
                   neutralize=read('neutral_drives', neutralize_unprobed_drives),
                   stepped_contacts=read('stepped_contacts', stepped_contact_evidence)
                   if contact_sensor or a.backend not in ('isaaclab', 'isaaclab-newton') else None)


def _probe_sensors(backend, ir, enabled):
    from .. import NativeElement

    if not enabled or len(ir.links) > 96:
        return ()
    if backend == 'isaaclab':
        bodies = None
    elif backend == 'isaaclab-newton':
        # One ordinary sensor enables the public per-pair buffer for the
        # entire world. No need to allocate a Lab sensor on every link.
        mobile = set(ir.mobile_links) if ir.scene_base else {link.name for link in ir.links}
        first = next((link.name for link in ir.links if link.name in mobile and link.collisions), None)
        if first is None:
            return ()
        bodies = (first,)
    else:
        return ()
    return (NativeElement('loaded_parity_contacts', f'{backend}:physics', 'sensor',
                          {'type': 'contact_group', 'entity': 'asset', 'bodies': bodies}),)


def _pinned_actuator_probe(a, asset, backend, *, device, host, seed):
    """An independent pinned build, never a mutation of the main parity world."""
    from .. import Asset, PhysicsSpec, RobotSpec, SceneSpec, make_world
    from ..conformance.scenes import initialize
    from ..remote.launch import HostCallUncertain

    ir = a.ir.with_pinned_scene_base()
    # An isolated base is already an entity placement coordinate. Fixing the
    # entity pins it without re-exporting the asset or losing native settings.
    pinned = asset if a.ir.scene_base is None else Asset(ir)
    probe = Audit(backend, ir, a.tol)
    sensors = _probe_sensors(backend, ir, True)
    scene = SceneSpec(.01, robots=[RobotSpec('asset', pinned)], physics=PhysicsSpec(gravity=(0., 0., 0.)),
                      native_elements=sensors)
    audit_world = None
    a.evidence['actuator_probe_pin'] = {'joint': a.ir.scene_base, 'mode': 'separate_fixed_base_build',
                                       'coordinate': 'joint' if a.ir.scene_base is not None else 'entity_root'}
    try:
        audit_world = make_world(scene, physics=backend, render=False, device=device, physics_host=host,
                                 options=_rigid_probe_options(backend, ir))
        initialize(audit_world, seed=seed)
        _observe_actuators(probe, audit_world, _host_state(audit_world, 'asset'), host=host, seed=seed,
                           contact_sensor=bool(sensors))
    except HostCallUncertain:
        raise
    except Exception as exc:
        a.item('actuator_response', 'asset', 'unavailable', cause='oracle_pinned_build_unavailable',
               detail=f'Audit-only pinned build: {type(exc).__name__}: {exc}')
    finally:
        if audit_world is not None:
            audit_world.close()
    a.counts.update(probe.counts)
    a.items.extend(probe.items)
    a.evidence.update(probe.evidence)
    a.missing_coverage |= probe.missing_coverage


def run_loaded(asset, backend, *, device=None, host=None, samples=4, seed=0, visual=False, tolerances=None, disposable=False):
    """Return JSON-safe evidence for one asset × backend; unavailable is never a pass."""
    from .. import ObjectSpec, PhysicsSpec, RobotSpec, SceneSpec, make_world
    from ..plugins import get_backend
    from ..remote.launch import HostCallUncertain
    from ..conformance.scenes import initialize

    if not isinstance(samples, int) or samples < 1:
        raise ValueError('samples must be a positive integer')
    a = Audit(backend, asset.ir, tolerances or ParityTolerances())
    spec = get_backend(backend)
    cams = []
    if visual and spec.render is not None:
        from ._loaded_visual import camera

        outputs = spec.render.capabilities.outputs
        if 'rgb' in outputs and 'seg_entity' in outputs:
            cams = [camera({o: None for o in ('rgb', 'seg_entity', 'seg_visual') if o in outputs})]
    # An isolated MJCF free joint is represented by the scene root pose and
    # twist. A wrapped base is still a separate joint on an anchored entity.
    free_base = any(d.code == 'MJCF_FREE_BASE' for d in asset.diagnostics)
    movable_joints = asset.ir.movable_joints
    kwargs = ({'robots': [RobotSpec('asset', asset, fixed_base=not free_base)]} if movable_joints
              else {'objects': [ObjectSpec('asset', asset, fixed=not free_base)]})
    scalar_types = {'revolute', 'continuous', 'prismatic'}
    pin = ((free_base or asset.ir.scene_base is not None) and bool(asset.ir.actuators) and not asset.ir.loop_closures
           and all(j.type in scalar_types for j in movable_joints if j.name != asset.ir.scene_base))
    sensors = _probe_sensors(backend, asset.ir, not pin and bool(asset.ir.actuators) and not asset.ir.loop_closures
                             and all(j.type in scalar_types for j in movable_joints))
    scene = SceneSpec(.01, cameras=cams, physics=PhysicsSpec(gravity=(0., 0., 0.)),
                      native_elements=sensors, **kwargs)
    world = None
    loaded = False
    try:
        probe_options = _rigid_probe_options(backend, asset.ir)
        if backend == 'mjx' and not movable_joints and not free_base and str(device).split(':', 1)[0] in {'cuda', 'gpu'}:
            # MJX-JAX cannot scan a zero-DoF model; native MJX-Warp can on CUDA.
            probe_options = {'adapter': {'impl': 'warp'}}
        world = make_world(scene, physics=backend, render=None if cams else False,
                           device=device, physics_host=host,
                           render_host=host if cams else None, options=probe_options)
        if probe_options:
            a.evidence['native_probe_options'] = probe_options
        initialize(world,seed=seed)
        loaded = True
        a.item('native_build',asset.name,'passed')
        state = _host_state(world, 'asset')
        a.evidence['configuration_sampling'] = {'count': samples, 'seed': seed}
        if asset.ir.provenance is not None:
            a.evidence['canonical'] = asdict(asset.ir.provenance)
        a.evidence['asset_selection'] = {key: values['asset'].to_metadata()
                                         for key, values in world.asset_report().items()
                                         if key != 'materials' and 'asset' in values}
        adapter = world._composed_world
        def read_model():
            return adapter._loaded_parity('asset', 'model') if host is not None else snapshot(adapter, 'asset')

        def observe():
            return adapter._loaded_parity('asset', 'poses') if host is not None else link_poses(adapter, 'asset')

        try:
            model = read_model()
        except HostCallUncertain:
            raise
        except Exception as exc:
            model = {'unavailable': {'model': f'{type(exc).__name__}: {exc}'},
                     'unavailable_cause': {'model': 'unexplained'}}
        a.evidence['frame_source'] = 'native attachment transforms' if 'sites' in model else 'IR attachment offsets on native link poses'
        checks = [('kinematics', lambda: _kinematics(a, world, 'asset', state, samples, seed, observe, model)),
                  ('model', lambda: _static(a, model)),
                  ('collision_geometry', lambda: _collisions(a, model, seed))]
        if not pin:
            checks.append(('actuator_response', lambda: _observe_actuators(
                a, world, state, host=host, seed=seed, contact_sensor=bool(sensors))))
        for name, check in checks:
            try:
                check()
            except HostCallUncertain:
                raise
            except Exception as exc:
                a.item(name,asset.name,'unavailable',detail=f'{type(exc).__name__}: {exc}')
        if visual:
            from ._loaded_visual import SilhouetteUnsupported, collect

            try:
                if not cams:
                    a.item('visual', asset.name, 'unavailable', cause='visual_route_unavailable',
                           detail='renderer has no joint RGB/entity silhouette route')
                else:
                    if f.JOINT_POS in state:
                        world.write_state({'asset': {f.JOINT_POS: state[f.JOINT_POS]}})
                    collect(a, world, state)
            except HostCallUncertain:
                raise
            except SilhouetteUnsupported as exc:
                a.item('visual', asset.name, 'unavailable', cause='visual_oracle_unsupported', detail=str(exc))
            except Exception as exc:
                a.item('visual', asset.name, 'unavailable', detail=f'{type(exc).__name__}: {exc}')
        if backend == 'isaaclab':
            if not disposable:
                a.item('collision_geometry', asset.name, 'unavailable', cause='native_observation_unavailable',
                       detail='RepX capture is destructive and requires an isolated audit process')
            else:
                _audit_kit_repx(a, adapter, host, seed)
    except HostCallUncertain:
        raise
    except Exception as exc:
        from ..scene.alternatives import SelectionError
        from ._parity_triage import classify_build

        detail = f'{type(exc).__name__}: {exc}'
        cause = classify_build(backend, detail)
        refusals = (tuple(item for item in exc.items if item.category == 'refused')
                    if isinstance(exc, SelectionError) else ())
        if refusals:
            for decision in refusals:
                reason = decision.detail or detail
                # A SelectionError can hold several unrelated refusals.
                # Do not attribute a sensor refusal to a tendon limitation
                # merely because both appear in the aggregate error text.
                finding = classify_build(backend, reason)
                a.item('native_build', decision.subject, 'failed', detail=reason, category=decision.category,
                       cause='adapter_refusal' if finding == 'unexplained' else finding, decision=decision)
        else:
            a.item('native_build', asset.name, 'unavailable' if cause == 'resource_budget' else 'failed',
                   detail=detail, cause=cause)
    finally:
        if world is not None:
            world.close()
    # A stripped/pinned surrogate cannot establish parity for an asset whose
    # canonical load was refused. Complete the terminal RepX capture and
    # close the main world before opening the independent diagnostic build.
    if pin and loaded:
        _pinned_actuator_probe(a, asset, backend, device=device, host=host, seed=seed)
    return a.result()
