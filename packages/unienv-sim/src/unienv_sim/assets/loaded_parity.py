"""Audit an assembled simulator world against its canonical asset, not a re-imported file."""
from collections import Counter
from dataclasses import asdict, dataclass, replace
from itertools import combinations
from types import SimpleNamespace

import numpy as np

from ..state import fields as f
from ..state.kinematics import body_poses_from_joints, compose_pose
from ..state.layout import joint_reference_position, joint_slices, quaternion_slices
from ._actuator_probe import larger_command, measured_deadband, native_effort
from ._loaded_model import (array, contact_evidence, link_poses, neutralize_unprobed_drives, snapshot,
                            stepped_contact_evidence)
from ._release_joint_checks import JOINT_POSE_MISMATCH_M, JOINT_POSE_MISMATCH_RAD
from .importers.primitives import rotation
from .importers.mjcf import is_virtual_link
from .ir import MINIMAL_LINK_INERTIAL, Plane, SCALAR_JOINT_TYPES, TriangleMesh


@dataclass(frozen=True)
class ParityTolerances:
    position_m: float = 1e-4
    rotation_rad: float = 1e-3
    mass_kg: float = 1e-6
    inertia_kg_m2: float = 1e-10  # Absolute floor; inertia tolerance scales with the authored tensor.
    static_rtol: float = 1e-3
    limits: float = 1e-5
    hull_volume_rtol: float = .05
    hull_distance_m: float = .001
    response_rtol: float = .30
    response_velocity: float = .002
    silhouette_error: float = .12


def _audit_status(checks, items):
    """Derive the stock loaded-audit outcome from its check summary and findings."""
    if any(counts.get('failed', 0) > 0 for counts in checks.values()) or any(i['status'] == 'failed' for i in items):
        return 'failed'
    documented = sum(i['status'] == 'unavailable' and 'limitation' in i for i in items)
    if (any(i['status'] == 'unavailable' and 'limitation' not in i for i in items)
            or sum(counts.get('unavailable', 0) for counts in checks.values()) > documented):
        return 'incomplete'
    if documented:
        return 'passed_with_documented_gaps'
    return 'passed_with_approximation' if any(i['status'] == 'approximated' for i in items) else 'passed'


