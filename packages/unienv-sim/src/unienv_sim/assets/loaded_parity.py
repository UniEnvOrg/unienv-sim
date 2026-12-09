"""Audit an assembled simulator world against its canonical asset, not a re-imported file."""
from collections import Counter
from dataclasses import asdict, dataclass
from itertools import combinations
from types import SimpleNamespace

import numpy as np

from ..state import fields as f
from ..state.kinematics import body_poses_from_joints, compose_pose
from ..state.layout import joint_reference_position, joint_slices
from ._actuator_probe import larger_command, measured_deadband, native_effort
from ._loaded_model import array, contact_evidence, link_poses, snapshot
from .importers.primitives import rotation
from .ir import MINIMAL_LINK_INERTIAL, Plane, SCALAR_JOINT_TYPES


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
        self.source = {x.name: asdict(x.source) for x in (*ir.links, *ir.joints, *ir.frames, *ir.actuators)
                       if x.source is not None}

    def item(self, check, subject, status, *, detail=None, expected=None, actual=None, tolerance=None,
             category=None, cause=None, ledger_key=None):
        self.counts[check, status] += 1
        if status != 'passed':
            self.items.append(dict(check=check, subject=subject, status=status, cause=cause or
                                   ('unexplained' if status == 'failed' else 'coverage' if status == 'unavailable' else 'not_applicable'),
                                   category=category or ('approximated' if status == 'failed' and check != 'native_build' else 'refused'),
                                   detail=detail, expected=expected, actual=actual, tolerance=tolerance,
                                   source=self.source.get(subject)))
            if ledger_key is not None:
                self.items[-1]['ledger_key'] = ledger_key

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
                          'incomplete' if any(status == 'unavailable' for _, status in self.counts) else 'passed',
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


def _kinematics(a, world, entity, state, samples, seed, observe, sites):
    ir = a.ir
    for n, config in enumerate(_configs(ir, samples, seed)):
        if config.size:
            world.write_state({entity: {f.JOINT_POS: config}})
        actual = _host_state(world, entity)
        poses = actual.get(f.BODY_POSE)
        if poses is None:
            poses = observe()
            if poses is None:
                a.item('kinematics', entity, 'unavailable', detail='backend does not expose loaded link poses')
                return
            poses = np.asarray(poses)
        q = actual.get(f.JOINT_POS, config)
        expected = body_poses_from_joints(ir, state[f.ROOT_POSE], config)
        if config.size:
            a.compare('joint_state', str(n), config[0].tolist(), q[0].tolist(), atol=a.tol.limits)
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


def _massless_inertia(a, name, observed):
    floor = MINIMAL_LINK_INERTIAL
    mass, tensor = observed.get('mass'), observed.get('tensor')
    tensor = np.asarray(tensor, dtype=float) if tensor is not None else None
    # Bound the largest absolute principal moment, independent of tensor axes.
    moment = (float(np.linalg.norm(tensor, ord=2)) if tensor is not None and
              tensor.shape == (3, 3) and np.isfinite(tensor).all() else None)
    a.evidence.setdefault('massless_links', {})[name] = {'mass_kg': mass, 'max_inertia_kg_m2': moment}
    for field, maximum, actual, present, atol in (
        ('mass', floor.mass, mass, mass is not None, a.tol.mass_kg),
        ('tensor', floor.inertia[0], moment, tensor is not None, a.tol.inertia_kg_m2),
    ):
        status = ('unavailable' if not present else 'passed' if actual is not None and
                  0 <= actual <= maximum + atol else 'failed')
        a.item(f'inertia.{field}', name, status, detail='native massless link must not exceed the inertial floor',
               expected={'maximum': maximum}, actual=actual, tolerance={'absolute': atol})


def _welded_aggregate(a, observed, placement):
    """Check the native welded set as one body; there are no native child bodies."""
    from ..state.kinematics import link_pose_map
    from ._welded import aggregate_inertial

    ir = a.ir
    label = ir.root
    detail = 'native welded aggregate; no per-link decomposition is claimed'
    if (observed['root'] != label or ir.movable_joints or ir.loop_closures
            or set(observed['links']) != {link.name for link in ir.links}):
        a.item('inertia.welded', label, 'unavailable', cause='native_welded_ownership',
               detail='native welded membership differs from the canonical fixed tree')
        return
    native_pose = np.asarray(observed['pose'])
    a.compare('kinematics.position', label, 0., float(np.linalg.norm(native_pose[:3] - placement.position)),
              atol=a.tol.position_m, detail=detail)
    a.compare('kinematics.orientation', label, 0., float(_angle(native_pose[3:], np.asarray(placement.quat))),
              atol=a.tol.rotation_rad, detail=detail)
    poses = link_pose_map(ir)
    reference = aggregate_inertial((MINIMAL_LINK_INERTIAL if link.fixed_massless else link.inertial, poses[link.name])
                                   for link in ir.links)
    if reference is None:
        a.item('inertia.welded', label, 'unavailable', cause='native_welded_ownership',
               detail='canonical welded tree has no positive mass to define aggregate COM and inertia')
        return
    mass, com, tensor = reference
    a.evidence['welded_aggregate'] = {'links': observed['links'], 'native': observed,
                                     'canonical': {'mass': mass, 'com': com.tolist(), 'tensor': tensor.tolist(),
                                                   'pose': [*placement.position, *placement.quat]}}
    a.compare('inertia.mass', label, mass, observed['mass'], atol=a.tol.mass_kg, rtol=a.tol.static_rtol, detail=detail)
    a.compare('inertia.com', label, com.tolist(), observed['com'], atol=a.tol.position_m, detail=detail)
    precision = 8 * np.finfo(np.float32).eps * np.linalg.norm(tensor, ord=2)
    a.compare('inertia.tensor', label, tensor.tolist(), observed['tensor'], detail=f'{detail}; about COM in root axes',
              atol=max(a.tol.inertia_kg_m2, precision), rtol=a.tol.static_rtol)


