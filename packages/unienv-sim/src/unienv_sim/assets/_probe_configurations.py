"""CPU-only pose selection for the loaded-parity small-signal oracle."""
from dataclasses import replace
import re
from tempfile import TemporaryDirectory

import numpy as np

from ..state.kinematics import link_pose_map
from ._resources import replace_ir
from .importers.primitives import name_for, rotation
from .ir import Plane
from .overrides import AssetOverrides

BUDGET = 128
FLOOR_DROP_M = .01
FLOOR_CLEARANCE_M = .001


class ProbeUnavailable(ValueError):
    """Coverage is missing; measurements made at an unscreened pose cannot pass."""


def _intervals(ir, limit_interiors=None):
    joints = {j.name: j for j in ir.movable_joints}
    bounds = {n: (j.limits.lower, j.limits.upper) if j.limits else (-np.inf, np.inf)
              for n, j in joints.items()}
    for name, (lo, hi) in (limit_interiors or {}).items():
        low, high = bounds[name]
        bounds[name] = max(lo, low), min(hi, high)
        if bounds[name][0] > bounds[name][1]:
            raise ProbeUnavailable(f'no interior probe interval for joint {name!r} outside its authored limit margin')
    for drive in ir.actuators:
        if drive.command_kind == 'position' and drive.ctrl_range and drive.gear:
            ratio = drive.control_scale / drive.gear
            lo, hi = sorted(v * ratio for v in drive.ctrl_range)
            if np.isnan((lo, hi)).any():
                raise ProbeUnavailable(f'invalid position control limits for {drive.name}')
            old_lo, old_hi = bounds[drive.joint]
            bounds[drive.joint] = max(lo, old_lo), min(hi, old_hi)

    followers = {c.follower: c for c in ir.couplings}
    roots = {n: bounds[n] for n in joints if n not in followers}
    affine = {}
    for name, (lo, hi) in bounds.items():
        root, scale, offset, seen = name, 1., 0., set()
        while root in followers:
            if root in seen:
                raise ProbeUnavailable('cyclic joint coupling')
            seen.add(root)
            c = followers[root]
            root, scale, offset = c.leader, scale * c.multiplier, offset + scale * c.offset
            if root is None or scale == 0.:
                root, scale = None, 0.
                break
        affine[name] = root, scale, offset
        if root is None:
            if not lo <= offset <= hi:
                raise ProbeUnavailable(f'constant coupling for {name} is outside its joint/control limits')
        elif root not in roots:
            raise ProbeUnavailable(f'joint coupling for {name} has no scalar leader')
        else:
            low, high = sorted(((lo - offset) / scale, (hi - offset) / scale))
            old_lo, old_hi = roots[root]
            roots[root] = max(low, old_lo), min(high, old_hi)
        if lo > hi or np.isnan((lo, hi)).any() or not np.isfinite((scale, offset)).all():
            raise ProbeUnavailable(f'invalid or empty joint/control limits for {name}')
    return joints, bounds, roots, affine


def _candidates(ir, seed, budget, *, intervals=None):
    joints, bounds, roots, affine = _intervals(ir) if intervals is None else intervals
    lower, upper, reference, midpoint = [], [], [], []
    home = ir.keyframes.get(ir.default_keyframe, {})
    for name, (lo, hi) in roots.items():
        if lo > hi or lo == np.inf or hi == -np.inf:
            raise ProbeUnavailable(f'no coupled joint/control interval for {name}')
        j = joints[name]
        ref = np.clip(home.get(name, j.default_position), lo, hi)
        radius = .1 if j.type == 'prismatic' else np.pi
        lower.append(lo if np.isfinite(lo) else ref - radius)
        upper.append(hi if np.isfinite(hi) else ref + radius)
        reference.append(ref)
        midpoint.append(lo / 2 + hi / 2 if np.isfinite((lo, hi)).all() else ref)
    lower, upper, reference, midpoint = map(np.asarray, (lower, upper, reference, midpoint))
    # Stay slightly inside stops/clamps where possible. Honor constant intervals.
    start, end = .995 * lower + .005 * upper, .005 * lower + .995 * upper
    reference = np.clip(reference, start, end)
    rng = np.random.default_rng(seed)
    for attempt in range(budget):
        if attempt == 0:
            x = midpoint
        elif attempt == 1:
            x = reference
        else:
            x = rng.uniform(start, end)
            if attempt % 2:
                x = .75 * reference + .25 * x
        values = dict(zip(roots, x))
        q = np.asarray([offset if root is None else scale * values[root] + offset
                        for root, scale, offset in affine.values()])
        if np.isfinite(q).all() and all(lo <= v <= hi for v, (lo, hi) in zip(q, bounds.values())):
            yield attempt, q[None, :]


