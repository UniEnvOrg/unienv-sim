"""Author standing, passive physical overrides over source assets."""
from collections import defaultdict, deque
from functools import cache
import importlib.util
import math
from pathlib import Path

import numpy as np
from pxr import Gf, Usd, UsdGeom as Geom, UsdPhysics as Physics, UsdShade

from unienv_sim.assets._kinematics import quaternion, tensor
from unienv_sim.assets.importers.usd import _joint_targets, _orthogonal, _reflected_rotation, read_stage
from unienv_sim.assets.repair import inertia_from_collisions
from unienv_sim.physics.materials import material_class
from unienv_sim_assets.overlap import apply_home_overlap_filters
from unienv_sim_assets.publish import frame
from _bulk_artvip import replace_colliders
from _bulk_mdl import block_mdl
from _molmospaces_surface_mass import estimate


def _warehouse_units(original, stage, placement, correction=1.):
    """The native IsaacLab loader requires metres. Never rescale source files."""
    unit = Geom.GetStageMetersPerUnit(original)
    if unit not in (.01, 1.) or correction not in (.1, 1.):
        raise ValueError(f'Unexpected Warehouse units or correction: {unit}, {correction}')
    factor = unit * correction
    if factor == 1.:
        return
    Geom.SetStageMetersPerUnit(stage, 1.)
    root = Geom.Xformable(placement)
    old = root.GetOrderedXformOps()
    scale = root.AddScaleOp(Geom.XformOp.PrecisionDouble, 'uniEnvMeters')
    scale.Set(Gf.Vec3d(factor))
    root.SetXformOpOrder([scale, *old], root.GetResetXformStack())
    # Compare every mesh in SI before applying A5 yaw or grounding. Also
    # catches resetXformStack descendants that would bypass the unit op.
    before, after = Geom.XformCache(), Geom.XformCache()
    for prim in original.Traverse():
        if not prim.IsA(Geom.Mesh):
            continue
        wrapped = stage.GetPrimAtPath(prim.GetPath().ReplacePrefix(
            original.GetDefaultPrim().GetPath(), placement.GetPath()))
        src = np.asarray(before.GetLocalToWorldTransform(prim))[:, :3] * factor
        dst = np.asarray(after.GetLocalToWorldTransform(wrapped))[:, :3]
        if not np.allclose(src, dst, rtol=1e-8, atol=1e-9):
            raise ValueError(f'Warehouse metric transform mismatch: {prim.GetPath()}')


def _stand(stage, up, yaw, placement=None):
    # The THOR converter reports Z even on Y-up geometry. Use reviewed
    # collection defaults, not the layer token. Apply yaw about *standing* Z.
    standing = {'Y': Gf.Quatd(.5, .5, .5, .5), 'Z': Gf.Quatd(1.)}[up]
    rotation = Gf.Rotation(Gf.Vec3d.ZAxis(), yaw).GetQuat() * standing
    root = Geom.Xformable(placement or stage.GetDefaultPrim())
    old = root.GetOrderedXformOps()
    orient = root.AddOrientOp(Geom.XformOp.PrecisionDouble, 'uniEnvStanding')
    orient.Set(rotation)
    root.SetXformOpOrder([orient, *old], root.GetResetXformStack())
    # Centre XY on visible geometry, not guide proxies or stale extentsHints.
    bounds = Gf.Range3d()
    cache = Geom.XformCache()
    for p in stage.Traverse():
        if not p.IsA(Geom.Gprim):
            continue
        image = Geom.Imageable(p)
        if image.ComputeVisibility() == 'invisible' or image.ComputePurpose() == 'guide':
            continue
        matrix = cache.GetLocalToWorldTransform(p)
        if p.IsA(Geom.Mesh):
            pts = np.asarray(Geom.Mesh(p).GetPointsAttr().Get())
            if not pts.size:
                continue
            world = pts @ np.asarray(matrix)[:3, :3] + np.asarray(matrix)[3, :3]
            bounds.UnionWith(Gf.Vec3d(*world.min(0)))
            bounds.UnionWith(Gf.Vec3d(*world.max(0)))
        else:
            lo, hi = Geom.Boundable(p).ComputeExtent(Usd.TimeCode.Default())
            bounds.UnionWith(Gf.BBox3d(Gf.Range3d(Gf.Vec3d(lo), Gf.Vec3d(hi)), matrix).ComputeAlignedRange())
    if bounds.IsEmpty():
        raise ValueError('No visible geometry')
    x, y, _ = bounds.GetMidpoint()
    op = root.AddTranslateOp(Geom.XformOp.PrecisionDouble, 'uniEnvBase')
    op.Set(Gf.Vec3d(-x, -y, 0.))
    root.SetXformOpOrder([op, orient, *old], root.GetResetXformStack())
    return max(bounds.GetSize()) * Geom.GetStageMetersPerUnit(stage)


