"""Opt-in joint-frame recovery for static USD intakes, in the wrapper edit target."""

import math

import numpy as np
from pxr import Gf, Usd, UsdGeom, UsdPhysics as P


def _endpoint(stage, cache, joint, side):
    targets = getattr(joint, f'GetBody{side}Rel')().GetForwardedTargets()
    if len(targets) != 1 or not stage.GetPrimAtPath(targets[0]):
        raise ValueError(f'Expected one joint target: {joint.GetPath()} body{side}')
    # The relationship can target a mesh below the rigid body. Apply its full
    # world matrix to points, but never apply scale to a frame orientation.
    target = stage.GetPrimAtPath(targets[0])
    matrix = cache.GetLocalToWorldTransform(target)
    if not matrix.GetDeterminant3() > 0:
        raise ValueError(f'Singular or reflected joint target: {targets[0]}')
    rotation = Gf.Transform(matrix).GetRotation().GetQuat()
    pos = getattr(joint, f'GetLocalPos{side}Attr')()
    rot = getattr(joint, f'GetLocalRot{side}Attr')()
    if pos.GetNumTimeSamples() or rot.GetNumTimeSamples():
        raise ValueError(f'Animated joint frame: {joint.GetPath()}')
    point = matrix.Transform(Gf.Vec3d(pos.Get()))
    local = Gf.Quatd(rot.Get())
    if not local.GetLength() > 0 or not np.isfinite(point).all():
        raise ValueError(f'Invalid joint frame: {joint.GetPath()}')
    orientation = (rotation * local).GetNormalized()
    return target, matrix, rotation, point, orientation


def _hinge_distances(cache, target, pivots, axis):
    while target and not target.HasAPI(P.RigidBodyAPI):
        target = target.GetParent()
    if not target:
        raise ValueError('No rigid owner for hinge child')
    nearest = np.full(2, np.inf)
    subtree = iter(Usd.PrimRange(target, Usd.TraverseInstanceProxies()))
    for prim in subtree:
        if prim != target and prim.HasAPI(P.RigidBodyAPI):
            subtree.PruneChildren()
            continue
        if not prim.IsA(UsdGeom.Mesh):
            continue
        mesh = UsdGeom.Mesh(prim)
        collision = prim.HasAPI(P.CollisionAPI) and P.CollisionAPI(prim).GetCollisionEnabledAttr().Get()
        if not collision and (mesh.ComputeVisibility() == 'invisible' or mesh.ComputePurpose() == 'guide'):
            continue
        points = mesh.GetPointsAttr().Get()
        if not points:
            continue
        matrix = np.asarray(cache.GetLocalToWorldTransform(prim))
        world = np.asarray(points) @ matrix[:3, :3] + matrix[3, :3]
        for i, pivot in enumerate(pivots):
            distances = np.linalg.norm(np.cross(world - pivot, axis), axis=1)
            nearest[i] = min(nearest[i], distances.min())
    if not np.isfinite(nearest).all():
        raise ValueError(f'No usable child vertices for hinge at {target.GetPath()}')
    return nearest


def _shift(joint, drive_name, home):
    """USD angular coordinates are degrees; linear coordinates are stage units."""
    attrs = [joint.GetLowerLimitAttr(), joint.GetUpperLimitAttr()]
    drive = P.DriveAPI.Get(joint.GetPrim(), drive_name)
    if drive:
        attrs.append(drive.GetTargetPositionAttr())
    for attr in attrs:
        if attr.GetNumTimeSamples():
            raise ValueError(f'Animated coordinate: {attr.GetPath()}')
        value = attr.Get()
        if math.isfinite(value):
            attr.Set(value - home)