def pinned_surrogate(ir):
    """Lower only the anchored upward floor planes of a diagnostic wrapper."""
    if ir.scene_base is None:
        return ir, ()
    anchors = ir.anchored_links
    poses = link_pose_map(ir)
    floors = []
    links = []
    for link in ir.links:
        if link.name not in anchors:
            links.append(link)
            continue
        orientation = rotation(poses[link.name].quat)
        vertical = orientation[2]
        shapes = []
        for geom in link.collisions:
            if isinstance(geom.geometry, Plane) and np.allclose(orientation @ rotation(geom.origin.quat)[:, 2],
                                                               (0., 0., 1.), atol=1e-8, rtol=0.):
                floors.append(geom.name)
                pos = np.asarray(geom.origin.position) - FLOOR_DROP_M * vertical
                geom = replace(geom, origin=replace(geom.origin, position=tuple(map(float, pos))))
            shapes.append(geom)
        links.append(replace(link, collisions=tuple(shapes)))
    return replace_ir(ir, links=tuple(links)), tuple(floors)


def active_pairs(data):
    hits = {}
    for contact in data.contact[:data.ncon]:
        if contact.efc_address >= 0:
            key = tuple(sorted((int(contact.geom1), int(contact.geom2))))
            hits[key] = min(float(contact.dist), hits.get(key, np.inf))
    return hits


def active_limits(mj, model, data):
    """Name independently active unilateral joint/tendon rows, not contacts."""
    limits = []
    for kind, index in zip(data.efc_type[:data.nefc], data.efc_id[:data.nefc]):
        if kind == mj.mjtConstraint.mjCNSTR_LIMIT_JOINT:
            limits.append({'kind': 'joint', 'name': model.joint(int(index)).name or f'#{index}'})
        elif kind == mj.mjtConstraint.mjCNSTR_LIMIT_TENDON:
            limits.append({'kind': 'tendon', 'name': model.tendon(int(index)).name or f'#{index}'})
    return limits


def _has_active_limits(observation):
    return bool(observation and observation.get('active_limits'))


def _blocks_collision_reference(loss):
    # An explicitly exact collision translation can still refuse a different
    # feature, such as an actuator. Unknown refusals remain fail-closed.
    return loss.collision_exact is False or (loss.collision_exact is None and loss.category == 'refused')


def _canonical_source_losses(asset):
    if asset.composition is None:
        if (source := asset._imports.get(asset._canonical)) is not None:
            yield from source.loss.entries
    else:
        # Supplied files on a composition are alternatives, not its canonical graft.
        for part in asset.composition.parts.values():
            yield from _canonical_source_losses(part)


def _blocking_source_losses(asset):
    yield from (loss for loss in _canonical_source_losses(asset) if _blocks_collision_reference(loss))