def _passive(stage):
    removed = 0
    for p in stage.TraverseAll():
        if any(prop.GetName().startswith('omni:scripting:') for prop in p.GetProperties()):
            raise ValueError('Unexpected scripting property')
        for schema in p.GetAppliedSchemas():
            if not schema.startswith('PhysicsDriveAPI:'):
                continue
            instance = schema.split(':', 1)[1]
            drive = Physics.DriveAPI(p, instance)
            targets = (drive.GetTargetPositionAttr(), drive.GetTargetVelocityAttr())
            if drive.GetTypeAttr().Get() == 'acceleration' or any(
                    attr.Get() or any(attr.Get(t) for t in attr.GetTimeSamples()) for attr in targets):
                for attr in p.GetAuthoredAttributes():
                    if attr.GetName().startswith(f'drive:{instance}:'):
                        attr.Block()
                p.RemoveAPI(Physics.DriveAPI, instance)
                removed += 1
    return removed


def _body(joint, i):
    return (joint.GetBody0Rel(), joint.GetBody1Rel())[i]


def _ends(joint):
    return tuple(_body(joint, i).GetTargets()[0] for i in (0, 1))


def _collapse(stage, root, joints):
    """Re-express anchors in the real base, irrespective of endpoint ordering."""
    prim = stage.GetPrimAtPath(root)
    mass = Physics.MassAPI(prim).GetMassAttr()
    if (not mass or not mass.HasAuthoredValueOpinion() or not 0 <= mass.Get() <= 1e-6 or
            any(p.IsA(Geom.Gprim) for p in Usd.PrimRange(prim))):
        return root
    fixed = [j for j in joints if j.GetPrim().IsA(Physics.FixedJoint) and root in _ends(j)]
    if len(fixed) != 1:
        return root
    weld, = fixed
    base, = (p for p in _ends(weld) if p != root)
    cache = Geom.XformCache()
    old = cache.GetLocalToWorldTransform(prim)
    new = cache.GetLocalToWorldTransform(stage.GetPrimAtPath(base))
    transform = old * new.GetInverse()
    delta = new.ExtractRotationQuat().GetInverse() * old.ExtractRotationQuat()
    joints.remove(weld)
    for j in joints:
        for i, endpoint in enumerate(_ends(j)):
            if endpoint == root:
                pos = getattr(j, f'GetLocalPos{i}Attr')()
                rot = getattr(j, f'GetLocalRot{i}Attr')()
                pos.Set(Gf.Vec3f(transform.Transform(Gf.Vec3d(pos.Get()))))
                rot.Set(Gf.Quatf((delta * Gf.Quatd(rot.Get())).GetNormalized()))
                _body(j, i).SetTargets([base])
    weld.GetPrim().SetActive(False)
    prim.SetActive(False)
    Physics.ArticulationRootAPI.Apply(stage.GetPrimAtPath(base))
    return base


def _reverse(j):
    a, b = _ends(j)
    _body(j, 0).SetTargets([b])
    _body(j, 1).SetTargets([a])
    for field in ('Pos', 'Rot'):
        left, right = (getattr(j, f'GetLocal{field}{i}Attr')() for i in (0, 1))
        x, y = left.Get(), right.Get()
        left.Set(y)
        right.Set(x)
    for cls in (Physics.RevoluteJoint, Physics.PrismaticJoint):
        if j.GetPrim().IsA(cls):
            axis = cls(j.GetPrim())
            lo, hi = axis.GetLowerLimitAttr(), axis.GetUpperLimitAttr()
            a, b = lo.Get(), hi.Get()
            lo.Set(-b)
            hi.Set(-a)


# Reviewed loose groups, by ArtVIP package slug and source body name.
_LOOSE_ROLES = {
    'loft_bed_with_desk_bed_and_table002': {'E_pillow_242': 'pillow', 'E_pillow_1_243': 'pillow'},
    'loft_bed_with_desk_bed_and_table003': {'E_pillow1_84': 'pillow', 'E_pillow_93': 'pillow'},
    'loft_bed_with_desk_bed_and_table006': {'E_pillow_121': 'pillow', 'E_blanket_65': 'blanket'},
    'loft_bed_with_desk_bed_and_table009': {'E_pillow1_150': 'pillow', 'E_pillow2_151': 'pillow'},
    'table_dressing_table003': {'E_mirror_54': 'mirror'},
    'table_dressing_table009': {'E_mirror_51': 'mirror'},
    'water_dispenser': {'E_Teapot_01_93': 'teapot', 'E_Teapot_02_88': 'teapot'},
}