def _static(a, model, placement=None):
    for feature, why in model.get('unavailable', {}).items():
        a.item(feature, a.ir.name, 'unavailable', detail=why, ledger_key=model.get('coverage_ledger', {}).get(feature),
               cause=model.get('unavailable_cause', {}).get(feature))
    frames = model.get('empty_frames')
    if frames is None:
        frames = {link.name for link in a.ir.links if not link.collisions}
    welded = model.get('welded_body')
    if welded is not None:
        _welded_aggregate(a, welded, placement)
    for link in a.ir.links:
        if welded is not None or 'inertia' in model.get('unavailable', {}) or 'model' in model.get('unavailable', {}):
            continue
        observed = model.get('bodies', {}).get(link.name)
        i = link.inertial
        if i is None:
            if link.fixed_massless or link.name in frames:
                _massless_inertia(a, link.name, observed or {})
            continue
        if observed is None:
            a.item('inertia', link.name, 'failed', detail='link missing from native mass mapping')
            continue
        a.compare('inertia.mass', link.name, i.mass, observed['mass'], atol=a.tol.mass_kg, rtol=a.tol.static_rtol)
        a.compare('inertia.com', link.name, i.com, observed['com'], atol=a.tol.position_m, rtol=a.tol.static_rtol)
        x,y,z,xy,xz,yz = i.inertia
        reference = np.asarray([[x,xy,xz],[xy,y,yz],[xz,yz,z]])
        # Diagonalizing and rotating a float32 tensor can mix large principal
        # moments into nominally tiny cross-terms. Bound that roundoff by
        # eight ulps *of the principal scale*, not of the tiny matrix entry.
        precision = 8 * np.finfo(np.float32).eps * np.linalg.norm(reference, ord=2) if model.get('float32_inertia') else 0.
        a.compare('inertia.tensor', link.name, reference.tolist(), observed['tensor'],
                  atol=max(a.tol.inertia_kg_m2, precision), rtol=a.tol.static_rtol, detail='tensor about COM in the link frame')
    for j in a.ir.movable_joints:
        if j.type not in ('revolute','continuous','prismatic'):
            continue
        if j.name not in model.get('joints', {}):
            if 'joint_limits' not in model.get('unavailable', {}) and 'model' not in model.get('unavailable', {}):
                a.item('joint_limits', j.name, 'unavailable', detail='no native scalar limit observation')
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


class _CollisionEvidence(Audit):
    """Retain the numerical comparison even for colliders within tolerance."""

    def compare(self, check, subject, expected, actual, **kwargs):
        if check in {'collision_geometry.volume', 'collision_geometry.signed_distance', 'collision_geometry.count',
                     'collision_geometry.plane_origin', 'collision_geometry.plane_normal'}:
            def plain(value):
                return np.asarray(value).tolist()

            self.evidence.setdefault('measurements', []).append(dict(
                check=check, subject=subject, expected=plain(expected), actual=plain(actual),
                atol=kwargs.get('atol', 0.), rtol=kwargs.get('rtol', 0.)))
        super().compare(check, subject, expected, actual, **kwargs)


def _publication_part_selections(handle, links, path=(), *, consumed=True):
    """Report every recipe part without implying unused inputs were selected."""
    composition = handle.composition
    own_source = consumed and (composition is None or composition.realization == 'supplied')
    if path:
        yield {'part': list(path), 'source_key': handle.source_key if own_source else None,
               'different': own_source and handle._asset.ir.content_hash() != handle.selected_part_ir().content_hash(),
               'links': links}
    if composition is None:
        return
    by_part = {}
    for outer, local in links.items():
        if local in composition.names:
            name, inner = composition.names[local]
            by_part.setdefault(name, {})[outer] = inner
    # A supplied composition covers its children; none was consumed separately.
    for name, child in composition.parts.items():
        yield from _publication_part_selections(child, by_part.get(name, {}), (*path, name),
                                                consumed=consumed and not own_source)


def _collision_transport_losses(handle):
    """Use only losses from the chosen physics artifact, not ranked alternatives."""
    choice = handle.provenance
    if choice is None:
        return
    for target, proxy, result in handle.cached_artifacts():
        if not proxy and target == choice.target and result.path == choice.resolved_path:
            yield from (e for e in result.loss.entries if e.collision_exact is False)
    if handle.composition is not None and handle.composition.realization == 'verbatim':
        for part in handle.composition.parts.values():
            yield from _collision_transport_losses(part)


def _publication_evidence(a, handle, model, seed, *, assembled, transport_losses=()):
    if assembled:
        a.evidence['realization'] = model.get('realization') or {
            'status': 'not_run', 'reason': 'adapter did not report check_realization'}

        if getattr(handle, 'composition', None) is not None:
            a.evidence['part_selections'] = list(_publication_part_selections(handle, {link.name: link.name for link in a.ir.links}))

    selected = handle.selected_part_ir()
    if a.ir.content_hash() == selected.content_hash():
        return
    row = a.evidence['selected_representation'] = {'source_key': handle.source_key, 'different': True}
    for label, ir in (('canonical', a.ir), ('selected', selected)):
        probe = _CollisionEvidence(a.backend, ir, a.tol)
        try:
            _collisions(probe, model, seed, losses=transport_losses)
        except Exception as exc:
            row[label] = {'status': 'incomplete', 'reason': f'{type(exc).__name__}: {exc}'}
        else:
            report = probe.result()
            measurements = probe.evidence.get('measurements', [])
            row[label] = {'status': report['status'] if measurements else 'incomplete',
                          'measurements': measurements, 'items': report['items']}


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