class CanonicalContacts:
    def __init__(self, asset, ir, *, floors=(), reference_ir=None, graft=None):
        import mujoco as mj

        self.mj = mj
        provenance = asset.ir.provenance
        native = (asset._canonical_path is not None and provenance is not None
                  and provenance.source_format == 'mjcf' and asset.composition is None
                  and asset.overrides == AssetOverrides())
        if reference_ir is not None and (native or graft is not None):
            raise ProbeUnavailable('a diagnostic collision reference must not reuse a native file')
        if graft is not None:
            # The native collision oracle verified this independent model, not the adapter model.
            self.model = graft
        elif native:
            self.model = mj.MjModel.from_xml_path(str(asset._canonical_path))
        else:
            from ._resources import replace_ir
            from .convert import get_exporter

            # Composite IRs include the imported colliders of their parts.
            loss = next(_blocking_source_losses(asset), None)
            if loss is not None:
                raise ProbeUnavailable(f'canonical collision import refused ({loss.feature}, {loss.item}): {loss.detail}')

            # This is a position-only collision reference, never the dynamics
            # model. Keep joint coordinates and colliders, but don't serialize
            # solver constraints/drives (e.g. MJCF affine equality arrays).
            contact_ir = replace_ir(reference_ir or ir, actuators=(), couplings=(), loop_closures=(),
                                    tendons=(), keyframes={}, default_keyframe=None)
            with TemporaryDirectory(prefix='unienv-parity-collision-') as directory:
                result = get_exporter('mjcf').export(contact_ir, directory, role='physics')
                loss = next((e for e in result.loss.entries if _blocks_collision_reference(e)), None)
                if loss is not None:
                    raise ProbeUnavailable(f'canonical collision export refused ({loss.feature}, {loss.item}): {loss.detail}')
                self.model = mj.MjModel.from_xml_path(str(result.path))
        self.data = mj.MjData(self.model)
        self.source = ('canonical_mjcf_graft' if graft is not None else
                       'canonical_mjcf' if native else 'canonical_ir_to_mjcf')
        joints = self._names('joint', self.model.njnt)
        self.qadr = [int(self.model.jnt_qposadr[joints[j.name]]) for j in ir.movable_joints]

        self.limit_interiors = {}
        for joint in ir.movable_joints:
            index = joints[joint.name]
            margin = float(self.model.jnt_margin[index])
            if margin > 0 and self.model.jnt_limited[index]:
                lo, hi = self.model.jnt_range[index]
                # A pose on the margin itself is not a strict interior.
                self.limit_interiors[joint.name] = (float(np.nextafter(lo + margin, np.inf)),
                                                    float(np.nextafter(hi - margin, -np.inf)))

        if floors:
            # This model was exported from the lowered diagnostic IR. Raise the
            # identified floor planes *only in the screen* to enforce clearance.
            ids = [i for i in range(self.model.ngeom) if self.model.geom_type[i] == mj.mjtGeom.mjGEOM_PLANE
                   and (m := re.fullmatch(r'collision_\d+_(.+)', self.model.geom(i).name)) and m[1] in floors]
            if native or len(ids) != len(floors):
                raise ProbeUnavailable('could not identify the lowered floor planes in the diagnostic collision model')
            for i in ids:
                # A plane's local Z follows its normal in the body frame.
                self.model.geom_pos[i] += FLOOR_CLEARANCE_M * rotation(self.model.geom_quat[i])[:, 2]
            mj.mj_setConst(self.model, self.data)

    def _names(self, kind, count):
        get = getattr(self.model, kind)
        names = [get(i).name for i in range(count)]
        used = set(filter(None, names))
        return {name or name_for(f'__mj_{kind}_{i}', used): i for i, name in enumerate(names)}

    def __call__(self, q):
        self.data.qpos[self.qadr] = q[0]
        self.mj.mj_fwdPosition(self.model, self.data)
        hits = active_pairs(self.data)
        deepest = sorted(hits, key=lambda pair: (hits[pair], pair))[:4]
        limits = active_limits(self.mj, self.model, self.data)
        return {**({'active_limits': limits} if limits else {}), 'active_pairs': len(hits), 'deepest': [
            {'distance_m': hits[pair], 'geoms': [self.model.geom(i).name or f'#{i}' for i in pair],
             'bodies': [self.model.body(self.model.geom_bodyid[i]).name for i in pair]}
            for pair in deepest]}


def select_configuration(ir, seed, canonical, native, evidence, *, budget=BUDGET, project=None):
    """Take the first admissible pose, without choosing by measured drive response."""
    evidence.update(seed=seed, budget=budget, screened=0, canonical_rejections=0, native_rejections=0, trials=[])
    intervals = _intervals(ir, getattr(canonical, 'limit_interiors', None))
    _, bounds, _, affine = intervals
    if project is not None:
        evidence['loop_rejections'] = 0
    rejected_limits = set()
    for attempt, q in _candidates(ir, seed, budget, intervals=intervals):
        trial = {'attempt': attempt}
        if project is not None:
            fit = project(q)
            if fit is None or any(not lo <= value <= hi or
                                  affine[name][0] is not None and min(value - lo, hi - value) <= 1e-6
                                  for (name, (lo, hi)), value in zip(bounds.items(), fit[0][0])):
                evidence['loop_rejections'] += 1
                continue
            q, tangent, metrics = fit
            trial['point_loops'] = metrics
        evidence['screened'] += 1
        result = canonical(q)
        trial.update(q=q[0].tolist(), canonical=result)
        if result['active_pairs'] or _has_active_limits(result):
            evidence['canonical_rejections'] += 1
        else:
            trial['native'] = native(q)
            if trial['native'] is None or not (trial['native']['active_pairs'] or _has_active_limits(trial['native'])):
                evidence['selected'] = trial
                return q if project is None else (q, tangent)
            evidence['native_rejections'] += 1
        active = [f"{row['kind']} {row['name']}" for state in (result, trial.get('native'))
                  for row in (state or {}).get('active_limits', ())]
        if active:
            evidence['limit_rejections'] = evidence.get('limit_rejections', 0) + 1
            rejected_limits.update(active)
        if len(evidence['trials']) < 8:
            evidence['trials'].append(trial)
    if project is not None and not evidence['screened']:
        raise ProbeUnavailable(f'no feasible interior scalar point-loop pose with a usable tangent within {budget} candidates')
    limits = '; active limit rows seen: ' + ', '.join(sorted(rejected_limits)) if rejected_limits else ''
    raise ProbeUnavailable(f'no contact-free actuator probe pose without active limit rows within {budget} '
                           f"deterministic candidates ({evidence['screened']} in range and screened); "
                           f'the linear oracle has no contact or limit Jacobian{limits}')