class Audit:
    def __init__(self, backend, ir, tolerances):
        self.backend, self.ir, self.tol = backend, ir, tolerances
        self.items, self.counts, self.evidence = [], Counter(), {}
        self.graft_contacts = None
        self.source = {x.name: asdict(x.source) for x in (*ir.links, *ir.joints, *ir.frames, *ir.actuators)
                       if x.source is not None}

    def item(self, check, subject, status, *, detail=None, expected=None, actual=None, tolerance=None, category=None,
             cause=None, decision=None, explanation=None, limitation=None, ledger_key=None):
        if limitation is not None and status != 'unavailable':
            raise ValueError('Documented observation limits apply only to unavailable observations')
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
            if ledger_key is not None:
                row['ledger_key'] = ledger_key
            if decision is not None:
                row['decision'] = decision.to_metadata()
            if explanation is not None:
                row['explanation'] = explanation
            self.items.append(row)

    def compare(self, check, subject, expected, actual, *, atol=0., rtol=0., detail=None, category=None, cause=None, canonical_rtol=False):
        if expected is None or actual is None or (isinstance(expected, str) or isinstance(actual, str)):
            close = expected == actual
        else:
            a, b = np.asarray(expected), np.asarray(actual)
            lhs, rhs = (b, a) if canonical_rtol else (a, b)
            close = a.shape == b.shape and np.isfinite(a).all() and np.isfinite(b).all() and np.allclose(lhs, rhs, atol=atol, rtol=rtol)
        self.item(check, subject, 'passed' if close else 'failed', detail=detail, expected=expected, actual=actual,
                  tolerance={'absolute': atol, 'relative': rtol}, category=category, cause=cause)

    def result(self):
        summary = {name: {status: n for (check, status), n in self.counts.items() if check == name}
                   for name in sorted({check for check, _ in self.counts})}
        return {'backend': self.backend, 'asset': self.ir.name,
                'status': _audit_status(summary, self.items),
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


def _simready_joint_poses(asset):
    """Identify source-authored hinge/slider children, not roots or arbitrary frames."""
    ir = asset.ir
    if (asset.manifest is None or asset.composition is not None or ir.provenance is None
            or ir.provenance.source_format != 'usd'):
        return {}
    from .manifest import read_local_package

    try:
        _, package = read_local_package(asset.manifest.path.parent)
    except FileNotFoundError:
        return {}
    package_id = package.get('id', '')
    attribution = package.get('attribution', {})
    source = attribution.get('original', '') if isinstance(attribution, dict) else ''
    if not (isinstance(package_id, str) and package_id.startswith(('objects/simready/', 'fixtures/simready/'))
            and isinstance(source, str) and source.startswith('https://huggingface.co/datasets/nvidia/simready-assets/')):
        return {}
    return {j.child: j for j in ir.joints if j.child != ir.root and j.source is not None
            and j.type in ('revolute', 'continuous', 'prismatic')}


def _kinematic_pose(a, name, want, got, configuration, joint=None, *, detail=None):
    position = float(np.linalg.norm(want[:3] - got[:3]))
    orientation = float(_angle(want[3:], got[3:]))
    position_tol, angle_tol = a.tol.position_m, a.tol.rotation_rad
    detail = detail or f'configuration {configuration}'
    if joint is not None:
        pivot = np.asarray(joint.pivot)
        want_anchor = want[:3] + rotation(want[3:]) @ pivot
        got_anchor = got[:3] + rotation(got[3:]) @ pivot
        anchor = float(np.linalg.norm(want_anchor - got_anchor))
        position_tol, angle_tol = JOINT_POSE_MISMATCH_M, JOINT_POSE_MISMATCH_RAD
        detail += f'; SimReady joint {joint.name}'
        a.compare('kinematics.joint_anchor', joint.name, 0., anchor, atol=position_tol, detail=f'{detail}; metres')
        # Passing comparisons normally keep only counts. Retain the raw measured
        # errors here, whether or not the release threshold was exceeded.
        a.evidence.setdefault('simready_joint_poses', []).append({
            'configuration': configuration, 'joint': joint.name, 'link': name,
            'anchor_error_m': anchor, 'position_error_m': position, 'orientation_error_rad': orientation,
            'position_tolerance_m': position_tol, 'orientation_tolerance_rad': angle_tol,
        })
    a.compare('kinematics.position', name, 0., position, atol=position_tol, detail=f'{detail}; metres')
    a.compare('kinematics.orientation', name, 0., orientation, atol=angle_tol, detail=f'{detail}; radians')


def _kinematics(a, world, entity, state, samples, seed, observe, model, *, joint_poses=None):
    sites = model.get('sites')
    joint_poses = joint_poses or {}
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
        q = actual.get(f.JOINT_POS, config)
        expected = body_poses_from_joints(ir, state[f.ROOT_POSE], config)
        if config.size:
            # The public state boundary may use a narrower dtype than the
            # generated samples. Compare against the nearest representable
            # request, not a larger tolerance for every joint. FK below still
            # measures link error against the original, unrounded request.
            want, measured = config[0], q[0]
            if np.issubdtype(measured.dtype, np.floating):
                want = want.astype(measured.dtype)
            aligned = _align_quaternion_signs(want, measured, orientations) if orientations else measured
            a.compare('joint_state', str(n), want.tolist(), aligned.tolist(), atol=a.tol.limits,
                      detail='equivalent quaternion signs are aligned before comparison' if orientations else None)
        links = {link.name: i for i, link in enumerate(ir.links)}
        if isinstance(poses, dict):
            poses = {i: np.asarray(poses[name]) for name, i in links.items() if name in poses}
        else:
            packed = np.asarray(poses)
            poses = {i: packed[:, i] for i in links.values()}
        rows = []
        for name, i in links.items():
            if i in poses:
                rows.append((name, expected[:, i], poses[i], joint_poses.get(name)))
            elif (name == ir.root and name in model.get('static_links', ())
                  and (link := ir.links[i]).source and link.source.element_path == '/'
                  and not (link.visuals or link.collisions or link.inertial)):
                # The synthetic USD scene origin is not a native actor. Its
                # moving child and every physical link still need readback.
                a.item('kinematics', name, 'skipped', detail='synthetic USD scene origin has no native actor')
            else:
                a.item('kinematics', name, 'unavailable', cause='native_observation_unavailable',
                       detail=f'configuration {n}; link has no native pose readback')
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
            if actual_link not in poses:
                a.item('kinematics.frame', fr.name, 'unavailable', cause='native_observation_unavailable',
                       detail=f'configuration {n}; parent link has no native pose readback')
                continue
            rows.append((fr.name, compose_pose(expected[:, i], local), compose_pose(poses[actual_link], actual_local), None))
        for name, want, got, joint in rows:
            _kinematic_pose(a, name, want[0], got[0], n, joint)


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


def _tensor_tolerance(tol, reference):
    # Use the scale of the whole authored tensor. Off-diagonal components
    # near zero can inherit errors from larger principal moments on rotation.
    return tol.inertia_kg_m2 + tol.static_rtol * float(np.max(np.abs(reference)))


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
    a.compare('inertia.mass', label, mass, observed['mass'], atol=a.tol.mass_kg, rtol=a.tol.static_rtol, canonical_rtol=True, detail=detail)
    a.compare('inertia.com', label, com.tolist(), observed['com'], atol=a.tol.position_m, detail=detail)
    a.compare('inertia.tensor', label, tensor.tolist(), observed['tensor'], detail=f'{detail}; about COM in root axes',
              atol=_tensor_tolerance(a.tol, tensor))


def _static(a, model, placement=None, *, joints=True):
    for feature, why in model.get('unavailable', {}).items():
        limitation = model.get('documented_unavailable', {}).get(feature)
        ledger_key = model.get('coverage_ledger', {}).get(feature)
        fallback = 'upstream_observation_unavailable' if limitation else 'coverage' if ledger_key else 'native_observation_unavailable'
        cause = model.get('unavailable_cause', {}).get(feature, fallback)
        a.item(feature, a.ir.name, 'unavailable', detail=why, cause=cause, limitation=limitation, ledger_key=ledger_key)
    frames = model.get('empty_frames')
    if frames is None:
        frames = {link.name for link in a.ir.links if not link.collisions}
    welded = model.get('welded_body')
    if welded is not None:
        _welded_aggregate(a, welded, placement)
    for link in a.ir.links:
        if welded is not None or 'inertia' in model.get('unavailable', {}) or 'model' in model.get('unavailable', {}):
            continue
        if link.name in model.get('static_links', ()):
            a.item('inertia', link.name, 'skipped', detail='static scenery has no dynamic mass tensor')
            continue
        observed = model.get('bodies', {}).get(link.name)
        i = link.inertial
        if i is None and observed is None and is_virtual_link(link.name):
            # The MJCF importer splits a multi-joint body into massless intermediate
            # links. A native MJCF loader keeps one body, which owns all the mass.
            a.item('inertia', link.name, 'skipped',
                   detail='MJCF multi-joint intermediate link has no native body; the authored body owns its mass')
            continue
        if i is None:
            if link.fixed_massless or link.name in frames:
                _massless_inertia(a, link.name, observed or {})
            continue
        if observed is None:
            a.item('inertia', link.name, 'failed', detail='link missing from native mass mapping')
            continue
        a.compare('inertia.mass', link.name, i.mass, observed['mass'], atol=a.tol.mass_kg,
                  rtol=a.tol.static_rtol, canonical_rtol=True)
        a.compare('inertia.com', link.name, i.com, observed['com'], atol=a.tol.position_m, rtol=a.tol.static_rtol)
        x,y,z,xy,xz,yz = i.inertia
        reference = np.asarray([[x,xy,xz],[xy,y,yz],[xz,yz,z]])
        atol = _tensor_tolerance(a.tol, reference)
        native = np.asarray(observed['tensor'])
        explanation = None
        if native.shape == reference.shape and not np.allclose(reference, native, atol=atol, rtol=0.):
            explanation = (_unspecified_usd_inertia(model, link, reference, native)
                           or _newton_inertia_approximation(model, link, reference, native))
        if explanation is None:
            a.compare('inertia.tensor', link.name, reference.tolist(), observed['tensor'],
                      atol=atol, detail='tensor about COM in the link frame')
        else:
            cause, detail, evidence = explanation
            a.item('inertia.tensor', link.name, 'approximated' if evidence['prediction'] is not None else 'unavailable',
                   cause=cause, detail=detail, explanation=evidence,
                   expected=reference.tolist(), actual=observed['tensor'], tolerance={'absolute': atol, 'relative': 0.})
    if not joints:
        return
    for j in a.ir.movable_joints:
        if j.type not in ('revolute','continuous','prismatic'):
            continue
        if a.backend in ('mujoco', 'ovphysx') and 'joint_friction' not in model.get('unavailable', {}):
            observed = model.get('joint_friction', {}).get(j.name)
            if observed is None:
                a.item('joint_friction', j.name, 'unavailable', detail='no native scalar friction observation')
            else:
                units = 'N' if j.type == 'prismatic' else 'N*m'
                a.compare('joint_friction', j.name, [j.friction, j.friction], observed, atol=1e-7,
                          rtol=a.tol.static_rtol, detail=f'native static and dynamic Coulomb efforts ({units})')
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


def _selected_native_source_losses(handle, prefix=''):
    """Walk only files consumed by the loaded physics realization."""
    composition = handle.composition
    if composition is not None and composition.realization == 'verbatim':
        for name, part in composition.parts.items():
            yield from _selected_native_source_losses(part, f'{prefix}{name}/')
    elif handle.native and (composition is None or composition.realization == 'supplied'):
        for loss in handle.input_loss.entries:
            yield replace(loss, item=f'{prefix}{loss.item}') if prefix else loss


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


def _same_representation(canonical, selected):
    if canonical is selected:
        return True

    from ._resources import replace_ir

    # The native transport often rebuilds the link/geom records but keeps
    # their immutable meshes. In a pairwise comparison those identical fields
    # cannot distinguish the two representations. Elide them from *both*
    # hash inputs, without changing the public digest or ignoring resources,
    # topology, dynamics, or any independently loaded geometry.
    empty = TriangleMesh((), ())

    def shared_geometry(a, b):
        if len(a) != len(b):
            return a, b
        common = {i for i, (x, y) in enumerate(zip(a, b))
                  if x.geometry is y.geometry and isinstance(x.geometry, TriangleMesh)}
        if not common:
            return a, b

        def elide(geoms):
            return tuple(replace(g, geometry=empty) if i in common else g for i, g in enumerate(geoms))

        return elide(a), elide(b)

    if len(canonical.links) == len(selected.links):
        left, right, changed = [], [], False
        for a, b in zip(canonical.links, selected.links):
            av, bv = shared_geometry(a.visuals, b.visuals)
            ac, bc = shared_geometry(a.collisions, b.collisions)
            if av is not a.visuals or ac is not a.collisions:
                a, b = replace(a, visuals=av, collisions=ac), replace(b, visuals=bv, collisions=bc)
                changed = True
            left.append(a)
            right.append(b)
        if changed:
            canonical = replace_ir(canonical, links=tuple(left))
            selected = replace_ir(selected, links=tuple(right))
    return canonical.content_hash() == selected.content_hash()


def _selected_ir(handle):
    """Compare the selected source at the same package size as the canonical IR."""
    from .asset import Asset

    asset = getattr(handle, '_asset', None)
    selected = handle.selected_part_ir()
    return asset._at_package_size(selected) if isinstance(asset, Asset) else selected


def _publication_evidence(a, handle, model, seed, *, assembled, transport_losses=()):
    if assembled:
        a.evidence['realization'] = model.get('realization') or {
            'status': 'not_run', 'reason': 'adapter did not report check_realization'}
        if selection := model.get('composition_selection'):
            a.evidence.setdefault('asset_selection', {})[f'{a.backend}:physics'] = selection

        if getattr(handle, 'composition', None) is not None:
            a.evidence['part_selections'] = list(_publication_part_selections(handle, {link.name: link.name for link in a.ir.links}))

    selected = _selected_ir(handle)
    if a.ir.scene_base is None and (base := selected.standalone_scene_base) is not None and any(
            joint.name == base.name and joint.type == 'fixed' for joint in a.ir.joints):
        selected = selected.with_pinned_scene_base()
    if _same_representation(a.ir, selected):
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


def _canonical_mjcf_pairs(asset):
    """Read only canonical native pair identities. Never derive them from the loaded model."""
    from .overrides import disables_colliders

    if recipe := asset.composition:
        for name, part in recipe.parts.items():
            prefix = '' if name == recipe.root else next(m.prefix for m in recipe.mounts if m.child == name)
            # An attachment's world body is the canonical mounted root.
            for a, ga, b, gb in _canonical_mjcf_pairs(part):
                if disables_colliders(asset.overrides):
                    raise ValueError('exact native pair identities are unavailable after collider overrides')
                yield prefix + a, prefix + ga, prefix + b, prefix + gb
        return
    source = asset._imports.get(asset._canonical)
    if source is None or not any(e.feature == 'explicit_contact_pair' for e in source.loss.entries):
        return
    import mujoco

    from ._soft_equality_probe import _verify_leaf

    if disables_colliders(asset.overrides):
        raise ValueError('exact native pair identities are unavailable after collider overrides')
    path = asset._canonical_path
    _verify_leaf(asset, path)
    model = mujoco.MjModel.from_xml_path(str(path))
    _verify_leaf(asset, path)
    for a, b in zip(model.pair_geom1, model.pair_geom2):
        yield (model.body(int(model.geom_bodyid[a])).name, model.geom(int(a)).name,
               model.body(int(model.geom_bodyid[b])).name, model.geom(int(b)).name)


def _pair_ids(rows):
    # Internal identity includes both owners, so the same geometry label on
    # different links is never mistaken for the original endpoint.
    return sorted(tuple(sorted(((a, ga), (b, gb)))) for a, ga, b, gb in rows)


def _compare_pair_ids(a, check, rows, observed, detail):
    # Normalize decoded lists from hosting and native tuples to the same form.
    want, got = (sorted(tuple(sorted(map(tuple, pair))) for pair in values) for values in (rows, observed))
    a.item(check, a.ir.name, 'passed' if want == got else 'failed', detail=detail, expected=want, actual=got)


def _hull_shape(cloud):
    """Hull corners and cube-root hull volume (m) of a collider point cloud.

    Canonical clouds are dense surface samples while native ones are often
    just hull vertices; comparing their corners makes the two samplings
    comparable. A flat or degenerate cloud keeps its points and has size 0.
    """
    from scipy.spatial import ConvexHull, QhullError

    if cloud is None:
        return None
    try:
        hull = ConvexHull(cloud)
    except (QhullError, ValueError):
        return cloud, 0.
    return cloud[hull.vertices], float(hull.volume) ** (1 / 3)


def _correspondence_cost(u, v, shape_u=None, shape_v=None):
    """Assignment cost between a canonical and a native collider point cloud.

    Bounding-box centre and extent alone tie for congruent pieces with equal
    boxes (e.g. two crossed diagonal braces), and the assignment may then swap
    them. Near-coincident boxes are disambiguated by the symmetric mean
    nearest-point distance between the clouds. Given ``_hull_shape`` results,
    that distance is between hull corners, not between a dense sampling and a
    sparse one (which penalised the right pair of a laptop lid shell and
    panel), and pieces of different solid volume also cost their size
    difference.
    """
    if u is None or v is None:
        return 0. if u is None and v is None else 1e9
    cost = (np.linalg.norm((u.min(0)+u.max(0))-(v.min(0)+v.max(0)))
            + np.linalg.norm(np.ptp(u, axis=0)-np.ptp(v, axis=0)))
    if shape_u is not None and shape_v is not None:
        (u, size_u), (v, size_v) = shape_u, shape_v
        cost += abs(size_u - size_v)
    if cost < .01:
        from scipy.spatial import cKDTree

        cost += max(cKDTree(v).query(u)[0].mean(), cKDTree(u).query(v)[0].mean())
    return cost


def _named_collider_pairs(names, native):
    """Mutually unique MJCF export names on one link, before any slots are removed."""
    rows = [(j, row['native_name']) for j, row in enumerate(native) if row.get('native_name')]
    if not rows:
        return
    from .exporters.mjcf import collision_name_pattern

    # A decomposition can repeat a suffix, and a geom name can itself
    # contain collision_<index>_. Count matches in *both* directions.
    matches = []
    for i, name in enumerate(names):
        pattern = collision_name_pattern(name)
        matches.extend((i, j) for j, raw in rows if pattern.fullmatch(raw))
    by_slot = Counter(i for i, _ in matches)
    by_row = Counter(j for _, j in matches)
    for i, j in matches:
        if by_slot[i] == by_row[j] == 1:
            yield i, j


def _collisions(a, model, seed, *, losses=(), asset=None, sdf=None, native_explicit_pairs=None):
    canonical_pairs = ()
    if asset is not None and 'explicit_pairs' in model:
        try:
            canonical_pairs = tuple(_canonical_mjcf_pairs(asset))
        except (ValueError, OSError) as exc:
            a.item('collision_filter.explicit_pairs', a.ir.name, 'unavailable',
                   detail=f'canonical MJCF pairs: {exc}')
        else:
            want, got = _pair_ids(canonical_pairs), _pair_ids(model['explicit_pairs'])
            if want or got:
                _compare_pair_ids(a, 'collision_filter.explicit_pairs', want, got,
                                  'exact native explicit geom pair identities, independent of collision masks')
    if (native_explicit_pairs is not None and any(loss.feature == 'explicit_contact_pair' for loss in losses)
            and (asset.composition is None or all(e.feature == 'explicit_contact_pair' for e in losses))
            and native_explicit_pairs()):
        losses = tuple(loss for loss in losses if loss.feature != 'explicit_contact_pair')
        if not losses:
            return  # Native geometry and pair parameters were both measured, not inferred from the IR.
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
            a.item('collision_geometry', name, 'unavailable', cause='oracle_geometry_budget',
                   detail='too many shapes for unambiguous correspondence')
            continue
        want = [_pose_cloud(_cloud(g.geometry, out), pose.position, pose.quat)
                if not isinstance(g.geometry, Plane) else None for _, g, pose in expected]
        # Reuse decoded meshes within a link, then release them. The hull
        # probes below retain only positions, not scene meshes and materials.
        if hasattr(out, 'meshes'):
            out.meshes.clear()
        got = [_native_cloud(r) if r['type'] != 'plane' else None for r in native]
        # Match any unavailable native representation by its original geom
        # identity before assigning other hulls geometrically. Otherwise an
        # omitted shape can steal the correspondence of a measurable one.
        slots = {geom.name: i for i, (_, geom, _) in enumerate(expected)}
        canonical_slots = {}
        for j, shape in enumerate(native):
            if (sdf_id := shape.get('sdf_collider')) is not None and sdf is not None:
                if sdf_id[0] == name and sdf_id[1] in slots:
                    canonical_slots[slots[sdf_id[1]]] = j
            elif 'canonical_slot' in shape:
                canonical_slots[shape['canonical_slot']] = j
        reserved = set(canonical_slots.values())
        for i, j in _named_collider_pairs((geom.name for _, geom, _ in expected), native):
            if i not in canonical_slots and j not in reserved:
                canonical_slots[i] = j
        decided = [(i, canonical_slots[i]) for i in range(len(expected)) if i in canonical_slots]
        used_i, used_j = ({i for i, _ in decided}, {j for _, j in decided})
        unmatched_i = [i for i in range(len(want)) if i not in used_i]
        unmatched_j = [j for j in range(len(got)) if j not in used_j]
        if unmatched_i and unmatched_j:
            shape_i = {i: _hull_shape(want[i]) for i in unmatched_i}
            shape_j = {j: _hull_shape(got[j]) for j in unmatched_j}
            decided.extend((unmatched_i[i], unmatched_j[j]) for i, j in zip(*linear_sum_assignment(
                [[_correspondence_cost(want[i], got[j], shape_i[i], shape_j[j]) for j in unmatched_j]
                 for i in unmatched_i])))
        for i,j in decided:
            u,v = want[i],got[j]
            subject, geom, pose = expected[i]
            if sdf is not None and (name, geom.name) in sdf:
                from ._kit_sdf import bounded_witness

                row = native[j].get('sdf_witness')
                if row is not None and native[j].get('sdf_collider') == [name, geom.name]:
                    row = dict(row, shape=native[j]['shape_path'])
                    a.evidence.setdefault('kit_sdf', {})[subject] = row
                okay = (row is not None and native[j].get('sdf_collider') == [name, geom.name]
                        and bounded_witness(row, sdf[name, geom.name], a.tol.hull_distance_m, a.tol.hull_volume_rtol))
                a.item('collision_geometry.sdf', subject, 'passed' if okay else 'failed',
                       detail='signed distances and paired volume from the live GPU SDF of the pinned convex hull',
                       expected=sdf[name, geom.name], actual=row)
                continue
            if native[j].get('sdf_witness') is not None:
                a.item('collision_geometry.sdf', subject, 'failed', detail='unexpected native Kit SDF collider')
                continue
            limitation = native[j].get('observation_limit')
            if limitation:
                a.item('collision_geometry', subject, 'unavailable', cause='upstream_observation_unavailable',
                       detail='RepX contains this shape and its filter data but no solver geometry',
                       limitation=f'docs/backends/upstream/isaaclab.yaml:{limitation}')
                continue
            if isinstance(geom.geometry, Plane):
                a.compare('collision_geometry.plane', subject, 'plane', native[j]['type'])
                if native[j]['type'] == 'plane':
                    a.compare('collision_geometry.plane_origin', subject, pose.position, native[j]['position'], atol=a.tol.position_m)
                    a.compare('collision_geometry.plane_normal', subject, rotation(pose.quat)[:,2].tolist(),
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
            metrics = (('volume', h1.volume, h2.volume, 1e-10, a.tol.hull_volume_rtol, None),
                       ('signed_distance', 0., distance, a.tol.hull_distance_m, 0.,
                        '48 uniform probes plus up to 48 vertices from each convex hull'))
            cooking = None
            if (a.backend == 'isaaclab' and model.get('collision_source') == 'PhysX RepX'
                    and (abs(h1.volume - h2.volume) > volume_gate or distance > a.tol.hull_distance_m)):
                cooking = _physx_cooking_loss(geom, native[j], h1, h2)
            for metric, target, actual, atol, rtol, detail in metrics:
                check = f'collision_geometry.{metric}'
                if cooking and abs(target - actual) > atol + rtol * abs(target):
                    cause, reason, evidence = cooking
                    a.item(check, subject, 'approximated', expected=target, actual=actual,
                           tolerance={'absolute': atol, 'relative': rtol}, cause=cause, detail=reason,
                           explanation=dict(evidence, canonical_volume_m3=h1.volume, cooked_volume_m3=h2.volume,
                                            signed_distance_m=distance, residual=actual-target))
                else:
                    a.compare(check, subject, target, actual, atol=atol, rtol=rtol, detail=detail, canonical_rtol=True)
    if 'filters' not in model:
        return
    rules = a.ir.collision_filter
    excluded = {frozenset(pair) for pair in rules.exclude_pairs}
    parent = {frozenset((j.parent,j.child)) for j in a.ir.joints}
    groups = {frozenset(pair) for pair in rules.group_exclusions}
    by_name = {link.name:link for link in a.ir.links}
    native = {frozenset((u,v)): value for u,v,value in model['filters']}
    explicit = {frozenset((u, v)) for u, _, v, _ in canonical_pairs}
    def names(link, geom):
        return set(geom.groups) | {g for g,members in rules.groups.items() if link in members or f'{link}/{geom.name}' in members}
    for u,v in combinations([l.name for l in a.ir.links if l.collisions],2):
        pair = frozenset((u,v))
        eligible = pair in explicit or pair not in excluded and (rules.parent_child_collisions or pair not in parent) and any(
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


def _has_contact(observation):
    return bool(observation and (observation.get('active_pairs') or observation.get('active_contacts')
                                 or observation.get('net_normal_force_n') or observation.get('strongest_contacts')))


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


def _closed_chain_sustained(a, subject, world, entity, q, projection, matrix, damping, stiffness,
                            friction, load, drive, reset, contacts, stepped_contacts):
    from ._closed_chain_probe import HOLD_SECONDS, anchor_residual

    # Integrate the same local ideal constraint model as the impulse check,
    # but hold the command and account for position feedback and spring force
    # as the generalized coordinates travel. All engines get the same horizon.
    n = 100
    h = HOLD_SECONDS / n
    inertia = projection.T @ matrix @ projection
    k = projection.T @ np.diag(stiffness) @ projection
    effective = inertia + h * (projection.T @ damping @ projection) + h*h*k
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
            a.item(check, subject, 'unavailable', cause='coverage', detail='canonical 100 ms hold reaches a stop or contact')
            return
        elapsed = world.world_timestep
        steps = round(HOLD_SECONDS / elapsed)
        if not steps or not np.isclose(steps * elapsed, HOLD_SECONDS):
            a.item(check, subject, 'unavailable', cause='coverage', detail='native control interval cannot sample the 100 ms horizon')
            return
        for _ in range(steps):
            actual_elapsed = world.step()
            if not np.isclose(actual_elapsed, elapsed):
                a.item(check, subject, 'unavailable', cause='coverage', detail='native hold advanced a different duration')
                return
            actual = _host_state(world, entity)[f.JOINT_POS]
            if not np.isfinite(actual).all():
                a.item(check, subject, 'failed', detail='non-finite native hold')
                return
            if _has_contact(stepped_contacts()) or contacts(actual)['active_pairs']:
                a.item(check, subject, 'unavailable', cause='coverage', detail='native 100 ms hold reaches measured native or canonical contact')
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
    a.item(check, subject, status, cause='coverage' if status == 'unavailable' else None,
           detail='100 ms constant command: full-DOF travel and terminal closure',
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


def _held_response(a, name, dt, delta, rollout, *, driven, soft):
    """Retry only unresolved, in-tolerance steps; never search for an agreeing horizon."""
    from ._probe_configurations import ProbeUnavailable

    cap = min(25, int(.05 / dt + 1e-9))
    atol, rtol = a.tol.response_velocity, a.tol.response_rtol
    row = a.evidence.setdefault('actuator_probe_horizon', {})[name] = dict(
        command_step=float(delta), cap_steps=cap, timestep_s=dt, resolution=atol, required_ratio=2.)
    # The native world cannot step two trajectories concurrently. Save the
    # undriven trace, including where it first ceases to be admissible.
    baseline = []
    blocked = 'no further step inside the 50 ms cap'
    try:
        baseline.extend(rollout(False, cap))
    except ProbeUnavailable as exc:
        blocked = str(exc)
    try:
        for n, ((ref0, v0), (ref, v)) in enumerate(zip(baseline, rollout(True, len(baseline))), 1):
            expected, actual = ref - ref0, v - v0
            if not np.isfinite(expected).all() or not np.isfinite(actual).all():
                a.item('actuator_response', name, 'failed', detail='non-finite held actuator response')
                return
            if driven is not None:
                expected, actual = expected[driven], actual[driven]
            ratios = [float(np.max(np.abs(x)) / atol) for x in (expected, actual)]
            row.update(steps=n, horizon_s=n * dt, expected=expected.tolist(), actual=actual.tolist(),
                       reference_ratio=ratios[0], native_ratio=ratios[1])
            if n == 1:
                row.update(first_reference_ratio=ratios[0], first_native_ratio=ratios[1])
                continue
            if min(ratios) < 2. and n < cap:
                continue
            # Keep the original relative-tolerance operand for each oracle.
            lhs, rhs = (actual, expected) if soft else (expected, actual)
            close = np.allclose(lhs, rhs, atol=atol, rtol=rtol)
            status = 'failed' if not close else 'passed' if min(ratios) >= 2. else 'unavailable'
            detail = f'held command, {n} steps ({n * dt:g} s)'
            if status == 'unavailable':
                detail += '; response below resolution margin at cap'
            a.item('actuator_response', name, status, cause='coverage' if status == 'unavailable' else None,
                   expected=row['expected'], actual=row['actual'], detail=detail,
                   tolerance={'absolute': atol, 'relative': rtol, 'resolution': atol})
            return
    except ProbeUnavailable as exc:
        blocked = str(exc)
    a.item('actuator_response', name, 'unavailable', cause='coverage', detail=blocked)


def _step_response(a, world, entity, initial, configuration, effort, adapter, asset, *, host,
                   stepped_contacts, neutralize, isolated_root_pin=False):
    from ._closed_chain_probe import linked_joints, native_integration_control
    from ._probe_configurations import ProbeUnavailable, _has_active_limits
    from ._soft_equality_probe import reference

    a.evidence['transient_oracle'] = {'mode': 'hard_tangent'}
    ir = a.ir
    closure_drives = linked_joints(ir) if ir.loop_closures else set()
    drives = list(enumerate(ir.actuators))
    if not drives:
        a.item('actuator_response', entity, 'unavailable' if ir.loop_closures else 'skipped',
               cause='coverage' if ir.loop_closures else None,
               detail='no scalar actuators to excite a point loop' if ir.loop_closures else 'no scalar actuators')
        return
    joints = ir.movable_joints
    if ir.loop_closures and not any(d.joint in closure_drives for _, d in drives):
        a.item('closed_chain_sustained', entity, 'unavailable', cause='coverage', detail='no actuator drives a point-loop coordinate')
    if any(j.type not in SCALAR_JOINT_TYPES for j in joints):
        a.item('actuator_response', entity, 'unavailable',
               detail='small-signal oracle requires scalar joints; '
                      'cannot pin internal joints of the selected native model')
        return
    if any(loop.kind != 'point' for loop in ir.loop_closures):
        a.item('actuator_response', entity, 'unavailable', cause='coverage', detail='closed-chain small-signal oracle supports only point loops')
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
    by_kind = {kind: [(k, d) for k, d in drives if d.kind == kind] for kind in ('position', 'velocity', 'effort')}
    def command(q, kind=None, column=0, delta=0.):
        world.write_state({entity: {f.JOINT_POS: q, f.JOINT_VEL: np.zeros_like(q)}})
        for k, entries in by_kind.items():
            if entries:
                target = np.asarray([[q[0, col[d.joint]] if k == 'position' else 0. for _, d in entries]])
                if k == kind:
                    target[0, column] += delta
                world.set_actuator_targets(entity, k, target, actuator_ids=[i for i, _ in entries])

    try:
        oracle = reference(a, asset, world, adapter, entity, initial, host=host, isolated_root_pin=isolated_root_pin)
    except ProbeUnavailable as exc:
        a.item('actuator_response', entity, 'unavailable', cause='coverage', detail=str(exc))
        return
    hard_tree = not ir.loop_closures and oracle is None
    if hard_tree and a.backend in ('genesis', 'isaaclab-newton') and (ir.couplings or any(j.friction for j in joints)):
        a.item('actuator_response.impedance', entity, 'unavailable', cause='upstream_observation_unavailable',
               detail='No public readback of same-pose live constraint impedance',
               limitation=f'docs/backends/upstream/{a.backend}.yaml:asset_parity.live_constraint_rows')
    prepared = configuration(projection, command, hard_tree)
    if prepared is None:
        return
    q, projection, contacts, same_q, native_drives, trial = prepared
    if native_drives:
        a.evidence['actuator_probe_native_baseline'] = native_drives
        if native_drives['unresolved']:
            a.item('actuator_response', entity, 'unavailable', cause='oracle_unrepresented_native_drive',
                   actual=native_drives['unresolved'], detail='native-only drive has no verifiable neutral baseline')
            return
        if native_drives['neutralized']:
            a.item('actuator_response.native_only', entity, 'unavailable', cause='canonical_representation_gap',
                   actual=[d['name'] for d in native_drives['neutralized']],
                   detail='native-only tendon commands set to the audit neutral baseline; no canonical drive to compare')
    matrix = _inertial_matrix(ir, q, initial[f.ROOT_POSE])
    reduced = projection.T @ matrix @ projection
    if not reduced.size or np.linalg.matrix_rank(reduced) != projection.shape[1]:
        a.item('actuator_response', entity, 'unavailable', cause='coverage', detail='canonical generalized inertia is singular')
        return
    damping = np.asarray([j.damping for j in joints], dtype=float)
    stiffness = np.asarray([j.stiffness for j in joints], dtype=float)
    friction = np.asarray([j.friction for j in joints], dtype=float)
    passive_damping = damping.copy()
    baseline = {}
    for kind, entries in by_kind.items():
        baseline[kind] = np.asarray([[q[0, col[d.joint]] if kind == 'position' else 0. for _, d in entries]])
        if kind != 'effort':
            for _, d in entries:
                damping[col[d.joint]] += d.kd
                if kind == 'position':
                    stiffness[col[d.joint]] += d.kp

    damping = np.diag(damping)
    if native_drives:
        for term in native_drives['native_tendon_damping']:
            direction = np.zeros(len(joints))
            for joint, coeff in term['terms'].items():
                direction[col[joint]] = coeff
            canonical_directions = []
            for tendon in ir.tendons:
                ref = np.zeros(len(joints))
                for joint, coeff in tendon.joints:
                    ref[col[joint]] += coeff
                canonical_directions.append(ref)
            if not any(np.linalg.norm(ref) and np.allclose(direction, (direction @ ref) / (ref @ ref) * ref,
                                                           atol=1e-9, rtol=1e-7) for ref in canonical_directions):
                a.item('actuator_response', term['name'], 'unavailable', cause='oracle_unrepresented_native_drive',
                       detail='native-only tendon damping does not follow a canonical fixed tendon')
                return
            damping += term['rate'] * np.outer(direction, direction)
    regularization = (same_q or {}).get('regularization') if hard_tree else None
    control = (same_q or {}).get('integrator_control') if hard_tree else None
    explain = None
    if regularization and regularization['jacobian']:
        from unienv_sim_mujoco._parity import authored_rows

        authored = authored_rows(ir, q[0], np.asarray(initial[f.ROOT_POSE])[0], fixed=world.scene.robots[0].fixed_base)
        impedance = _compare_impedance(authored, regularization)
        a.evidence['actuator_probe_impedance'] = {'native': regularization, 'authored': authored, 'comparison': impedance}
        if impedance['verified']:
            explain = _regularized_response(regularization, matrix, damping, friction, projection, passive_damping=passive_damping)
    canonical_rest = None

    def native_targets(kind=None, column=0, delta=0.):
        targets = np.zeros(len(drives))
        for k, entries in by_kind.items():
            if entries:
                targets[[i for i, _ in entries]] = baseline[k][0]
        if kind is not None:
            targets[by_kind[kind][column][0]] += delta
        return targets

    def compare_soft(check, subject, hard, expected, actual, detail):
        a.evidence.setdefault('hard_tangent_transient', {}).setdefault(check, {})[subject] = {
            'expected': hard.tolist(), 'native': actual.tolist(),
            'within_tolerance': bool(np.allclose(actual, hard, atol=resolution, rtol=a.tol.response_rtol))}
        oracle.evidence.setdefault('responses', {}).setdefault(check, {})[subject] = {
            'expected': expected.tolist(), 'native': actual.tolist()}
        close = np.allclose(actual, expected, atol=resolution, rtol=a.tol.response_rtol)
        resolved = np.any(abs(expected) > resolution) and np.any(abs(actual) > resolution)
        status = 'failed' if not close else 'passed' if resolved else 'unavailable'
        a.item(check, subject, status, cause='coverage' if status == 'unavailable' else None,
               expected=expected.tolist(), actual=actual.tolist(),
               tolerance={'absolute': resolution, 'relative': a.tol.response_rtol},
               detail=detail if resolved else f'{detail}; full response below resolution')

    def reset(kind=None, column=0, delta=0.):
        command(q, kind, column, delta)
        if native_drives and native_drives['neutralized']:
            current = neutralize()
            if current is None or current['unresolved'] or current['neutralized'] != native_drives['neutralized']:
                raise ValueError('native-only drive lost a verifiable neutral baseline')

    def step(kind=None, column=0, delta=0.):
        reset(kind, column, delta)
        controls = (native_integration_control(adapter, entity, joints, world.world_timestep)
                    if ir.loop_closures and oracle is None else {})
        elapsed = world.step()
        return _host_state(world, entity)[f.JOINT_VEL][0], elapsed, controls, stepped_contacts()

    def sustained(subject, command=None):
        _closed_chain_sustained(a, subject, world, entity, q, projection, matrix, damping, stiffness,
                                friction, load, command, reset, contacts, stepped_contacts)

    # Determine the baseline once. Keep the response local: if the command
    # cannot overcome a dry-friction bound within this perturbation, the
    # probe has inadequate signal rather than evidence of a changed drive.
    if trial is None:
        rest, dt, rest_control, baseline_contacts = step()
    else:
        rest, dt, baseline_contacts = trial
        rest_control = {}
    if _has_contact(baseline_contacts):
        a.item('actuator_response', entity, 'unavailable', cause='coverage',
               detail='Contact observed on the baseline step', explanation=baseline_contacts)
        return
    # First-order step with implicit damping on all independent coordinates.
    effective = reduced + dt * (projection.T @ damping @ projection)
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
        canonical_rest = oracle.step(q, native_targets())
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

    def retry_hold(kind, column, delta, index, gain, name):
        def linear(force, steps):
            # Same frozen tangent, implicit damping and friction impulse as
            # response(), with spring and servo feedback at the updated pose.
            velocity = np.zeros(len(joints))
            travel = np.zeros(len(joints))
            for _ in range(steps):
                impulse = projection.T @ (matrix @ velocity + dt * (force - stiffness * travel))
                velocity = _impulse_response(effective, projection, impulse, friction, dt)
                travel += dt * velocity
                check_pose(q + travel)
                yield velocity

        def check_pose(pose):
            if not np.isfinite(pose).all():
                raise ProbeUnavailable('non-finite pose during actuator hold')
            observation = contacts(pose)
            if _has_contact(observation) or _has_active_limits(observation):
                raise ProbeUnavailable('canonical contact or limit during actuator hold')

        def rollout(driven, steps):
            args = (kind, column, delta) if driven else ()
            reset(*args)
            if oracle is not None:
                trace = oracle.hold(q, native_targets(*args), steps)
            else:
                force = load.copy()
                if driven:
                    force[index] += gain * delta
                trace = linear(force, steps)
            for predicted in trace:
                if not np.isclose(world.step(), dt, rtol=1e-6):
                    raise ProbeUnavailable('different control interval during actuator hold')
                observed = stepped_contacts()
                if _has_contact(observed) or _has_active_limits(observed):
                    raise ProbeUnavailable('native contact or limit during actuator hold')
                state = _host_state(world, entity)
                check_pose(state[f.JOINT_POS])
                yield predicted, state[f.JOINT_VEL][0].copy()

        _held_response(a, name, dt, delta, rollout, driven=index if hard_tree else None, soft=oracle is not None)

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
                a.item('actuator_response', d.name, 'unavailable', cause='coverage', detail='no interior small-signal command or DOF')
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
                baseline_velocity, baseline_dt, baseline_control, baseline_observed = step()
                if _has_contact(baseline_observed):
                    a.item('actuator_response', d.name, 'unavailable', cause='coverage',
                           detail='Contact observed on repeated baseline', explanation=baseline_observed)
                    continue
                before = effort()
            # Always observe the actual response, including when we cannot
            # resolve the prediction. Otherwise overpowered drives can vanish
            # from the audit rather than fail.
            observed, elapsed, controls, perturbed_contacts = step(kind, column, delta)
            if not np.isclose(dt, elapsed, rtol=1e-6) or not np.isclose(dt, baseline_dt, rtol=1e-6):
                a.item('actuator_response', d.name, 'unavailable', cause='coverage', detail='baseline and perturbed integrations advanced different durations')
                continue
            observed_delta = observed - baseline_velocity
            actual = float(observed_delta[i])
            if probe:
                probe['native_response'] = actual
            detail = f'{kind}, one control interval ({dt:g} s), command step {delta:g}; canonical M(q), drive gains and dry friction'
            after = effort() if before is not None else None
            if _has_active_limits(perturbed_contacts):
                a.item('actuator_response', d.name, 'unavailable', cause='coverage',
                       detail='Joint/tendon limit active during the perturbed step; the oracle has no limit Jacobian',
                       explanation=perturbed_contacts)
                continue
            if _has_contact(perturbed_contacts):
                a.item('actuator_response', d.name, 'unavailable', cause='coverage',
                       expected=expected, actual=actual, tolerance={'absolute': resolution, 'relative': a.tol.response_rtol},
                       detail='Contact observed on the perturbed step; the linear oracle has no contact Jacobian',
                       explanation=perturbed_contacts)
                continue
            if d.joint in closure_drives:
                sustained(d.name, (kind, column, delta, i, gain))
            if oracle is not None:
                reference_delta = oracle.step(q, native_targets(kind, column, delta)) - canonical_rest
                if ((np.max(abs(reference_delta)) <= resolution or np.max(abs(observed_delta)) <= resolution)
                        and np.allclose(observed_delta, reference_delta, atol=resolution, rtol=a.tol.response_rtol)):
                    retry_hold(kind, column, delta, i, gain, d.name)
                    continue
                compare_soft('actuator_response', d.name, dv, reference_delta, observed_delta,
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
                # The scalar, open-chain impedance/integrator diagnostics are
                # gated on observed contact-free steps and do not override
                # the main loop or authored-soft oracle above.
                if hard_tree:
                    ideal, measured = expected, actual
                    if native_drives and native_drives['neutralized']:
                        native_drives.setdefault('portable_drive_probes', {})[d.name] = {
                            'dt_s': dt, 'command_delta': delta, 'canonical_delta_velocity': ideal,
                            'measured_delta_velocity': measured, 'residual': measured - ideal,
                        }
                    atol, rtol = a.tol.response_velocity, a.tol.response_rtol
                    # Keep the same argument order as Audit.compare: relative
                    # tolerance is measured against the observation, not the oracle.
                    if not np.isclose(ideal, measured, atol=atol, rtol=rtol):
                        mismatch = {'canonical_delta_velocity': ideal, 'baseline_velocity': float(rest[i]),
                                    'perturbed_velocity': float(observed[i]), 'command_delta': delta, 'elapsed_s': dt,
                                    'perturbed_contacts': perturbed_contacts}
                        if regularization:
                            mismatch['native_impedance_rows'] = len(regularization['jacobian'])
                            mismatch['native_impedance_verified'] = explain is not None
                        a.evidence.setdefault('actuator_probe_mismatches', {})[d.name] = mismatch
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
                           tolerance={'resolution': resolution}, category='approximated',
                           detail='native effort confirms the authored dry-friction deadband; transient response unresolved')
                elif np.isclose(expected, actual, atol=resolution, rtol=a.tol.response_rtol):
                    retry_hold(kind, column, delta, i, gain, d.name)
                else:
                    a.item('actuator_response', d.name, 'unavailable', expected=expected, actual=actual,
                           tolerance={'resolution': resolution}, detail='inconsistent responses below resolution')
            else:
                a.compare('actuator_response', d.name, expected, actual, atol=resolution, rtol=a.tol.response_rtol, detail=detail)


def _actuator_probe(a, asset, world, initial, *, host, seed, contact_sensor=False, floors=(), reference_ir=None,
                    isolated_root_pin=False):
    from ._probe_configurations import CanonicalContacts, ProbeUnavailable, _has_active_limits, select_configuration

    if any(d.kind == 'pid' for d in a.ir.actuators):
        from ._pid_probe import observe

        return observe(a, asset, world, host=host, seed=seed)

    entity = 'asset'
    adapter = world._composed_world

    def read(op, local):
        return lambda: adapter._loaded_parity(entity, op) if host is not None else local(adapter, entity)

    observe_contacts = read('contacts', contact_evidence)
    neutralize = read('neutral_drives', neutralize_unprobed_drives)
    stepped = (read('stepped_contacts', stepped_contact_evidence)
               if contact_sensor or a.backend not in ('isaaclab', 'isaaclab-newton') else lambda: None)

    def configuration(projection, command, hard_tree):
        evidence = a.evidence['actuator_probe_sampling'] = {}
        try:
            canonical = CanonicalContacts(asset, a.ir, floors=floors, reference_ir=reference_ir,
                                          graft=a.graft_contacts)
        except Exception as exc:
            a.item('actuator_response', entity, 'unavailable', cause='coverage',
                   detail=f'canonical collision probe unavailable: {type(exc).__name__}: {exc}')
            return None
        evidence['collision_source'] = canonical.source
        same_q = native_drives = trial = None

        def native(q):
            nonlocal same_q, native_drives, trial
            native_drives = trial = None
            world.write_state({entity: {f.JOINT_POS: q, f.JOINT_VEL: np.zeros_like(q)}})
            same_q = observe_contacts()
            if not hard_tree or _has_contact(same_q) or _has_active_limits(same_q):
                return same_q
            native_drives = neutralize()
            if native_drives and native_drives['unresolved']:
                return {'active_pairs': 0, 'same_q': same_q, 'stepped': None}
            command(q)
            elapsed = world.step()
            observed = stepped()
            trial = (_host_state(world, entity)[f.JOINT_VEL][0], elapsed, observed)
            if same_q is None and observed is None:
                return None
            limits = (observed or {}).get('active_limits')
            return {**({'active_limits': limits} if limits else {}),
                    'active_pairs': int(_has_contact(observed)), 'same_q': same_q, 'stepped': observed}

        project = None
        if a.ir.loop_closures:
            from functools import partial
            from ._closed_chain_probe import point_loop_probe

            project = partial(point_loop_probe, a.ir, projection=projection, tolerance=min(a.tol.position_m, 1e-6))
        try:
            selected = select_configuration(a.ir, seed, canonical, native, evidence, project=project)
        except ProbeUnavailable as exc:
            a.item('actuator_response', entity, 'unavailable', cause='coverage', detail=str(exc))
            return None
        q, tangent = (selected, projection) if project is None else selected
        a.evidence['actuator_probe_q'] = q[0].tolist()
        return q, tangent, canonical, same_q, native_drives, trial

    _step_response(a, world, entity, initial, configuration, read('effort', native_effort), adapter, asset,
                   host=host, stepped_contacts=stepped, neutralize=neutralize, isolated_root_pin=isolated_root_pin)


def _kit_stage_pairs(a, observed):
    """Compare mapped live USD declarations without certifying the cooked pair table."""
    check = 'collision_filter.stage_declarations'
    if reason := observed.get('stage_pair_readback_unavailable'):
        a.item(check, a.ir.name, 'unavailable', cause='coverage', detail=reason)
        return
    if 'stage_excluded_pairs' not in observed:
        return
    from .exporters.primitives import collision_groups_exclude, groups_for

    filt = a.ir.collision_filter
    whole = {frozenset(pair) for pair in filt.exclude_pairs}
    if not filt.parent_child_collisions:
        # The portable USD writer expresses tree opt-outs as stage pairs;
        # the world anchor alone is not a pair declaration.
        whole.update(frozenset((j.parent, j.child)) for j in a.ir.joints if j.parent != 'world')
    colliders = [((link.name, g.name), groups_for(filt, link.name, g)) for link in a.ir.links for g in link.collisions]
    if len(colliders) > 512:
        a.item(check, a.ir.name, 'unavailable', cause='oracle_geometry_budget',
               detail='canonical USD collider pair comparison exceeds audit budget')
        return
    expected = [(key, other) for (key, groups), (other, other_groups) in combinations(colliders, 2)
                if key[0] != other[0] and (frozenset((key[0], other[0])) in whole
                                          or collision_groups_exclude(filt.group_exclusions, groups, other_groups))]
    _compare_pair_ids(a, check, expected, observed['stage_excluded_pairs'],
                      'exact unordered collider exclusions declared on the live USD stage; not cooked pair evidence')


def _audit_kit_repx(a, adapter, host, seed, *, losses=(), handle=None):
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
        from ._kit_sdf import authored_hulls

        sdf = authored_hulls(handle._asset) if handle is not None else {}
        _collisions(a, observed, seed, losses=losses, sdf=sdf)
        _kit_stage_pairs(a, observed)
        if handle is not None and 'geoms' in observed:
            # Retain the worker's realization from the nonterminal snapshot;
            # the terminal packet adds only the selected cooked shape observation.
            selected = _selected_ir(handle)
            if a.ir.content_hash() != selected.content_hash():
                _publication_evidence(a, handle, observed, seed, assembled=False, transport_losses=losses)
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
            a.item('collision_filter', a.ir.name, 'unavailable', cause='coverage',
                   detail='RepX contains per-shape filter data, not the eligible pair table',
                   ledger_key='asset_parity.cooked_collision_pair_table')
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


def _probe_options(options, clock, overrides):
    if clock.timestep_s is not None:
        options['timestep'] = clock.timestep_s
    # Preserve harness fields (e.g. noslip) unless overridden individually.
    for key, value in (overrides or {}).items():
        if key in options and isinstance(value, dict):
            value = {**options[key], **value}
        options[key] = value
    return options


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


def _fixed_scene_coordinates(index, state, ir):
    """The one-actor MuJoCo build must expose exactly the surviving scalar joints."""
    names = tuple(j.name for j in ir.movable_joints)
    return (bool(names) and tuple(index.joint_names) == names
            and sorted(index.native_joint_ids) == list(range(len(names)))
            and all(key in state and state[key].shape == (1, len(names)) for key in (f.JOINT_POS, f.JOINT_VEL)))


def _pin_identity(world):
    """Identify the native source and dependencies actually selected for physics."""
    from ._resources import source_fingerprint

    handle = world.physics_assets['asset']
    source = handle.provenance
    if (source is None or not source.native or source.target != 'mjcf' or source.resolved_path is None
            or handle.composition is not None or any(j.type not in SCALAR_JOINT_TYPES for j in handle.ir.movable_joints)):
        return None
    return (source.source_key, source.resolved_path, source_fingerprint(source.resolved_path, handle.ir))


def _pinned_entities(asset):
    from .. import ObjectSpec, RobotSpec

    if asset.intrinsic_scale == 1 and asset.intrinsic_mass is None:
        return {'robots': [RobotSpec('asset', asset, fixed_base=True)]}
    return {'objects': [ObjectSpec('asset', asset, fixed=True)]}


def _pinned_actuator_probe(a, asset, backend, original, *, device, host, seed, clock, options):
    from .. import PhysicsSpec, SceneSpec, make_world
    from ..conformance.scenes import initialize

    if original is None:
        a.item('actuator_response', 'asset', 'unavailable', cause='coverage',
               detail='cannot identify the selected MJCF source for the isolated base pin')
        return
    a.evidence['actuator_probe_pin'] = {'mode': 'isolated_entity_root', 'source_match': False}
    scene = SceneSpec(clock.control_dt_s, **_pinned_entities(asset),
                      physics=PhysicsSpec(gravity=(0., 0., 0.)), visual_quality='lossless', collision_quality='lossless')
    audit_world = make_world(scene, physics=backend, render=False, device=device, physics_host=host,
                             options=options)
    try:
        initialize(audit_world, seed=seed)
        clock.observe(audit_world, a.evidence['actuator_probe_pin'], host=host, options=a.evidence.get('physics_options'))
        if _pin_identity(audit_world) != original:
            a.item('actuator_response', 'asset', 'unavailable', cause='coverage',
                   detail='isolated base pin did not retain the selected native physics source and dependencies')
            return
        # The MJCF-family adapters assemble the same part; fixed_base changes only its
        # outer placement from a free joint to mocap. Internal joints cannot be pinned here.
        a.evidence['actuator_probe_pin']['source_match'] = True
        _actuator_probe(a, asset, audit_world, _host_state(audit_world, 'asset'), host=host, seed=seed,
                        isolated_root_pin=True)
        clock.observe(audit_world, a.evidence['actuator_probe_pin'], host=host, options=a.evidence.get('physics_options'))
    finally:
        audit_world.close()


def run_actuator_surrogate(asset, backend, *, device=None, host=None, seed=0, tolerances=None, physics_options=None):
    """Diagnostic only: this alternate model contributes no loaded parity checks."""
    from .. import Asset, PhysicsSpec, SceneSpec, make_world
    from ..conformance.scenes import initialize
    from ..remote.launch import HostCallUncertain
    from ._probe_clock import ProbeClock
    from ._probe_configurations import (
        FLOOR_CLEARANCE_M,
        FLOOR_DROP_M,
        ProbeUnavailable,
        _blocking_source_losses,
        pinned_surrogate,
    )

    reference, floors = pinned_surrogate(asset.intrinsic_ir)
    ir = reference.with_pinned_scene_base()
    probe = Audit(backend, ir, tolerances or ParityTolerances())
    if asset.ir.scene_base is not None and (loss := next(_blocking_source_losses(asset), None)) is not None:
        probe.item('actuator_response', 'asset', 'unavailable', cause='coverage',
                   detail=f'original collision source is inexact ({loss.feature}, {loss.item}): {loss.detail}')
        return probe.result()
    pinned = asset if asset.ir.scene_base is None else Asset(ir)
    probe.evidence['pin'] = {'joint': asset.ir.scene_base, 'mode': 'separate_fixed_base_build',
                             'coordinate': 'joint' if asset.ir.scene_base is not None else 'entity_root'}
    if floors:
        probe.evidence['pin'].update(lowered_planes=list(floors), floor_drop_m=FLOOR_DROP_M,
                                     floor_clearance_m=FLOOR_CLEARANCE_M)
    sensors = _probe_sensors(backend, ir, True)
    audit_world = None
    try:
        # Never infer timing from the diagnostic replacement.
        clock = ProbeClock.source(asset, backend=backend, options=physics_options)
        probe.evidence['timestep'] = asdict(clock)
        scene = SceneSpec(clock.control_dt_s, **_pinned_entities(pinned),
                          physics=PhysicsSpec(gravity=(0., 0., 0.)), native_elements=sensors,
                          visual_quality='lossless', collision_quality='lossless')
        options = _probe_options(_rigid_probe_options(backend, ir), clock, physics_options)
        if physics_options is not None:
            probe.evidence.update(native_probe_options=options, physics_options=physics_options)
        audit_world = make_world(scene, physics=backend, render=False, device=device, physics_host=host, options=options)
        initialize(audit_world, seed=seed)
        clock.observe(audit_world, probe.evidence['timestep'], host=host, options=physics_options)
        _actuator_probe(probe, pinned, audit_world, _host_state(audit_world, 'asset'), host=host, seed=seed,
                           contact_sensor=bool(sensors), floors=floors,
                           reference_ir=reference if asset.ir.scene_base is not None else None)
        clock.observe(audit_world, probe.evidence.setdefault('timestep_after_probe', {}), host=host, options=physics_options)
    except HostCallUncertain:
        raise
    except ProbeUnavailable as exc:
        probe.item('physics_timestep', asset.name, 'unavailable', cause='coverage', detail=str(exc))
    except Exception as exc:
        probe.item('actuator_response', 'asset', 'unavailable', cause='oracle_pinned_build_unavailable',
                   detail=f'Audit-only pinned build: {type(exc).__name__}: {exc}')
    finally:
        if audit_world is not None:
            audit_world.close()
    return probe.result()


_CLOSURE_GAP_M = .001


def _closure_gaps(ir, poses):
    """Separate native readback from canonical FK, which could hide a broken closure."""
    if not isinstance(poses, dict):
        poses = {link.name: np.asarray(poses)[:, i] for i, link in enumerate(ir.links)}

    def point(link, anchor):
        pose = np.asarray(poses[link])[0]
        return pose[:3] + rotation(pose[3:]) @ anchor.position

    return {c.name: float(np.linalg.norm(point(c.link_a, c.anchor_a) - point(c.link_b, c.anchor_b)))
            for c in ir.loop_closures}


def _passive_closure(a, world):
    """Kick the one internal tangent, then observe free motion in zero gravity."""
    from ._closed_chain_probe import HOLD_SECONDS, passive_kick

    kick = passive_kick(a.ir)
    if kick is None:
        a.item('passive_closure', a.ir.name, 'unavailable', cause='coverage',
               detail='requires scalar point loops with one internal tangent')
        return
    index = world.index['asset']
    native = dict(zip(index.body_names, index.native_body_ids, strict=True))
    if any(native.get(link, -1) < 0 for c in a.ir.loop_closures for link in (c.link_a, c.link_b)):
        a.item('passive_closure', a.ir.name, 'unavailable', detail='no native closure endpoint')
        return
    steps = round(HOLD_SECONDS / world.world_timestep)
    if not steps or not np.isclose(steps * world.world_timestep, HOLD_SECONDS):
        a.item('passive_closure', a.ir.name, 'unavailable', detail='cannot schedule a 100 ms kick')
        return
    q, v, cols, speed = kick
    world.write_state({'asset': {f.JOINT_POS: q[None], f.JOINT_VEL: v[None]}})
    peak = {c.name: 0. for c in a.ir.loop_closures}
    for i in range(steps + 1):
        if i and not np.isclose(world.step(), world.world_timestep):
            a.item('passive_closure', a.ir.name, 'failed', detail='invalid native step')
            return
        state = _host_state(world, 'asset')
        if any(not np.isfinite(x).all() for x in state.values()):
            a.item('passive_closure', a.ir.name, 'failed', detail='nonfinite native state')
            return
        if not i:
            start = state[f.JOINT_POS][0, cols]
        for name, gap in _closure_gaps(a.ir, state[f.BODY_POSE]).items():
            peak[name] = max(peak[name], gap)
    command = speed * HOLD_SECONDS
    travel = state[f.JOINT_POS][0, cols] - start
    ratio = float(travel @ command / (command @ command))
    evidence = {'steps': steps, 'elapsed_s': HOLD_SECONDS, 'peak_gap_m': peak,
                'commanded': command.tolist(), 'travel': travel.tolist(), 'signed_travel_fraction': ratio}
    a.evidence['passive_closure'] = evidence
    ok = max(peak.values()) <= _CLOSURE_GAP_M and ratio >= .2
    a.item('passive_closure', a.ir.name, 'passed' if ok else 'failed', actual=evidence,
           expected={'max_gap_m': _CLOSURE_GAP_M, 'min_travel_fraction': .2})


_OVPHYSX_REST_STEPS = 5


def _ovphysx_rest(a, world, state, model, placement, observe, *, joint_poses=None):
    """Read one native configuration, then step it at rest without a sweep."""
    joint_poses = joint_poses or {}
    mass_checks = {'inertia', 'model'}
    _static(a, {**model, 'unavailable': {key: why for key, why in model.get('unavailable', {}).items()
                                        if key in mass_checks}}, placement, joints=False)
    expected_root = np.asarray((*placement.position, *placement.quat))

    def check_pose(state, *, after):
        root = state[f.ROOT_POSE][0] if 'welded_body' not in model else np.array(model['welded_body']['pose'])
        label = 'settled' if after else 'initial'
        a.compare('kinematics.position', a.ir.root, 0., np.linalg.norm(root[:3] - expected_root[:3]),
                  atol=a.tol.position_m, detail=f'{label} rest pose')
        a.compare('kinematics.orientation', a.ir.root, 0., _angle(root[3:], expected_root[3:]),
                  atol=a.tol.rotation_rad, detail=f'{label} rest pose')
        if 'welded_body' in model or len(a.ir.links) < 2:
            if a.ir.loop_closures:
                a.item('rest.closure', a.ir.name, 'unavailable', detail='no native closure poses')
            return
        poses = observe()
        if poses is None:
            a.item('kinematics', a.ir.name, 'unavailable', detail='no native link transforms')
            return
        if a.ir.loop_closures:
            try:
                gaps = _closure_gaps(a.ir, poses)
            except KeyError as exc:
                a.item('rest.closure', a.ir.name, 'unavailable', detail=f'no native closure endpoint {exc}')
                gaps = {}
            a.evidence.setdefault('rest_closure_gap_m', {})[label] = gaps
            for name, gap in gaps.items():
                a.compare('rest.closure', name, 0., gap, atol=_CLOSURE_GAP_M, detail=f'{label} anchor gap (m)')
        expected = body_poses_from_joints(a.ir, expected_root[None], state.get(f.JOINT_POS, np.empty((1, 0))))
        for index, link in enumerate(a.ir.links):
            actual = poses.get(link.name) if isinstance(poses, dict) else np.asarray(poses)[:, index]
            if actual is None:
                # A scene anchor is static and does not own a native rigid body.
                if link.name not in model.get('static_links', ()):
                    a.item('kinematics', link.name, 'unavailable', detail='no native link transform')
                continue
            _kinematic_pose(a, link.name, expected[0, index], np.asarray(actual)[0], label,
                            joint_poses.get(link.name), detail=f'{label} rest pose')

    check_pose(state, after=False)
    elapsed = 0.
    max_speed = 0.
    for _ in range(_OVPHYSX_REST_STEPS):
        dt = world.step()
        state = _host_state(world, 'asset')
        if not np.isfinite(dt) or dt <= 0. or any(not np.isfinite(x).all() for x in state.values()):
            a.item('rest.stability', a.ir.name, 'failed', detail='nonfinite state or invalid native step')
            return
        elapsed += dt
        for key in (f.ROOT_TWIST, f.JOINT_VEL):
            if key in state:
                max_speed = max(max_speed, float(np.max(np.abs(state[key]), initial=0.)))
    # A generous bound catches a finite blow-up without testing joint servo
    # response here. Position and orientation are checked separately below.
    a.compare('rest.stability', a.ir.name, 0., max_speed, atol=100., detail='maximum absolute velocity in SI units')
    check_pose(state, after=True)
    a.evidence['ovphysx_rest'] = {'steps': _OVPHYSX_REST_STEPS, 'elapsed_s': elapsed, 'peak_speed_si': max_speed}


def run_loaded(asset, backend, *, device=None, host=None, samples=4, seed=0, visual=False, tolerances=None,
               disposable=False, defer_surrogate=False, ovphysx_smoke=False, physics_options=None, _progress=None):
    """Return JSON-safe evidence for one asset × backend; unavailable is never a pass."""
    from .. import ObjectSpec, PhysicsSpec, Pose, RobotSpec, SceneSpec, make_world
    from ..plugins import get_backend
    from ..remote.launch import HostCallUncertain
    from ..conformance.scenes import initialize
    from ._probe_clock import ProbeClock
    from ._probe_configurations import ProbeUnavailable

    note = _progress if _progress is not None else lambda stage: None
    if not isinstance(samples, int) or samples < 1:
        raise ValueError('samples must be a positive integer')
    if ovphysx_smoke and (backend != 'ovphysx' or visual):
        raise ValueError('The OvPhysX smoke is a physics-only OvPhysX profile')
    a = Audit(backend, asset.intrinsic_ir, tolerances or ParityTolerances())
    from ._usd_joint_audit import compare_source_joint_owners

    compare_source_joint_owners(a, asset)
    if any(i['status'] == 'failed' for i in a.items):
        return a.result()  # Do not bless or simulate a model with a different rigid topology.
    spec = get_backend(backend)
    cams = []
    if visual and spec.render is not None:
        from ._loaded_visual import camera

        outputs = spec.render.capabilities.outputs
        if 'rgb' in outputs and 'seg_entity' in outputs:
            cams = [camera({o: None for o in ('rgb', 'seg_entity', 'seg_visual') if o in outputs})]
    # An alias listing mass describes a movable object. Even a source without a
    # placement joint must be probed loose: a welded static has no simulated mass.
    free_base = asset.intrinsic_mass is not None or any(
        d.code in {'MJCF_FREE_BASE', 'USD_FREE_BASE'} for d in asset.diagnostics)
    movable_joints = a.ir.movable_joints
    scalar = (all(j.type in SCALAR_JOINT_TYPES for j in movable_joints)
              and all(loop.kind == 'point' for loop in a.ir.loop_closures))
    placement = Pose()
    kwargs = ({'robots': [RobotSpec('asset', asset, base_pose=placement, fixed_base=not free_base)]}
              if movable_joints and asset.intrinsic_scale == 1 and asset.intrinsic_mass is None
              else {'objects': [ObjectSpec('asset', asset, pose=placement, fixed=not free_base)]})
    pin = not ovphysx_smoke and bool(a.ir.actuators) and ((free_base and scalar)
                                  or (a.ir.scene_base is not None and not a.ir.loop_closures
                                      and all(j.type in SCALAR_JOINT_TYPES for j in movable_joints if j.name != a.ir.scene_base)))
    sensors = _probe_sensors(backend, a.ir, not ovphysx_smoke and not pin and bool(a.ir.actuators) and scalar)
    world = None
    loaded = False
    try:
        note('probe.prepare.begin')
        clock = ProbeClock.source(asset, backend=backend, options=physics_options)
        a.evidence['timestep'] = asdict(clock)
        scene = SceneSpec(clock.control_dt_s, cameras=cams, physics=PhysicsSpec(gravity=(0., 0., 0.)),
                          native_elements=sensors, visual_quality='lossless', collision_quality='lossless', **kwargs)
        probe_options = _rigid_probe_options(backend, asset.ir)
        if physics_options is not None:
            a.evidence['physics_options'] = physics_options
        if backend == 'mjx' and not movable_joints and not free_base and str(device).split(':', 1)[0] in {'cuda', 'gpu'}:
            # MJX-JAX cannot scan a zero-DoF model; native MJX-Warp can on CUDA.
            if 'impl' not in (physics_options or {}):
                probe_options['adapter'] = {'impl': 'warp'}
        probe_options = _probe_options(probe_options, clock, physics_options)
        note('world.create.begin')
        world = make_world(scene, physics=backend, render=None if cams else False, device=device,
                           physics_host=host, render_host=host if cams else None, options=probe_options)
        if probe_options:
            a.evidence['native_probe_options'] = probe_options
        note('world.initialize.begin')
        initialize(world, seed=seed)
        note('world.initialize.end')
        clock.observe(world, a.evidence['timestep'], host=host, options=physics_options)
        loaded = True
        a.item('native_build',asset.name,'passed')
        note('model.readback.begin')
        state = _host_state(world, 'asset')
        if not ovphysx_smoke:
            a.evidence['configuration_sampling'] = {'count': samples, 'seed': seed}
        if asset.ir.provenance is not None:
            a.evidence['canonical'] = asdict(asset.ir.provenance)
        a.evidence['asset_selection'] = {key: values['asset'].to_metadata()
                                         for key, values in world.asset_report().items()
                                         if key != 'materials' and 'asset' in values}
        adapter = world._composed_world
        handle = world.physics_assets['asset']
        # A loose object can shed an empty world link during scene planning.
        # Audit the physical subtree, using the original package-scale joint
        # for the expected placement, never the adapter's observed bodies.
        if edge := world.physics_plan.root_attachments.get('asset'):
            from ._resources import replace_ir

            joint = next(j for j in a.ir.joints if j.name == edge.name)
            placement = joint.origin
            a.ir = replace_ir(a.ir, root=joint.child,
                              links=tuple(link for link in a.ir.links if link.name != joint.parent),
                              joints=tuple(j for j in a.ir.joints if j.name != joint.name))
        # A fixed standalone actor keeps the source frames and physical
        # links, but has no runtime placement DoFs. Compare the loaded model
        # to the *expected* weld, not to the adapter's realized topology.
        if not free_base and a.ir.standalone_scene_base is not None and backend in (
                'mujoco', 'mjwarp', 'mjx', 'isaaclab', 'isaaclab-newton', 'ovphysx', 'genesis'):
            original = a.ir
            a.ir = original.with_pinned_scene_base()
            # The fixed MuJoCo build already removed this placement joint. Use
            # that same world (not an IR surrogate) only if its loaded index
            # proves the remaining coordinates match the expected weld.
            if (pin and backend == 'mujoco' and asset.composition is None
                    and _same_representation(original, _selected_ir(handle))
                    and _fixed_scene_coordinates(world.index['asset'], state, a.ir)):
                pin = False
                scalar = all(j.type in SCALAR_JOINT_TYPES for j in a.ir.movable_joints)
                a.evidence['actuator_probe_pin'] = {
                    'mode': 'fixed_scene_base', 'joint': original.scene_base,
                    'joints': list(world.index['asset'].joint_names),
                }
        from ._probe_configurations import _blocks_collision_reference, _canonical_source_losses

        # The reference itself may already be inexact before backend selection.
        source_losses = tuple(_canonical_source_losses(asset))
        collision_losses = (*filter(_blocks_collision_reference, source_losses), *_collision_transport_losses(handle))
        for loss in (() if ovphysx_smoke else dict.fromkeys((*source_losses, *_selected_native_source_losses(handle)))):
            if loss.category != 'refused' or loss.collision_exact is not True:
                continue
            if loss.feature in {'actuator', 'actuator_dynamics', 'tendon_actuator'}:
                # The collider can be checked, but its actuator cannot. This
                # also covers a native model with no remaining scalar drives.
                a.item('actuator_response.native_only', loss.item, 'unavailable',
                       cause='canonical_representation_gap', detail=loss.detail)
            elif loss.feature == 'sensor':
                a.item('sensor.native_only', loss.item, 'unavailable',
                       cause='canonical_representation_gap', detail=loss.detail)

        def read_model():
            model = {}
            try:
                model = adapter._loaded_parity('asset', 'model') if host is not None else snapshot(adapter, 'asset')
                return model
            finally:
                try:
                    note('representation_evidence.begin')
                    _publication_evidence(a, handle, model, seed, assembled=asset.composition is not None,
                                          transport_losses=collision_losses)
                except Exception as exc:
                    a.evidence['publication_evidence_error'] = f'{type(exc).__name__}: {exc}'
                finally:
                    note('representation_evidence.end')

        def observe():
            return adapter._loaded_parity('asset', 'poses') if host is not None else link_poses(adapter, 'asset')

        try:
            model = read_model()
        except HostCallUncertain:
            raise
        except Exception as exc:
            model = {'unavailable': {'model': f'{type(exc).__name__}: {exc}'},
                     'unavailable_cause': {'model': 'unexplained'}}
        note('model.readback.end')
        joint_poses = {} if 'welded_body' in model else _simready_joint_poses(asset)
        if ovphysx_smoke:
            checks = [('rest', lambda: _ovphysx_rest(a, world, state, model, placement, observe,
                                                      joint_poses=joint_poses))]
        else:
            a.evidence['frame_source'] = ('native attachment transforms' if 'sites' in model
                                          else 'IR attachment offsets on native link poses')
            from ._native_collision_probe import observe as native_collision_readback

            native_pairs = (lambda: native_collision_readback(a, asset, adapter, handle, 'asset')) if host is None else None
            checks = [('model', lambda: _static(a, model, placement)),
                      ('collision_geometry', lambda: _collisions(a, model, seed, losses=collision_losses, asset=asset,
                                                                native_explicit_pairs=native_pairs))]
            if 'welded_body' not in model:
                checks.insert(0, ('kinematics', lambda: _kinematics(a, world, 'asset', state, samples, seed,
                                                                   observe, model, joint_poses=joint_poses)))
            if backend == 'mujoco' and a.ir.loop_closures and not a.ir.actuators:
                checks.append(('passive_closure', lambda: _passive_closure(a, world)))
            elif not pin:
                checks.append(('actuator_response', lambda: _actuator_probe(
                    a, asset, world, state, host=host, seed=seed, contact_sensor=bool(sensors))))
        for name, check in checks:
            note(f'check.{name}.begin')
            try:
                check()
            except HostCallUncertain:
                raise
            except Exception as exc:
                a.item(name,asset.name,'unavailable',detail=f'{type(exc).__name__}: {exc}')
            finally:
                note(f'check.{name}.end')
        if not ovphysx_smoke and not pin and a.ir.actuators and scalar:
            # Also inspect after integration, when e.g. SolverMuJoCo has set
            # its effective native model timestep from NewtonManager's clock.
            clock.observe(world, a.evidence.setdefault('timestep_after_probe', {}), host=host, options=physics_options)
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
        if pin and free_base and scalar and asset.ir.scene_base is None and backend in ('mujoco', 'mjwarp', 'mjx'):
            # Preserve the selected native source, never a re-export or a rebuilt IR.
            pin = False
            try:
                original = _pin_identity(world)
                world.close()
                world = None
                _pinned_actuator_probe(a, asset, backend, original, device=device, host=host, seed=seed,
                                       clock=clock, options=probe_options)
            except (HostCallUncertain, ProbeUnavailable):
                raise
            except Exception as exc:
                a.item('actuator_response', asset.name, 'unavailable', cause='coverage',
                       detail=f'pinned probe build: {type(exc).__name__}: {exc}')
        if backend == 'isaaclab':
            if not disposable:
                a.item('collision_geometry', asset.name, 'unavailable', cause='native_observation_unavailable',
                       detail='RepX capture is destructive and requires an isolated audit process')
            else:
                _audit_kit_repx(a, adapter, host, seed, losses=collision_losses, handle=handle)
    except HostCallUncertain:
        raise
    except ProbeUnavailable as exc:
        a.item('physics_timestep', asset.name, 'unavailable', cause='coverage', detail=str(exc))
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
            note('world.close.begin')
            world.close()
            note('world.close.end')
    note('report.finalize.begin')
    if loaded and backend in ('mujoco', 'ovphysx', 'isaaclab-newton') and asset.manifest is not None:
        from .manifest import read_local_package

        root = asset.manifest.path.parent
        if ((root / 'package.json').is_file() or (root / 'package.toml').is_file()) and read_local_package(root)[1].get('kind') == 'fixture':
            from ._fixed_root_probe import fixed_root_drop

            note('fixed_root_drop.begin')
            try:
                finding = fixed_root_drop(asset, backend, device=device, host=host, seed=seed,
                                          options=physics_options, control_dt=clock.control_dt_s if clock.mode == 'custom' else .02)
            except HostCallUncertain:
                raise
            except Exception as exc:
                finding = {'status': 'unavailable', 'detail': f'{type(exc).__name__}: {exc}'}
            a.evidence['fixed_root_drop'] = finding
            a.item('fixed_root_drop', finding.get('link', asset.name), finding['status'],
                   detail=finding.get('detail', 'physical root drift under gravity with the scene entity fixed'))
            note('fixed_root_drop.end')
    if pin and loaded:
        a.item('actuator_response', 'asset', 'unavailable', cause='coverage',
               detail='no verified native pin of the selected model; a diagnostic surrogate cannot establish parity')
        if not defer_surrogate and backend != 'isaaclab':
            a.evidence['actuator_surrogate'] = {'evidence_only': True, **run_actuator_surrogate(
                asset, backend, device=device, host=host, seed=seed, tolerances=a.tol, physics_options=physics_options)}
    from ._soft_equality_probe import finish_referenced_equality

    finish_referenced_equality(a)
    report = a.result()
    if pin and loaded and defer_surrogate and disposable and backend == 'isaaclab':
        report['_request_surrogate'] = True
    return report