def _collisions(a, model, seed, *, losses=()):
    # A signed distance to a convex envelope cannot certify an authored
    # triangle mesh or a decomposition whose cooked pieces are not in the IR.
    # Also refuse if the chosen import/export explicitly changed contacts.
    for loss in dict.fromkeys(losses):
        a.item('collision_geometry', loss.item, 'unavailable',
               detail=f'collision transport is inexact ({loss.feature}): {loss.detail}')
    inexact = bool(losses)
    for link in a.ir.links:
        for geom in link.collisions:
            if geom.mesh_approximation in {'convex_decomposition', 'mesh'}:
                inexact = True
                a.item('collision_geometry', f'{link.name}/{geom.name}', 'unavailable',
                       detail=f'convex hull reference cannot certify {geom.mesh_approximation}')
    if inexact or 'geoms' not in model:
        return

    from scipy.spatial import ConvexHull, QhullError
    from scipy.optimize import linear_sum_assignment
    out = SimpleNamespace(ir=a.ir, backend=a.backend, memo={}, fail=lambda code, message, **_: ValueError(f'{code}: {message}'))
    welded = model.get('welded_collision_root')
    if welded is None:
        groups = [(link.name, [(f'{link.name}/{g.name}', g, g.origin) for g in link.collisions]) for link in a.ir.links]
    else:
        from ..state.kinematics import link_pose_map
        from .importers.primitives import compose_pose as compose_static, inverse

        if welded != a.ir.root or a.ir.movable_joints:
            raise ValueError('a static-weld collider observation needs the matching fixed root')
        poses = link_pose_map(a.ir)
        to_root = inverse(poses[welded])
        groups = [(welded, [(f'{link.name}/{g.name}', g, compose_static(compose_static(to_root, poses[link.name]), g.origin))
                            for link in a.ir.links for g in link.collisions])]
        if sum(bool(link.collisions) for link in a.ir.links) > 1:
            a.item('collision_filter', welded, 'unavailable',
                   detail='Newton static weld does not expose per-link cooked collision pairs')
    for name, expected in groups:
        native = model['geoms'].get(name, [])
        a.compare('collision_geometry.count', name, len(expected), len(native))
        if not native or not expected:
            continue
        if max(len(native), len(expected)) > 256:
            a.item('collision_geometry', name, 'unavailable', detail='too many shapes for unambiguous correspondence')
            continue
        want = [_pose_cloud(_cloud(g.geometry, out), pose.position, pose.quat)
                if not isinstance(g.geometry, Plane) else None for _, g, pose in expected]
        # Reuse decoded meshes within a link, then release them. The hull
        # probes below retain only positions, not scene meshes and materials.
        if hasattr(out, 'meshes'):
            out.meshes.clear()
        got = [_native_cloud(r) if r['type'] != 'plane' else None for r in native]
        def center_distance(u, v):
            if u is None or v is None:
                return 0. if u is None and v is None else 1e9
            return np.linalg.norm((u.min(0)+u.max(0))-(v.min(0)+v.max(0))) + np.linalg.norm(np.ptp(u, axis=0)-np.ptp(v, axis=0))
        for i,j in zip(*linear_sum_assignment([[center_distance(u,v) for v in got] for u in want])):
            u,v = want[i],got[j]
            subject, geom, pose = expected[i]
            if isinstance(geom.geometry, Plane):
                a.compare('collision_geometry.plane', subject, 'plane', native[j]['type'])
                if native[j]['type'] == 'plane':
                    a.compare('collision_geometry.plane_origin', subject, pose.position, native[j]['position'], atol=a.tol.position_m)
                    a.compare('collision_geometry.plane_normal', subject, rotation(pose.quat)[:,2].tolist(),
                              rotation(native[j]['quaternion'])[:,2].tolist(), atol=a.tol.rotation_rad)
                continue
            if v is None:
                a.item('collision_geometry', subject, 'unavailable', detail='native shape has no hull observation')
                continue
            try:
                h1,h2 = ConvexHull(u),ConvexHull(v)
            except QhullError:
                a.item('collision_geometry', subject, 'unavailable', detail='degenerate hull has no signed solid distance')
                continue
            a.compare('collision_geometry.volume', subject, h1.volume, h2.volume, rtol=a.tol.hull_volume_rtol, atol=1e-10)
            # Include both surfaces and interior/exterior probes. Interior
            # distances come from support planes; exterior probes use triangles.
            a.compare('collision_geometry.signed_distance', subject, 0., _hull_distance(u, v, h1, h2, seed),
                      atol=a.tol.hull_distance_m, detail='48 uniform probes plus up to 48 vertices from each convex hull')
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