def _repair(stage, cache, prim, mm_per_unit, reviewed=None):
    joint = P.Joint(prim)
    if not joint.GetJointEnabledAttr().Get():
        return None
    ends = (joint.GetBody0Rel(), joint.GetBody1Rel())
    if prim.IsA(P.FixedJoint) and not all(rel.GetForwardedTargets() for rel in ends):
        return None  # World anchors belong to the wrapper's placement policy.
    frames = [_endpoint(stage, cache, joint, i) for i in (0, 1)]
    (_, _, _, p, a), (child, _, _, c, b) = frames
    delta = (a.GetInverse() * b).GetNormalized()
    mm = (c - p).GetLength() * mm_per_unit
    degrees = math.degrees(2 * math.atan2(delta.GetImaginary().GetLength(), abs(delta.GetReal())))
    linear = prim.IsA(P.PrismaticJoint)
    if reviewed is None and mm <= 10 and degrees <= 2:
        # Include sliders already at a non-zero stop (e.g. shelf 13), not
        # every tiny discrepancy that normal intake already accepts.
        if not linear or mm <= 0.01:
            return None
        slider = P.PrismaticJoint(prim)
        if slider.GetLowerLimitAttr().Get() <= 0 <= slider.GetUpperLimitAttr().Get():
            return None
    path = str(prim.GetPath()).lstrip('/')
    keep, rule, detail = 0, 'fixed-reanchor', ''
    if not prim.IsA(P.FixedJoint):
        if not (linear or prim.IsA(P.RevoluteJoint)):
            raise ValueError(f'Unsupported joint: {path}')
        scalar = (P.PrismaticJoint if linear else P.RevoluteJoint)(prim)
        local = Gf.Vec3d.Axis('XYZ'.index(scalar.GetAxisAttr().Get()))
        axis = a.Transform(local)
        if (axis - b.Transform(local)).GetLength() > 1e-5:
            raise ValueError(f'Joint axes disagree: {path}')
        rule = 'rezero'
        if linear:
            if degrees > 0.001:
                raise ValueError(f'Rotated slider: {path}')
            home = Gf.Dot(c - p, axis)
            if Gf.Cross(c - p, axis).GetLength() * mm_per_unit > 0.01:
                rule = 'prismatic-reanchor'
        else:
            angle = math.degrees(2 * math.atan2(Gf.Dot(delta.GetImaginary(), local), delta.GetReal()))
            home = math.remainder(angle, 360.0)
            if reviewed is None and mm > 0.01:
                distances = _hinge_distances(cache, child, (p, c), axis) * mm_per_unit
                keep = int(distances[1] < distances[0])
                rule = 'revolute-reanchor-' + ('parent', 'child')[keep]
                detail = f'; parent/child line distances {distances[0]:.6g}/{distances[1]:.6g} mm'
        lo, hi = scalar.GetLowerLimitAttr().Get(), scalar.GetUpperLimitAttr().Get()
        if lo > hi or math.isnan(lo) or math.isnan(hi):
            raise ValueError(f'Invalid limits: {path}')
        tolerance = 1e-5 if not linear else 0.001 / mm_per_unit
        if not lo - tolerance <= home <= hi + tolerance:
            if not lo <= 0 <= hi:
                raise ValueError(f'Neither zero nor home in range: {path}')
            rule = 'prismatic-reanchor-axial' if linear else 'revolute-reanchor-phase'
            shift = 0.0
        else:
            home = min(max(home, lo), hi)  # roundoff at the stop
            shift = -home
            if shift:
                _shift(scalar, 'linear' if linear else 'angular', home)
        detail += f'; home {home:.9g}, shift {shift:.9g} ' + ('stage units' if linear else 'deg')
    if reviewed is not None:
        keep = int(reviewed == 'child')
        detail += f'; reviewed: keep {reviewed}'
    side = 1 - keep
    _, _, _, pivot, orientation = frames[keep]
    _, matrix, rotation, _, _ = frames[side]
    getattr(joint, f'GetLocalPos{side}Attr')().Set(Gf.Vec3f(matrix.GetInverse().Transform(pivot)))
    getattr(joint, f'GetLocalRot{side}Attr')().Set(Gf.Quatf(rotation.GetInverse() * orientation))
    # Read the composed opinions back: a stronger layer or a float32 loss must
    # not silently leave the two endpoint frames apart.
    _, _, _, point, rot = _endpoint(stage, cache, joint, side)
    error = (orientation.GetInverse() * rot).GetNormalized()
    if (point - pivot).GetLength() * mm_per_unit > 0.001 or error.GetImaginary().GetLength() > 1e-5:
        raise ValueError(f'Joint frame did not round trip: {path}')
    return f'{path}: {mm:.8g} mm / {degrees:.8g} deg; {rule}; recomputed body{side}{detail}'


def reanchor_joint_frames(stage, *, reviewed=None):
    """Edit a disposable wrapper, never source layers. Return joint_frame_corrections.

    An explicit mapping from exact joint prim paths to 'child' or 'parent'
    chooses the retained endpoint even below the automatic repair threshold.
    Run before fixed contraction and drive conversion. Discard the wrapper on error.
    """
    cache = UsdGeom.XformCache()
    mm_per_unit = 1000 * UsdGeom.GetStageMetersPerUnit(stage)
    pending = {}
    for path, side in (reviewed or {}).items():
        key = str(path).removeprefix('/')
        if side not in ('child', 'parent') or key in pending:
            raise ValueError(f'Invalid reviewed joint override: {key}')
        pending[key] = side
    notes = []
    for prim in stage.Traverse(Usd.TraverseInstanceProxies()):
        if prim.IsA(P.Joint):
            key = str(prim.GetPath()).lstrip('/')
            note = _repair(stage, cache, prim, mm_per_unit, pending.get(key))
            if note:
                pending.pop(key, None)
                notes.append(note)
    if pending:
        raise ValueError(f'Unused reviewed joints: {sorted(pending)}')
    return notes