@cache
def _assembly_recovery():
    path = Path(__file__).resolve().parents[1] / 'library/objects/simready/assembly_recovery.py'
    spec = importlib.util.spec_from_file_location('assembly_recovery', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _filter_welded_islands(stage, recovery, bodies, loose):
    # MuJoCo suppresses contacts within an entire fixed-joint island,
    # not just between a parent and its direct fixed child. Match that
    # for each new weld, leaving all original-original pairs alone.
    fixed = []
    for prim in stage.Traverse():
        if prim.IsA(Physics.FixedJoint):
            joint = Physics.Joint(prim)
            if joint.GetJointEnabledAttr().Get() and all(_body(joint, i).GetTargets() for i in (0, 1)):
                fixed.append(joint)
    for island in recovery._groups(stage, bodies, fixed).values():
        paths = {p.GetPath() for p in island}
        for path in sorted(loose & paths):
            if len(paths) < 2:
                continue
            api = Physics.FilteredPairsAPI.Apply(bodies[path])
            rel = api.CreateFilteredPairsRel()
            for other in sorted(paths - {path}):
                rel.AddTarget(other)
            yield (f'Collisions between welded {path.name} and the other bodies of its '
                   'welded island filtered, as for one rigid part')


def _connect_artvip(stage, original, roles):
    """Preserve world joints of secondary components before removing the base anchor."""
    bodies = {p.GetPath(): p for p in stage.Traverse()
              if p.HasAPI(Physics.RigidBodyAPI) and Physics.RigidBodyAPI(p).GetRigidBodyEnabledAttr().Get()}
    if len(bodies) < 2:
        return [], 0
    joints, anchors = [], []
    for p in stage.Traverse():
        if not p.IsA(Physics.Joint):
            continue
        j = Physics.Joint(p)
        if not j.GetJointEnabledAttr().Get():
            continue
        a, b = (_body(j, i).GetTargets() for i in (0, 1))
        if len(a) > 1 or len(b) > 1 or not (a or b):
            raise ValueError('Invalid joint endpoints')
        if a and b:
            joints.append(j)
        else:
            anchors.append((j, (a or b)[0], 1 if a else 0))
    recovery = _assembly_recovery()
    groups = recovery._groups(stage, bodies, joints)
    main = recovery._main(groups)
    notes, swapped = [], 0
    for j, path, empty in anchors:
        if path == main:
            continue
        if path not in bodies:
            raise ValueError(f'Expected rigid body for world joint {j.GetPath()}: {path}')
        if bodies[path] in groups[main]:
            # Redundant anchor on a body already jointed to the main tree:
            # deactivate it as before (placement decides fixation).
            continue
        # Empty endpoints are in *source* world, before the standing transform.
        xf = Geom.XformCache().GetLocalToWorldTransform(original.GetPrimAtPath(main))
        rotation = recovery._rotation(xf)
        _body(j, empty).SetTargets([main])
        if empty == 1:
            _reverse(j)
            swapped += 1
        pos, rot = j.GetLocalPos0Attr(), j.GetLocalRot0Attr()
        pos.Set(Gf.Vec3f(xf.GetInverse().Transform(Gf.Vec3d(pos.Get()))))
        rot.Set(Gf.Quatf((rotation.GetInverse() * Gf.Quatd(rot.Get())).GetNormalized()))
        joints.append(j)
        kind = j.GetPrim().GetTypeName().removeprefix('Physics').removesuffix('Joint').lower()
        notes.append(f'World {kind or "generic"} joint {str(j.GetPath())[1:]} re-anchored to '
                     f'{str(main)[1:]} at its authored world frame')
    if len(groups) > 1:
        groups = recovery._groups(stage, bodies, joints)
        if len(groups) > 1:
            # Every body of a loose group, not only its root: fixed members
            # join the main island too once the group is welded.
            loose = {p.GetPath() for root in set(groups) - {recovery._main(groups)} for p in groups[root]}
            notes.append(recovery._weld(stage, bodies, joints, roles))
            notes.extend(_filter_welded_islands(stage, recovery, bodies, loose))
    return notes, swapped


def _orient_joints(stage, thor, *, original=None, artvip_id=None, reanchor=True):
    notes, swapped = [], 0
    if reanchor and not thor:
        notes, swapped = _connect_artvip(stage, original or stage, _LOOSE_ROLES.get(artvip_id, {}))
    joints, roots = [], set()
    anchors = 0
    for p in list(stage.Traverse()):
        if p.HasAPI(Physics.ArticulationRootAPI) and p.HasAPI(Physics.RigidBodyAPI):
            roots.add(p.GetPath())
        if p.IsA(Physics.Joint):
            j = Physics.Joint(p)
            a, b = (_body(j, i).GetTargets() for i in (0, 1))
            if len(a) > 1 or len(b) > 1 or not (a or b):
                raise ValueError('Invalid joint endpoints')
            if not a or not b:
                roots.update(a or b)
                p.SetActive(False)
                anchors += 1
            else:
                joints.append(j)
    collapsed = 0
    if thor:
        for old in sorted(roots):
            base = _collapse(stage, old, joints)
            if base != old:
                roots.remove(old)
                roots.add(base)
                collapsed += 1
    graph = defaultdict(set)
    for j in joints:
        a, b = _ends(j)
        graph[a].add(b)
        graph[b].add(a)
    # Without a physical articulation root or world anchor there is no
    # distance ordering to impose. Keep that component's source direction.
    queue = deque(roots)
    depth = dict.fromkeys(roots, 0)
    while queue:
        node = queue.popleft()
        for child in graph[node]:
            if child not in depth:
                depth[child] = depth[node] + 1
                queue.append(child)
    for j in joints:
        a, b = _ends(j)
        if depth.get(a, 0) > depth.get(b, 0):
            _reverse(j)
            swapped += 1
    changes = dict(world_anchors=anchors, collapsed_datums=collapsed, joints_swapped=swapped)
    if notes:
        changes['assembly_notes'] = notes
    return changes


def _repair_artvip_joints(stage):
    """Align small pivot discrepancies without moving any source body."""
    cache = Geom.XformCache()
    units = Geom.GetStageMetersPerUnit(stage)
    edits = {}
    corrections = []
    bodies, graph, children = set(), defaultdict(list), set()
    scalar = rooted = False
    for prim in stage.Traverse():
        if prim.HasAPI(Physics.RigidBodyAPI) and Physics.RigidBodyAPI(prim).GetRigidBodyEnabledAttr().Get():
            bodies.add(prim.GetPath())
        rooted |= prim.HasAPI(Physics.ArticulationRootAPI)
        if not prim.IsA(Physics.Joint):
            continue
        joint = Physics.Joint(prim)
        if not joint.GetJointEnabledAttr().Get():
            continue
        if any(len(_body(joint, i).GetTargets()) != 1 for i in (0, 1)):
            raise ValueError('Invalid joint endpoints after normalisation')
        parent, child = _ends(joint)
        scalar |= prim.IsA(Physics.RevoluteJoint) or prim.IsA(Physics.PrismaticJoint)
        graph[parent].append(child)
        children.add(child)
        frames = []
        for i, path in enumerate((parent, child)):
            body = stage.GetPrimAtPath(path)
            matrix = cache.GetLocalToWorldTransform(body)
            # Scale belongs in the point transform, not in the rotation.
            body_rot = _reflected_rotation(Gf, matrix) if body.HasAPI(Physics.RigidBodyAPI) else None
            if body_rot is None:
                body_rot = Gf.Matrix3d(_orthogonal(np.asarray(matrix)[:3, :3])).ExtractRotation()
            rotation = body_rot.GetQuat()
            pos = getattr(joint, f'GetLocalPos{i}Attr')().Get()
            rot = getattr(joint, f'GetLocalRot{i}Attr')().Get()
            frames.append((matrix.Transform(Gf.Vec3d(pos)), (rotation * Gf.Quatd(rot)).GetNormalized(),
                           matrix, rotation))
        (p0, q0, _, _), (p1, q1, matrix, rotation) = frames
        mm = (p0 - p1).GetLength() * units * 1000
        delta = q0 * q1.GetInverse()
        degrees = 2 * math.degrees(math.atan2(delta.GetImaginary().GetLength(), abs(delta.GetReal())))
        mismatch = f'{mm:.6g} mm / {degrees:.6g}°'
        if mm > 10 or degrees > 2:
            raise ValueError(f'joint anchor gap: {prim.GetPath()} {mismatch}')
        if mm <= 1e-4 and degrees <= 1e-5:  # float32 roundoff
            continue
        joint.GetLocalPos1Attr().Set(Gf.Vec3f(matrix.GetInverse().Transform(p0)))
        joint.GetLocalRot1Attr().Set(Gf.Quatf(rotation.GetInverse() * q0))
        corrections.append(f'joint {prim.GetName()} child anchor re-expressed from parent pivot; '
                           f'source mismatch {mismatch}')
    if corrections:
        edits['joint_anchor_corrections'] = corrections
    if scalar and not rooted:
        roots = bodies - children
        if len(roots) != 1:
            raise ValueError('Invalid articulation tree: expected one root')
        root, = roots
        seen, todo = set(), [root]
        while todo:
            node = todo.pop()
            if node in seen:
                raise ValueError('Invalid articulation tree: cycle or multiple parents')
            seen.add(node)
            todo.extend(graph[node])
        if seen != bodies or not graph.keys() <= seen:
            raise ValueError('Invalid articulation tree: disconnected')
        Physics.ArticulationRootAPI.Apply(stage.GetPrimAtPath(root))
        edits['articulation_root'] = f'articulation root authored on {str(root).removeprefix("/")}'
    return edits


def _contact(stage, material):
    path = stage.GetDefaultPrim().GetPath().AppendChild('UniEnvDryContact')
    if stage.GetPrimAtPath(path):
        raise ValueError('Reserved contact material name already in use')
    mat = UsdShade.Material.Define(stage, path)
    api = Physics.MaterialAPI.Apply(mat.GetPrim())
    api.CreateStaticFrictionAttr(material.static_friction)
    api.CreateDynamicFrictionAttr(material.dynamic_friction)
    api.CreateRestitutionAttr(0.)
    for p in stage.Traverse():
        if p.HasAPI(Physics.CollisionAPI):
            UsdShade.MaterialBindingAPI.Apply(p).Bind(mat, materialPurpose='physics')


def _density_screen(mass, volume, material):
    # SimReady D-/D+ density screen on summed convex volumes, ±10%.
    high = 10000 if material in ('steel', 'aluminium') else 3000
    return volume > 0 and 27 <= mass / volume <= high * 1.1


def _distribute(ir, category, base, csv_mass=None):
    name = category['material']
    density = material_class(name).density
    lo, hi = category['mass_kg_range']
    if not 0 < lo <= hi or not math.isfinite(hi):
        raise ValueError('Invalid category mass range')
    if category['shell']:
        thickness = .006 if name in ('wood', 'laminate', 'softwood', 'hardwood') else .002
        # Unit mass gives both the unique area and the unit-normalized
        # per-link distribution, without a second triangle pass.
        rows = estimate(ir, 1.)
        raw = sum(v[0] for v in rows.values()) * thickness * density
        parts = {k: v[1:] for k, v in rows.items()}
        distribution = f'Unique visual shell area, {thickness*1000:g} mm wall'
    else:
        parts = {}
        for link in ir.links:
            if link.collisions:
                obj, _ = inertia_from_collisions(link.collisions, base, density=density)
                parts[link.name] = obj.mass, obj.com, tensor(obj.inertia)
        raw = sum(row[0] for row in parts.values())
        distribution = 'Integrated solid collider volumes'
    if not math.isfinite(raw) or raw <= 0:
        raise ValueError('No usable mass geometry')
    total = float(min(hi, max(lo, raw)))
    screen = {}
    if csv_mass is not None and math.isfinite(csv_mass) and csv_mass > 0:
        from scipy.spatial import ConvexHull
        volume = 0.
        for link in ir.links:
            for geom in link.collisions:
                vertices = getattr(geom.geometry, 'vertices', ())
                if not len(vertices):
                    raise ValueError('Expected mesh for Warehouse mass screen')
                points = np.asarray(vertices)
                if np.linalg.matrix_rank(points - points.mean(axis=0)) == 3:
                    volume += ConvexHull(points).volume
        used = _density_screen(csv_mass, volume, name)
        screen.update(source_mass_kg=csv_mass, hull_volume_m3=volume, source_mass_used=used)
        if used:
            total = csv_mass
    scale = total if category['shell'] else total / raw
    scaled = {k: (m * scale, c, I * scale) for k, (m, c, I) in parts.items()}
    return scaled, dict(**screen, mass_kg=total, unclamped_kg=float(raw),
                        mass_distribution=f'{distribution}; estimate at {density:g} kg/m³, normalized to assembly mass.')


def _home_filters(stage, ir):
    _, pairs = apply_home_overlap_filters(ir)
    paths = {link.name: link.source.element_path for link in ir.links}
    for a, b in pairs:
        api = Physics.FilteredPairsAPI.Apply(stage.OverridePrim(paths[a]))
        api.CreateFilteredPairsRel().AddTarget(paths[b])
    basis = f'Excluded {len(pairs)} link pairs whose collision solids intersect at the rest pose: {pairs}.'
    if pairs:
        basis += ' These parts may pass through each other when moved.'
    return basis


def _thicken_shell(moments, mass, meters):
    """Correct near-planar principal moments in place, in stage units."""
    delta = mass * (.002 / meters)**2 / 12
    if moments[0] + moments[1] - moments[2] >= 2 * delta:
        return False
    # Uniform thickness adds variance only along the plane normal. USD
    # rotates the corrected diagonal back with the same principal axes.
    moments[:2] += delta
    return True


def _physics(stage, path, category, csv_mass=None, placement=None):
    # Read the composed stage, not the file import which rebases a lone
    # dynamic link onto the model origin. Author SI integrals in link space.
    ir = read_stage(stage)
    # Ground the lowest enabled collision point at home, including guide
    # meshes. G13 works in metres; USD translations use stage units. This
    # rigid translation leaves all local mass integrals and overlaps intact.
    collisions, _ = frame._new_clouds(ir, frame._home(ir))
    if not collisions:
        raise ValueError('no-collider')
    bottom = min(float(points[:, 2].min()) for points in collisions.values())
    placement = placement or stage.GetDefaultPrim()
    offset = placement.GetAttribute('xformOp:translate:uniEnvBase')
    x, y, _ = offset.Get()
    offset.Set(Gf.Vec3d(x, y, -bottom / Geom.GetStageMetersPerUnit(stage)))
    if placement != stage.GetDefaultPrim():
        # Static fixture: the standing transform is inside the link frame.
        ir = read_stage(stage)
    parts, result = _distribute(ir, category, path.parent, csv_mass)
    result['collision_filter_basis'] = _home_filters(stage, ir)
    cache = Geom.XformCache()
    meters = Geom.GetStageMetersPerUnit(stage)
    kg = Physics.GetStageKilogramsPerUnit(stage)
    endpoints = {owner for _, owner in _joint_targets(Physics, stage, stage.Traverse(Usd.TraverseInstanceProxies()))}
    for link in ir.links:
        if link.name not in parts:
            continue
        prim = stage.GetPrimAtPath(link.source.element_path)
        m, center, inertia = parts[link.name]
        # Undo the importer's scaled link coordinates for the COM only;
        # principal moments are expressed in squared stage length units.
        matrix = cache.GetLocalToWorldTransform(prim)
        linear = np.asarray(matrix)[:3, :3].T * meters
        rot = _reflected_rotation(Gf, matrix) if prim.GetPath() in endpoints else None
        local = (np.asarray(Gf.Matrix3d(rot)) if rot is not None else _orthogonal(linear).T) @ linear
        center = np.linalg.solve(local, center)
        diag, axes = np.linalg.eigh(inertia / (kg * meters**2))
        if min(diag) <= 0:
            raise ValueError('Nonphysical inertia')
        if _thicken_shell(diag, m / kg, meters):
            note = 'thin-shell inertia given 2 mm thickness'
            prim.SetCustomDataByKey('uniEnv:physicsNote', note)
            result.setdefault('inertia_notes', []).append(f'{link.name}: {note}')
        for col in axes.T:
            if col[np.argmax(abs(col))] < 0:
                col *= -1
        if np.linalg.det(axes) < 0:
            axes[:, -1] *= -1
        api = Physics.MassAPI.Apply(prim)
        api.CreateMassAttr().Set(float(m / kg))
        api.CreateCenterOfMassAttr().Set(Gf.Vec3f(*map(float, center)))
        api.CreateDiagonalInertiaAttr().Set(Gf.Vec3f(*map(float, diag)))
        api.CreatePrincipalAxesAttr().Set(Gf.Quatf(*map(float, quaternion(axes))))
    return result


def _unique_joint_names(stage):
    # Native Isaac DOF names are USD basenames, even across different bodies.
    groups = defaultdict(list)
    for prim in stage.Traverse():
        if prim.IsA(Physics.Joint):
            groups[prim.GetName()].append(prim.GetPath())
    reserved = set(groups)
    renamed = {}
    for path in sorted(path for paths in groups.values() if len(paths) > 1 for path in paths):
        joint = stage.GetPrimAtPath(path)
        parent = path.GetParentPath()
        stem = f'{parent.name}_{path.name}'
        name, suffix = stem, 2
        while name in reserved or stage.GetPrimAtPath(parent.AppendChild(name)):
            name = f'{stem}_{suffix}'
            suffix += 1
        reserved.add(name)
        copy = stage.DefinePrim(parent.AppendChild(name), joint.GetTypeName())
        # Preserve the composed API list (including multiple-apply instances
        # and schemas unknown to this USD installation), not a single layer.
        metadata = joint.GetAllAuthoredMetadata()
        for key in ('apiSchemas', 'customData'):
            if key in metadata:
                copy.SetMetadata(key, metadata[key])
        for prop in joint.GetAuthoredProperties():
            prop.FlattenTo(copy)
        joint.SetActive(False)
        renamed[str(path).removeprefix('/')] = name
    return renamed


def _check_colliders(stage, *, dynamic=False):
    if dynamic and not any(p.HasAPI(Physics.RigidBodyAPI)
                           and Physics.RigidBodyAPI(p).GetRigidBodyEnabledAttr().Get()
                           and not Physics.RigidBodyAPI(p).GetKinematicEnabledAttr().Get()
                           for p in stage.Traverse()):
        raise ValueError('no-collider: no dynamic owner')
    # A nested body's collider cannot stand in for its parent's.
    owners = set()
    for p in stage.Traverse():
        if p.HasAPI(Physics.CollisionAPI) and Physics.CollisionAPI(p).GetCollisionEnabledAttr().Get():
            while p and not p.HasAPI(Physics.RigidBodyAPI):
                p = p.GetParent()
            if p:
                owners.add(p.GetPath())
    for p in stage.Traverse():
        if (p.HasAPI(Physics.RigidBodyAPI) and Physics.RigidBodyAPI(p).GetRigidBodyEnabledAttr().Get()
                and p.GetPath() not in owners):
            raise ValueError(f'no-collider: {p.GetPath()}')


def deactivate_physics_scenes(stage):
    """Mask source scene settings in the wrapper; the host owns the world."""
    paths = sorted(p.GetPath() for p in stage.Traverse(Usd.TraverseInstanceProxies()) if p.IsA(Physics.Scene))
    if not paths:
        return None
    for path in reversed(paths):  # Mask descendants before their ancestors.
        stage.OverridePrim(path).SetActive(False)
    # Use pseudo-root-relative selectors in attribution, not filesystem paths.
    names = ', '.join(str(path).removeprefix('/') for path in paths)
    return f'Source PhysicsScene {names} deactivated; scene settings come from the host world'


def normalize(source, path, category, *, thor, up, yaw, mdl_assets=None, report=None, warehouse=None,
              artvip_id=None):
    original = Usd.Stage.Open(str(source))
    if original.GetCompositionErrors() or not original.GetDefaultPrim():
        raise ValueError('Invalid USD composition or default prim')
    stage = Usd.Stage.CreateNew(str(path))
    layer = stage.GetRootLayer()
    static = warehouse is not None and category['kind'] == 'fixture'
    if static:
        # The native static scene root is also the IR link frame. Keep it
        # identity and apply units, yaw and grounding to the reference below.
        stage.SetDefaultPrim(Geom.Xform.Define(stage, '/UniEnv').GetPrim())
        placement = Geom.Xform.Define(stage, '/UniEnv/Source').GetPrim()
        placement.GetReferences().AddReference('./source/' + source.name)
    else:
        layer.subLayerPaths = ['./source/' + source.name]
        layer.defaultPrim = original.GetDefaultPrim().GetName()
        placement = stage.GetDefaultPrim()
    scene_note = deactivate_physics_scenes(stage)
    Geom.SetStageUpAxis(stage, Geom.Tokens.z)
    Geom.SetStageMetersPerUnit(stage, Geom.GetStageMetersPerUnit(original))
    Physics.SetStageKilogramsPerUnit(stage, Physics.GetStageKilogramsPerUnit(original))
    if warehouse is not None:
        _warehouse_units(original, stage, placement, warehouse.scale)
    extent_m = _stand(stage, up, yaw, placement)
    changes = dict(source_up=up, yaw_deg=yaw)
    if not thor and warehouse is None:
        corrections = _assembly_recovery().normalize_joint_limits(stage, artvip_id)
        if corrections:
            changes['joint_limit_corrections'] = corrections
    changes['drives_removed'] = _passive(stage)
    changes.update(_orient_joints(stage, thor, original=original, artvip_id=artvip_id,
                                 reanchor=warehouse is None))
    renamed = _unique_joint_names(stage)
    if renamed:
        changes['renamed_joints'] = renamed
    count = 0
    if warehouse is not None:
        changes['source_meters_per_unit'] = Geom.GetStageMetersPerUnit(original)
        if warehouse.scale != 1.:
            changes['source_longest_side_m'] = extent_m / warehouse.scale
    dynamic = warehouse is not None and category['kind'] == 'object'
    if warehouse is not None:
        if any(p.HasAPI(Physics.RigidBodyAPI) or p.IsA(Physics.Joint) for p in stage.Traverse()):
            raise ValueError('Expected static Warehouse source')
        root = stage.GetDefaultPrim()
        root.SetDisplayName(root.GetDisplayName() or root.GetName())
        root.SetCustomDataByKey("unienvSimLink", True)
        for site in warehouse.removed:
            relative = site.removeprefix('/RootNode/')
            stage.OverridePrim(placement.GetPath().AppendPath(relative)).GetReferences().SetReferences([])
        if dynamic:
            Physics.RigidBodyAPI.Apply(stage.GetDefaultPrim()).CreateRigidBodyEnabledAttr(True)
        else:
            # Give the static geometry an actual link for the mass integrals,
            # not the USD pseudo-root. MassAPI does not enable dynamics.
            Physics.MassAPI.Apply(stage.GetDefaultPrim())
            stage.GetDefaultPrim().SetCustomDataByKey("unienvSimSceneRoot", True)
    if not thor:
        if warehouse is None:
            changes.update(_repair_artvip_joints(stage))
        # Record selectors relative to the USD pseudo-root: absolute paths
        # would be ambiguous with host filesystem paths in attribution.
        blocked, origins, unused = block_mdl(stage, source.parent.resolve(), mdl_assets or {})
        if unused:
            changes['deactivated_mdl_materials'] = [p.removeprefix('/') for p in unused]
        if origins:
            changes['mdl_preview_from'] = origins
        if blocked:
            changes['blocked_mdl_outputs'] = [p.removeprefix('/') for p in blocked]
        stats = {}
        try:
            if dynamic and source.stem == 'sm_stationery_markers_alcohol_a01_simready_01':
                from _bulk_warehouse import marker_hulls
                replaced = marker_hulls(stage, stats)
            else:
                static_slabs = ()
                if warehouse is not None:
                    from _bulk_warehouse import planar_colliders
                    static_slabs = planar_colliders(stage, stats)
                replaced, count, slabs, baked = replace_colliders(
                    stage, stats=stats, static_slabs=static_slabs,
                    static_frame=placement if static else None, retry_coacd=warehouse is None,
                    compensate_reflections=warehouse is None)
        finally:
            # Keep measurements from processed parts even if a later
            # part fails volume validation or decomposition.
            # Cache state belongs to the run report, never the attribution.
            hits = stats.pop('coacd_cache_hits', 0)
            if report is not None:
                report['coacd_cache_hits'] = hits
                report['convex_shortcuts'] = stats.get('convex_shortcuts', 0)
                report.update(stats)
        changes.update(stats)
        if replaced:
            changes['disabled_colliders'] = [p.removeprefix('/') for p in replaced]
    _check_colliders(stage, dynamic=dynamic)
    material = material_class(category['material'])
    _contact(stage, material)
    layer.Save()
    physics = _physics(stage, path, category, warehouse.csv_mass if warehouse else None, placement)
    if 'marker_hulls' in changes:
        physics['collision_basis'] = ('Collision simplified to one convex hull per pen and one for the holder '
                                      '(source has 74 collider meshes)')
    if count or changes.get('budget_notes'):
        basis = list(stats.get('budget_notes', ()))
        planar = sum(slabs.values())
        if baked:
            changes['reflected_colliders'] = [p.removeprefix('/') for p in baked]
        lossless = sum(baked.values())
        if lossless:
            basis.append(f'{lossless} reflected source colliders baked to link space (lossless)')
        # A reflected collider that also needs a slab or decomposition
        # is counted only by the corresponding lossy operation.
        shortcuts = stats.get('convex_shortcuts', 0)
        if shortcuts:
            basis.append(f'Near-convex solids replaced by single hulls (volume ratio ≤ 1.10): {shortcuts}')
        copies = stats.get('compensated_source_colliders', ())
        decomposed = count - planar - lossless - shortcuts - len(copies) - len(stats.get('budget_hulls', ()))
        if decomposed:
            modes = {mode for path, mode in replaced.items()
                     if path not in slabs and not baked.get(path) and path[1:] not in copies}
            kind = 'SDF' if modes == {'sdf'} else 'non-convex'
            basis.append(f'Source {kind} collider replaced by {decomposed} CoACD convex pieces')
        if planar:
            changes['planar_colliders'] = [p.removeprefix('/') for p, n in slabs.items() if n]
            unit = 'piece' if planar == 1 else 'pieces'
            basis.append(f'Source planar collider replaced by a 2 mm slab ({planar} convex {unit})')
        if stats.get('collider_reflection_compensated'):
            basis.append('Collision hulls under mirrored bodies are authored with a compensating point reflection '
                         'so every simulator sees positive shape scale; world geometry unchanged')
            if copies:
                basis.append(f'{len(copies)} source convex-hull colliders replaced by exact compensated copies; '
                             'the source meshes remain visual-only: ' + ', '.join(copies))
        physics['collision_basis'] = '. '.join(basis)
    if scene_note:
        physics['collision_basis'] = '. '.join(filter(None, (physics.get('collision_basis'), scene_note)))
    layer.Save()
    if stage.GetCompositionErrors():
        raise ValueError('Wrapper composition errors')
    physics.update(material_class=category['material'], static_friction=material.static_friction,
                   dynamic_friction=material.dynamic_friction, restitution=0.,
                   contact_basis='Estimated dry material priors, zero restitution; not measured.')
    return changes, physics