def _closed_chain_sustained(a, subject, world, entity, q, projection, matrix, damping, stiffness,
                            friction, load, drive, reset, contacts):
    from ._closed_chain_probe import HOLD_SECONDS, anchor_residual

    # Integrate the same local ideal constraint model as the impulse check,
    # but hold the command and account for position feedback and spring force
    # as the generalized coordinates travel. All engines get the same horizon.
    n = 100
    h = HOLD_SECONDS / n
    inertia = projection.T @ matrix @ projection
    k = projection.T @ np.diag(stiffness) @ projection
    effective = inertia + h * (projection.T @ np.diag(damping) @ projection) + h*h*k
    col = {joint.name: i for i, joint in enumerate(a.ir.movable_joints)}
    anchor = anchor_residual(a.ir)
    def reference(force):
        displacement = np.zeros(len(col))
        velocity = np.zeros(len(col))
        for _ in range(n):
            impulse = projection.T @ (matrix @ velocity + h * (force - stiffness * displacement))
            velocity = _impulse_response(effective, projection, impulse, friction, h)
            displacement += h * velocity
        return displacement

    check = 'closed_chain_sustained'
    results = []
    for command in ((None, drive) if drive else (None,)):
        force = load.copy()
        if command:
            kind, column, delta, index, gain = command
            force[index] += delta * gain
            reset(kind, column, delta)
        else:
            reset()
        want = reference(force)
        if any(j.limits is not None and not j.limits.lower <= v <= j.limits.upper
               for j, v in zip(a.ir.movable_joints, q[0] + want)) or contacts(q + want)['active_pairs']:
            a.item(check, subject, 'unavailable', detail='canonical 100 ms hold reaches a stop or contact')
            return
        elapsed = world.world_timestep
        steps = round(HOLD_SECONDS / elapsed)
        if not steps or not np.isclose(steps * elapsed, HOLD_SECONDS):
            a.item(check, subject, 'unavailable', detail='native control interval cannot sample the 100 ms horizon')
            return
        for _ in range(steps):
            actual_elapsed = world.step()
            if not np.isclose(actual_elapsed, elapsed):
                a.item(check, subject, 'unavailable', detail='native hold advanced a different duration')
                return
            actual = _host_state(world, entity)[f.JOINT_POS]
            if not np.isfinite(actual).all():
                a.item(check, subject, 'failed', detail='non-finite native hold')
                return
            if contacts(actual)['active_pairs']:
                a.item(check, subject, 'unavailable', detail='native 100 ms hold reaches contact in the canonical geometry')
                return
        gap = float(np.max(np.linalg.norm(anchor(actual).reshape(-1, 3), axis=1)))
        affine = float(max((abs(actual[0, col[c.follower]] - c.offset -
                            (c.multiplier * actual[0, col[c.leader]] if c.leader is not None else 0.))
                            for c in a.ir.couplings), default=0.))
        got = actual[0] - q[0]
        results.append((want, got, gap, affine))
    # Test the no-command preload separately above, then compare the signed
    # command travel relative to the matched no-command hold (in every DOF).
    want, got, _, _ = results[-1]
    if drive:
        want, got = want - results[0][0], got - results[0][1]
    gap = max(result[2] for result in results)
    affine = max(result[3] for result in results)
    atol = a.tol.response_velocity * HOLD_SECONDS
    match = np.allclose(want, got, atol=atol, rtol=a.tol.response_rtol)
    resolved = np.any(abs(want) > atol) and np.any(abs(got) > atol)
    status = ('failed' if not match or gap > a.tol.position_m or affine > a.tol.limits else
              'passed' if resolved else 'unavailable')
    witness = dict(status=status, horizon_s=HOLD_SECONDS, expected_travel=want.tolist(), native_travel=got.tolist(),
                   max_point_gap_m=gap, max_affine_gap=affine,
                   native_endpoints=[(q[0] + r[1]).tolist() for r in results])
    a.evidence.setdefault(check, {})[subject] = witness
    a.item(check, subject, status, detail='100 ms constant command: full-DOF travel and terminal closure',
           expected=want.tolist(), actual=got.tolist(),
           tolerance={'absolute': atol, 'relative': a.tol.response_rtol, 'point_gap_m': a.tol.position_m,
                      'affine_gap': a.tol.limits})


def _loop_transient(a, check, subject, expected, observed, controls, detail):
    from ._closed_chain_probe import TRANSIENT_CAUSE

    atol, rtol = a.tol.response_velocity, a.tol.response_rtol
    match = next((setting for setting in ('rk4', 'rk4_near_hard')
                  if setting in controls and np.allclose(controls[setting], expected, atol=atol, rtol=rtol)), None)
    if match is not None and 'loaded' in controls and np.allclose(controls['loaded'], observed, rtol=1e-4, atol=1e-6):
        a.evidence.setdefault(TRANSIENT_CAUSE, {}).setdefault(check, {})[subject] = dict(
            matched_control=match, expected=expected.tolist(), observed=observed.tolist(),
            controls={key: values.tolist() for key, values in controls.items()})
        a.item(check, subject, 'unavailable', expected=expected.tolist(), actual=observed.tolist(),
               tolerance={'absolute': atol, 'relative': rtol}, category='approximated', cause=TRANSIENT_CAUSE,
               detail=f'{detail}; unverified closed-chain transient (matched native {match} control)')
    else:
        a.compare(check, subject, expected.tolist(), observed.tolist(), atol=atol, rtol=rtol, detail=detail)


def _step_response(a, world, entity, initial, configuration, effort, adapter, asset, *, host):
    from ._closed_chain_probe import linked_joints, native_integration_control
    from ._soft_equality_probe import reference

    a.evidence['transient_oracle'] = {'mode': 'hard_tangent'}
    ir = a.ir
    closure_drives = linked_joints(ir) if ir.loop_closures else set()
    drives = list(enumerate(ir.actuators))
    if not drives:
        a.item('actuator_response', entity, 'unavailable' if ir.loop_closures else 'skipped',
               detail='no scalar actuators to excite a point loop' if ir.loop_closures else 'no scalar actuators')
        return
    joints = ir.movable_joints
    if ir.loop_closures and not any(d.joint in closure_drives for _, d in drives):
        a.item('closed_chain_sustained', entity, 'unavailable', detail='no actuator drives a point-loop coordinate')
    if any(j.type not in SCALAR_JOINT_TYPES for j in joints):
        a.item('actuator_response', entity, 'unavailable',
               detail='small-signal oracle requires scalar joints; '
                      'cannot pin internal joints of the selected native model')
        return
    if any(loop.kind != 'point' for loop in ir.loop_closures):
        a.item('actuator_response', entity, 'unavailable', detail='closed-chain small-signal oracle supports only point loops')
        return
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
    prepared = configuration(projection)
    if prepared is None:
        return
    q, projection, contacts = prepared
    matrix = _inertial_matrix(ir, q, initial[f.ROOT_POSE])
    reduced = projection.T @ matrix @ projection
    if not reduced.size or np.linalg.matrix_rank(reduced) != projection.shape[1]:
        a.item('actuator_response', entity, 'unavailable', detail='canonical generalized inertia is singular')
        return
    damping = np.asarray([j.damping for j in joints], dtype=float)
    stiffness = np.asarray([j.stiffness for j in joints], dtype=float)
    friction = np.asarray([j.friction for j in joints], dtype=float)
    by_kind = {kind: [(k, d) for k, d in drives if d.kind == kind] for kind in ('position', 'velocity', 'effort')}
    baseline = {}
    for kind, entries in by_kind.items():
        baseline[kind] = np.asarray([[q[0, col[d.joint]] if kind == 'position' else 0. for _, d in entries]])
        if kind != 'effort':
            for _, d in entries:
                damping[col[d.joint]] += d.kd
                if kind == 'position':
                    stiffness[col[d.joint]] += d.kp

    oracle = reference(a, asset, world, adapter, entity, initial, host=host)
    canonical_rest = None

    def native_reference(kind=None, column=0, delta=0.):
        targets = np.zeros(len(drives))
        for k, entries in by_kind.items():
            if entries:
                targets[[i for i, _ in entries]] = baseline[k][0]
        if kind is not None:
            targets[by_kind[kind][column][0]] += delta
        return oracle.step(q, targets)

    def compare_soft(check, subject, hard, expected, actual, detail):
        a.evidence.setdefault('hard_tangent_transient', {}).setdefault(check, {})[subject] = {
            'expected': hard.tolist(), 'native': actual.tolist(),
            'within_tolerance': bool(np.allclose(actual, hard, atol=resolution, rtol=a.tol.response_rtol))}
        oracle.evidence.setdefault('responses', {}).setdefault(check, {})[subject] = {
            'expected': expected.tolist(), 'native': actual.tolist()}
        close = np.allclose(actual, expected, atol=resolution, rtol=a.tol.response_rtol)
        resolved = np.any(abs(expected) > resolution) and np.any(abs(actual) > resolution)
        status = 'failed' if not close else 'passed' if resolved else 'unavailable'
        a.item(check, subject, status, expected=expected.tolist(), actual=actual.tolist(),
               tolerance={'absolute': resolution, 'relative': a.tol.response_rtol},
               detail=detail if resolved else f'{detail}; full response below resolution')

    def reset(kind=None, column=0, delta=0.):
        world.write_state({entity: {f.JOINT_POS: q, f.JOINT_VEL: np.zeros_like(q)}})
        for k, entries in by_kind.items():
            if entries:
                target = baseline[k].copy()
                if k == kind:
                    target[0, column] += delta
                world.set_actuator_targets(entity, k, target, actuator_ids=[i for i, _ in entries])

    def step(kind=None, column=0, delta=0.):
        reset(kind, column, delta)
        controls = (native_integration_control(adapter, entity, joints, world.world_timestep)
                    if ir.loop_closures and oracle is None else {})
        elapsed = world.step()
        return _host_state(world, entity)[f.JOINT_VEL][0], elapsed, controls

    def sustained(subject, command=None):
        _closed_chain_sustained(a, subject, world, entity, q, projection, matrix, damping, stiffness,
                                friction, load, command, reset, contacts)

    # Determine the baseline once. Keep the response local: if the command
    # cannot overcome a dry-friction bound within this perturbation, the
    # probe has inadequate signal rather than evidence of a changed drive.
    rest, dt, rest_control = step()
    # First-order step with implicit damping on all independent coordinates.
    effective = reduced + dt * (projection.T @ np.diag(damping) @ projection)
    resolution = a.tol.response_velocity
    baseline_prediction = np.zeros(len(joints))
    preload = np.zeros(projection.shape[1])
    load = np.asarray([j.stiffness * (j.springref - value) for j, value in zip(joints, q[0])])
    for _, drive in drives:
        load[col[drive.joint]] += drive.effort_bias
    if ir.loop_closures or oracle is not None:
        preload = projection.T @ load
        baseline_prediction = _impulse_response(effective, projection, dt * preload, friction, dt)
    if oracle is not None:
        canonical_rest = native_reference()
    if (ir.loop_closures or oracle is not None) and any(j.stiffness for j in joints):
        # Gravity and initial velocity are zero. With position targets set to
        # q and velocity/effort targets zero, only authored biases and passive
        # preload drive the resting model. Don't subtract this check away.
        if oracle is not None:
            compare_soft('passive_spring_preload', entity, baseline_prediction, canonical_rest, rest,
                         'all DOFs; absolute zero-command baseline against pinned native MJCF')
        elif not np.allclose(baseline_prediction, rest, atol=resolution, rtol=a.tol.response_rtol):
            _loop_transient(a, 'passive_spring_preload', entity, baseline_prediction, rest, rest_control,
                            'all DOFs; zero-command baseline with authored springs and actuator biases')
        elif not np.any(abs(baseline_prediction) > resolution) or not np.any(abs(rest) > resolution):
            a.item('passive_spring_preload', entity, 'unavailable', expected=baseline_prediction.tolist(), actual=rest.tolist(),
                   tolerance={'resolution': resolution}, detail='projected spring preload is below the probe resolution')
        else:
            a.item('passive_spring_preload', entity, 'passed')
        if ir.loop_closures:
            sustained(entity)

    def response(index, torque):
        return _impulse_response(effective, projection, (preload + projection[index] * torque) * dt,
                                 friction, dt) - baseline_prediction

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
            if kind == 'velocity':
                limits = (d.velocity_limit, joint.limits.velocity if joint.limits else None)
                limit = min((v for v in limits if v is not None), default=np.inf)
                lo, hi = max(lo, -limit), min(hi, limit)
            sign = 1. if hi-x >= x-lo else -1.
            room = hi-x if sign > 0 else x-lo
            caps = (d.effort_limit, joint.limits.effort if joint.limits else None)
            cap = max(0., min((v for v in caps if v is not None), default=np.inf) - abs(d.effort_bias))
            delta = sign * min(span, room * .5, .1 * cap / abs(gain) if gain else np.inf)
            if room <= 0 or x < lo or x > hi or abs(delta) < 1e-8 or not np.any(projection[i]):
                a.item('actuator_response', d.name, 'unavailable', detail='no interior small-signal command or DOF')
                continue
            dv = response(i, gain * delta)
            probe = {}
            if abs(dv[i]) <= resolution:
                second = larger_command(delta, span, room, cap, gain)
                probe = {'initial_command_step': float(delta), 'initial_prediction': float(dv[i]),
                         'authored_friction': float(friction[i])}
                if second != delta:
                    delta = second
                    dv = response(i, gain * delta)
                    probe.update(retry_command_step=float(delta), retry_prediction=float(dv[i]))
                a.evidence.setdefault('actuator_probe_resolution', {})[d.name] = probe

            expected = float(dv[i])
            baseline_velocity, baseline_dt, baseline_control, before = rest, dt, rest_control, None
            if friction[i] > 0. and abs(expected) <= 1e-8:
                baseline_velocity, baseline_dt, baseline_control = step()
                before = effort()
            # Always observe the actual response, including when we cannot
            # resolve the prediction. Otherwise overpowered drives can vanish
            # from the audit rather than fail.
            observed, elapsed, controls = step(kind, column, delta)
            if not np.isclose(dt, elapsed, rtol=1e-6) or not np.isclose(dt, baseline_dt, rtol=1e-6):
                a.item('actuator_response', d.name, 'unavailable', detail='baseline and perturbed integrations advanced different durations')
                continue
            observed_delta = observed - baseline_velocity
            actual = float(observed_delta[i])
            if probe:
                probe['native_response'] = actual
            detail = f'{kind}, one control interval ({dt:g} s), command step {delta:g}; canonical M(q), drive gains and dry friction'
            after = effort() if before is not None else None
            if d.joint in closure_drives:
                sustained(d.name, (kind, column, delta, i, gain))
            if oracle is not None:
                compare_soft('actuator_response', d.name, dv,
                             native_reference(kind, column, delta) - canonical_rest, observed_delta,
                             f'{kind}, one {dt:g} s step, command step {delta:g}; pinned native MJCF, all DOFs')
                continue
            if ir.loop_closures and not np.allclose(dv, observed_delta, atol=resolution, rtol=a.tol.response_rtol):
                # Faults in passive coordinates (including a missing loop)
                # cannot be hidden by a coincidentally correct driven speed.
                diff = {setting: value - baseline_control[setting]
                        for setting, value in controls.items() if setting in baseline_control}
                _loop_transient(a, 'actuator_response', d.name, dv, observed_delta, diff,
                                f'{detail}; all DOFs in canonical order')
                continue
            finite = np.isfinite(expected) and np.isfinite(actual)
            if not finite:
                a.item('actuator_response', d.name, 'failed', expected=expected, actual=actual, detail='non-finite actuator response')
            elif abs(expected) <= resolution < abs(actual):
                a.item('actuator_response', d.name, 'failed', expected=expected, actual=actual,
                       tolerance={'resolution': resolution}, detail='resolved native response against a subresolution canonical prediction')
            elif abs(expected) > resolution and not np.isclose(expected, actual, atol=resolution, rtol=a.tol.response_rtol):
                # Resolve an out-of-tolerance discrepancy before treating a
                # weak native measurement as a coverage limit. In particular,
                # a dead drive must fail a sufficiently strong prediction.
                a.compare('actuator_response', d.name, expected, actual, atol=resolution, rtol=a.tol.response_rtol, detail=detail)
            elif abs(actual) <= resolution:
                deadband = measured_deadband(before, after, i, gain * delta,
                                             friction[i], expected, baseline_velocity[i], observed[i])
                if deadband is not None:
                    probe['native_deadband'] = deadband
                a.item('actuator_response', d.name, 'unavailable', expected=expected, actual=actual,
                       tolerance={'resolution': resolution},
                       detail=('native effort confirms the authored dry-friction deadband; transient response unresolved'
                               if deadband else 'native response below resolution at the bounded command step'),
                       category='approximated' if deadband else 'refused')
            else:
                a.compare('actuator_response', d.name, expected, actual, atol=resolution, rtol=a.tol.response_rtol, detail=detail)


def _actuator_probe(a, asset, world, initial, *, host, seed):
    from ._probe_configurations import CanonicalContacts, ProbeUnavailable, select_configuration

    entity = 'asset'
    adapter = world._composed_world

    def configuration(projection):
        evidence = a.evidence['actuator_probe_sampling'] = {}
        try:
            canonical = CanonicalContacts(asset, a.ir)
        except Exception as exc:
            a.item('actuator_response', entity, 'unavailable',
                   detail=f'canonical collision probe unavailable: {type(exc).__name__}: {exc}')
            return None
        evidence['collision_source'] = canonical.source

        def native(q):
            world.write_state({entity: {f.JOINT_POS: q, f.JOINT_VEL: np.zeros_like(q)}})
            return (adapter._loaded_parity(entity, 'contacts') if host is not None
                    else contact_evidence(adapter, entity))

        project = None
        if a.ir.loop_closures:
            from functools import partial

            from ._closed_chain_probe import point_loop_probe

            project = partial(point_loop_probe, a.ir, projection=projection, tolerance=min(a.tol.position_m, 1e-6))
        try:
            selected = select_configuration(a.ir, seed, canonical, native, evidence, project=project)
        except ProbeUnavailable as exc:
            a.item('actuator_response', entity, 'unavailable', detail=str(exc))
            return None
        q, tangent = (selected, projection) if project is None else selected
        a.evidence['actuator_probe_q'] = q[0].tolist()
        return q, tangent, canonical

    def effort():
        return adapter._loaded_parity(entity, 'effort') if host is not None else native_effort(adapter, entity)

    _step_response(a, world, entity, initial, configuration, effort, adapter, asset, host=host)


def _pin_identity(world):
    """Identify the native source and dependencies actually selected for physics."""
    from ._resources import source_fingerprint

    handle = world.physics_assets['asset']
    source = handle.provenance
    if (source is None or not source.native or source.target != 'mjcf' or source.resolved_path is None
            or handle.composition is not None or any(j.type not in SCALAR_JOINT_TYPES for j in handle.ir.movable_joints)):
        return None
    return (source.source_key, source.resolved_path, source_fingerprint(source.resolved_path, handle.ir))


def _pinned_actuator_probe(a, asset, backend, original, *, device, host, seed, clock, options):
    from .. import PhysicsSpec, RobotSpec, SceneSpec, make_world
    from ..conformance.scenes import initialize

    if original is None:
        a.item('actuator_response', 'asset', 'unavailable',
               detail='cannot identify the selected MJCF source for the isolated base pin')
        return
    a.evidence['actuator_probe_pin'] = {'mode': 'isolated_entity_root', 'source_match': False}
    scene = SceneSpec(clock.control_dt_s, robots=[RobotSpec('asset', asset, fixed_base=True)],
                      physics=PhysicsSpec(gravity=(0., 0., 0.)))
    audit_world = make_world(scene, physics=backend, device=device, physics_host=host, options=options)
    try:
        initialize(audit_world, seed=seed)
        clock.observe(audit_world, a.evidence['actuator_probe_pin'], host=host)
        if _pin_identity(audit_world) != original:
            a.item('actuator_response', 'asset', 'unavailable',
                   detail='isolated base pin did not retain the selected native physics source and dependencies')
            return
        # The MJCF-family adapters assemble the same part; fixed_base changes only its
        # outer placement from a free joint to mocap. Internal joints cannot be pinned here.
        a.evidence['actuator_probe_pin']['source_match'] = True
        _actuator_probe(a, asset, audit_world, _host_state(audit_world, 'asset'), host=host, seed=seed)
        clock.observe(audit_world, a.evidence['actuator_probe_pin'], host=host)
    finally:
        audit_world.close()


def _rigid_probe_options(backend, ir):
    # The actuator transient oracle uses ideal bounded dry friction. Use the
    # native unregularized friction pass where the MuJoCo rigid solver offers
    # it; this is a harness-only option, not a world default.
    has_dry_friction = any(joint.friction > 0 for joint in ir.movable_joints)
    if backend not in {'mujoco', 'mjwarp'} or not has_dry_friction:
        return {}
    return {'option': {'noslip_iterations': 3}}


def run_loaded(asset, backend, *, device=None, host=None, samples=4, seed=0, visual=False, tolerances=None):
    """Return JSON-safe evidence for one asset × backend; unavailable is never a pass."""
    from .. import ObjectSpec, PhysicsSpec, Pose, RobotSpec, SceneSpec, make_world
    from ..plugins import get_backend
    from ..remote.launch import HostCallUncertain
    from ..conformance.scenes import initialize
    from ._probe_clock import ProbeClock
    from ._probe_configurations import ProbeUnavailable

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
    # An isolated MJCF free joint or USD body uses the entity pose and twist.
    # Preserve its mobility when choosing the audit's scene placement.
    free_base = any(d.code in {'MJCF_FREE_BASE', 'USD_FREE_BASE'} for d in asset.diagnostics)
    scalar = (all(j.type in SCALAR_JOINT_TYPES for j in a.ir.movable_joints)
              and all(loop.kind == 'point' for loop in a.ir.loop_closures))
    movable_joints = asset.ir.movable_joints
    placement = Pose()
    kwargs = ({'robots': [RobotSpec('asset', asset, fixed_base=not free_base)]} if movable_joints
              else {'objects': [ObjectSpec('asset', asset, pose=placement, fixed=not free_base)]})
    world = None
    try:
        clock = ProbeClock.source(asset)
        a.evidence['timestep'] = asdict(clock)
        scene = SceneSpec(clock.control_dt_s, cameras=cams, physics=PhysicsSpec(gravity=(0., 0., 0.)), **kwargs)
        probe_options = _rigid_probe_options(backend, asset.ir)
        static = not movable_joints and not free_base
        if backend == 'mjx' and static and str(device).split(':', 1)[0] in {'cuda', 'gpu'}:
            # MJX-JAX cannot scan a zero-DoF model; native MJX-Warp can on CUDA.
            probe_options = {'adapter': {'impl': 'warp'}}
        if clock.timestep_s is not None:
            probe_options['timestep'] = clock.timestep_s
        world = make_world(scene, physics=backend, device=device, physics_host=host,
                           render_host=host if cams else None, options=probe_options)
        if probe_options:
            a.evidence['native_probe_options'] = probe_options
        initialize(world, seed=seed)
        clock.observe(world, a.evidence['timestep'], host=host)
        a.item('native_build',asset.name,'passed')
        state = _host_state(world, 'asset')
        a.evidence['configuration_sampling'] = {'count': samples, 'seed': seed}
        if asset.ir.provenance is not None:
            a.evidence['canonical'] = asdict(asset.ir.provenance)
        a.evidence['asset_selection'] = {key: values['asset'].to_metadata()
                                         for key, values in world.asset_report().items()
                                         if key != 'materials' and 'asset' in values}
        adapter = world._composed_world
        handle = world.physics_assets['asset']
        from ._probe_configurations import _blocking_source_losses

        # The reference itself may already be inexact before backend selection.
        collision_losses = (*_blocking_source_losses(asset), *_collision_transport_losses(handle))

        def read_model():
            model = {}
            try:
                model = adapter._loaded_parity('asset', 'model') if host is not None else snapshot(adapter, 'asset')
                return model
            finally:
                try:
                    _publication_evidence(a, handle, model, seed, assembled=asset.composition is not None,
                                          transport_losses=collision_losses)
                except Exception as exc:
                    a.evidence['publication_evidence_error'] = f'{type(exc).__name__}: {exc}'

        def observe():
            return adapter._loaded_parity('asset', 'poses') if host is not None else link_poses(adapter, 'asset')

        try:
            model = read_model()
        except HostCallUncertain:
            raise
        except Exception as exc:
            a.item('model', asset.name, 'unavailable', detail=f'{type(exc).__name__}: {exc}')
            model = {'unavailable': {'model': 'native snapshot unavailable'}}
        a.evidence['frame_source'] = 'native attachment transforms' if 'sites' in model else 'IR attachment offsets on native link poses'
        needs_pin = a.ir.actuators and scalar and free_base
        checks = [('model', lambda: _static(a, model, placement)),
                  ('collision_geometry', lambda: _collisions(a, model, seed, losses=collision_losses))]
        if 'welded_body' not in model:
            checks.insert(0, ('kinematics', lambda: _kinematics(a, world, 'asset', state, samples, seed, observe, model.get('sites'))))
        if not needs_pin:
            checks.append(('actuator_response', lambda: _actuator_probe(a, asset, world, state, host=host, seed=seed)))
        for name, check in checks:
            try:
                check()
            except HostCallUncertain:
                raise
            except Exception as exc:
                a.item(name,asset.name,'unavailable',detail=f'{type(exc).__name__}: {exc}')
        if not needs_pin and a.ir.actuators and scalar:
            # Also inspect after integration, when e.g. SolverMuJoCo has set
            # its effective native model timestep from NewtonManager's clock.
            clock.observe(world, a.evidence.setdefault('timestep_after_probe', {}), host=host)
        if visual:
            try:
                if not cams:
                    a.item('visual',asset.name,'unavailable',detail='renderer has no joint RGB/entity silhouette route')
                else:
                    if f.JOINT_POS in state:
                        world.write_state({'asset':{f.JOINT_POS:state[f.JOINT_POS]}})
                    from ._loaded_visual import collect

                    collect(a, world, state)
            except HostCallUncertain:
                raise
            except Exception as exc:
                a.item('visual',asset.name,'unavailable',detail=f'{type(exc).__name__}: {exc}')
        if needs_pin:
            if backend not in {'mujoco', 'mjwarp', 'mjx'}:
                a.item('actuator_response', 'asset', 'unavailable',
                       detail='no verified pin of the selected model for this backend')
                return a.result()
            try:
                original = _pin_identity(world)
                # Finish every other observation before releasing the host lease.
                world.close()
                world = None
                _pinned_actuator_probe(a, asset, backend, original, device=device, host=host, seed=seed,
                                       clock=clock, options=probe_options)
            except HostCallUncertain:
                raise
            except Exception as exc:
                a.item('actuator_response', asset.name, 'unavailable', detail=f'pinned probe build: {type(exc).__name__}: {exc}')
    except HostCallUncertain:
        raise
    except ProbeUnavailable as exc:
        a.item('physics_timestep', asset.name, 'unavailable', detail=str(exc))
    except Exception as exc:
        from ._parity_triage import classify_build

        detail = f'{type(exc).__name__}: {exc}'
        a.item('native_build', asset.name, 'failed', detail=detail, cause=classify_build(backend, detail))
    finally:
        if world is not None:
            world.close()
    return a.result()
