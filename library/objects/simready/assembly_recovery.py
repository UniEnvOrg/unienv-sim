"""Opt-in physics repairs for screened, static SimReady USD source trees.

Run after any UDIM packing and before fixed-body contraction and collider fitting.
The new layer changes only joint opinions. It never rewrites body transforms,
MassAPI opinions, mesh data or the original layers. Keep it beside its input.
"""

import math
from pathlib import Path

import numpy as np
from pxr import Gf, Sdf, Usd, UsdGeom, UsdPhysics


# Reviewed opt-in paths, keyed by pinned SimReady source folder.
FORKLIFT_ANCHORS = {
    "vehicle_forklift_red_b01": (
        "/RootNode/Joints/joint_sm_switch1_b01_joint_00",
        "/RootNode/Joints/joint_sm_switch2_b01_joint_00",
        "/RootNode/Joints/joint_sm_switch3_b01_joint_00",
        "/RootNode/Joints/joint_sm_switch4_b01_joint_00",
        "/RootNode/Joints/joint_sm_button1_b01_joint_00",
        "/RootNode/Joints/joint_sm_button2_b01_joint_00",
        "/RootNode/Joints/joint_sm_button3_b01_joint_00",
        "/RootNode/Joints/joint_sm_button4_b01_joint_00",
    ),
    "vehicle_forklift_blue_c01": (
        "/RootNode/Joints/joint_sm_seat_head_top_c01_joint_00",
        "/RootNode/Joints/joint_sm_seatbelt_lock_button_c01_joint_00",
    ),
    "vehicle_forklift_red_c01": (
        "/RootNode/Joints/joint_sm_seat_head_top_c01_joint_00",
        "/RootNode/Joints/joint_sm_seatbelt_lock_button_c01_joint_00",
        "/RootNode/Joints/joint_sm_seat_head_c01_joint_00",
        "/RootNode/Joints/joint_sm_brake_button_c01_joint_00",
    ),
}


def _groups(stage, bodies, joints):
    """Return rooted components of a forest; targets can be meshes below bodies."""
    parent = {}
    for joint in joints:
        ends = []
        for rel in (joint.GetBody0Rel(), joint.GetBody1Rel()):
            paths = rel.GetForwardedTargets()
            if len(paths) != 1 or not stage.GetPrimAtPath(paths[0]):
                raise ValueError(f"Expected one body target on {rel.GetPath()}")
            path = next((p for p in reversed(paths[0].GetPrefixes()) if p in bodies), None)
            if path is None:
                raise ValueError(f"No rigid body for {paths[0]}")
            ends.append(path)
        a, b = ends
        if b in parent:
            raise ValueError(f"Multiple incoming joints on {b}")
        parent[b] = a
    groups = {}
    for path in sorted(bodies):
        p, seen = path, set()
        while p in parent:
            if p in seen:
                raise ValueError(f"Joint cycle at {p}")
            seen.add(p)
            p = parent[p]
        groups.setdefault(p, []).append(bodies[path])
    return groups


def _main(groups):
    count = max(map(len, groups.values()))
    tied = sorted(p for p, group in groups.items() if len(group) == count)
    if len(tied) == 1:
        return tied[0]
    cache = UsdGeom.BBoxCache(Usd.TimeCode.Default(), UsdGeom.Imageable.GetOrderedPurposeTokens())

    def volume(root):
        box = Gf.Range3d()
        for prim in groups[root]:
            box.UnionWith(cache.ComputeWorldBound(prim).ComputeAlignedRange())
        if box.IsEmpty():
            return 0.0
        return math.prod(box.GetSize())

    return max(tied, key=volume)


def _rotation(transform):
    # Match the rotation used by intake, removing any positive body scale.
    u, s, vt = np.linalg.svd(np.asarray(transform)[:3, :3])
    if min(s) < 1e-10 or np.linalg.det(u @ vt) < 0:
        raise ValueError("Cannot weld a singular or reflected body frame")
    return Gf.Matrix3d((u @ vt).tolist()).ExtractRotation().GetQuat().GetNormalized()


def _weld(stage, bodies, joints, roles):
    groups = _groups(stage, bodies, joints)
    if len(groups) < 2:
        raise ValueError("Expected disconnected rigid bodies")
    main = _main(groups)
    cache = UsdGeom.XformCache()
    parent = cache.GetLocalToWorldTransform(bodies[main])
    rotation = _rotation(parent)
    labels = []
    for path in sorted(set(groups) - {main}):
        role = roles.get(path.name)
        if not role:
            raise ValueError(f"Supply a reviewed role for loose group {path}")
        target = stage.GetDefaultPrim().GetPath().AppendChild(f"weld_{path.name}")
        if stage.GetPrimAtPath(target):
            raise ValueError(f"Weld name collision: {target}")
        child = cache.GetLocalToWorldTransform(bodies[path])
        # Place the common anchor at the child's origin. Use the full inverse
        # for position, but compose rotations without scale for orientation.
        pos = parent.GetInverse().Transform(child.ExtractTranslation())
        rot = rotation.GetInverse() * _rotation(child)
        weld = UsdPhysics.FixedJoint.Define(stage, target)
        weld.CreateBody0Rel().SetTargets([main])
        weld.CreateBody1Rel().SetTargets([path])
        weld.CreateLocalPos0Attr(Gf.Vec3f(pos))
        weld.CreateLocalRot0Attr(Gf.Quatf(rot.GetNormalized()))
        weld.CreateLocalPos1Attr(Gf.Vec3f(0))
        weld.CreateLocalRot1Attr(Gf.Quatf(1))
        labels.append(f"{path.name} ({role})")
    return (f"{len(labels)} loose part groups welded to the main body at their authored pose "
            f"({main.name}): {', '.join(labels)}. Payload items are not separable in this package.")


def _align(stage, joint, lower, upper):
    """Make the authored pose coordinate zero by changing only the child frame."""
    prim = joint.GetPrim()
    axis = "XYZ".index(prim.GetAttribute("physics:axis").Get())
    cache = UsdGeom.XformCache()

    def frame(rel, pos, rot):
        targets = rel.GetForwardedTargets()
        if len(targets) != 1 or not stage.GetPrimAtPath(targets[0]):
            raise ValueError(f"Expected one body target on {rel.GetPath()}")
        xf = cache.GetLocalToWorldTransform(stage.GetPrimAtPath(targets[0]))
        q = _rotation(xf)
        point = xf.Transform(Gf.Vec3d(pos.Get()))
        return point, q * Gf.Quatd(rot.Get()).GetNormalized(), xf, q

    x, a, _, _ = frame(joint.GetBody0Rel(), joint.GetLocalPos0Attr(), joint.GetLocalRot0Attr())
    y, b, child, rotation = frame(joint.GetBody1Rel(), joint.GetLocalPos1Attr(), joint.GetLocalRot1Attr())
    delta = np.array(a.GetInverse().Transform(y - x))
    # Project the shortest relative rotation vector onto the joint axis.
    relative = (a.GetInverse() * b).GetNormalized()
    if relative.GetReal() < 0:
        relative = -relative
    v = np.array(relative.GetImaginary())
    norm = np.linalg.norm(v)
    if norm:
        v *= 2 * math.atan2(norm, relative.GetReal()) / norm
    if not np.isfinite(delta).all() or not np.isfinite(v).all():
        raise ValueError(f"Nonfinite joint frame: {prim.GetPath()}")
    angle = math.degrees(np.linalg.norm(v))
    about = math.degrees(v[axis])
    off = math.degrees(np.linalg.norm(np.delete(v, axis)))
    gap = np.linalg.norm(delta) * UsdGeom.GetStageMetersPerUnit(stage) * 1000
    if prim.IsA(UsdPhysics.RevoluteJoint):
        value, unit = math.degrees(v[axis]), "deg"
        v[axis] = 0
    else:
        value, unit = delta[axis], "m"
        delta[axis] = 0
    if lower == upper and (np.linalg.norm(delta) > 1e-4 or np.linalg.norm(v) > 1e-6):
        raise ValueError(f"Misaligned locked joint: {prim.GetPath()}")
    if lower != upper and (not lower <= 0 <= upper or gap > 10):
        raise ValueError(f"Unsafe reviewed anchor correction: {prim.GetPath()}")
    joint.GetLocalPos1Attr().Set(Gf.Vec3f(child.GetInverse().Transform(x)))
    joint.GetLocalRot1Attr().Set(Gf.Quatf((rotation.GetInverse() * a).GetNormalized()))
    if lower != upper:
        note = (f"Joint {prim.GetName()}: child frame re-expressed from parent frame; "
                f"source frames differed by {angle:.6g}° (about-axis {about:.6g}°, off-axis {off:.6g}°), "
                f"{gap:.6g} mm; authored body pose kept.")
        if unit == "deg" and not lower <= value <= upper:
            note += (f" Source authored angle {value:.6g}° was outside the original "
                     f"[{lower:.6g}°, {upper:.6g}°] limits, which are unchanged.")
        return note
    prim.SetTypeName("PhysicsFixedJoint")
    return (f"Joint {prim.GetName()} had zero-width limits; represented as fixed "
            f"(authored {value:.8g} {unit}, lower limit {lower:g} {unit}).")


def recover(source: Path, *, roles: dict[str, str] | None = None,
            fix_locked: bool = False, omit_breaks: bool = False,
            align_joints: tuple[str, ...] = ()) -> str:
    """Write a sibling recovery.usda and return the required attribution text.

    Pass reviewed roles keyed by loose root prim name to enable welding. Only
    enable other policies for sources reviewed for those repairs. Explicit
    absolute USD paths in align_joints denote moving joints reviewed to start
    at zero; do not infer this list from the magnitude of a mismatch.
    """
    dest = source.with_name("recovery.usda")
    if dest.exists():
        raise FileExistsError(dest)
    native = Usd.Stage.Open(str(source))
    if native.GetCompositionErrors() or not native.GetDefaultPrim():
        raise ValueError(f"Incomplete source: {source.name}")
    stage = Usd.Stage.CreateInMemory()
    stage.GetRootLayer().subLayerPaths = [native.GetRootLayer().identifier]
    stage.SetDefaultPrim(stage.GetPrimAtPath(native.GetDefaultPrim().GetPath()))
    UsdGeom.SetStageUpAxis(stage, UsdGeom.GetStageUpAxis(native))
    UsdGeom.SetStageMetersPerUnit(stage, UsdGeom.GetStageMetersPerUnit(native))
    UsdPhysics.SetStageKilogramsPerUnit(stage, UsdPhysics.GetStageKilogramsPerUnit(native))
    bodies, joints, notes = {}, [], []
    pending = set(align_joints)
    for prim in stage.Traverse(Usd.TraverseInstanceProxies()):
        if prim.HasAPI(UsdPhysics.RigidBodyAPI):
            bodies[prim.GetPath()] = prim
        if not prim.IsA(UsdPhysics.Joint):
            continue
        joint = UsdPhysics.Joint(prim)
        if not joint.GetJointEnabledAttr().Get():
            continue
        joints.append(joint)
        if omit_breaks:
            limits = (joint.GetBreakForceAttr(), joint.GetBreakTorqueAttr())
            finite = [attr for attr in limits if math.isfinite(attr.Get())]
            if finite:
                for attr in finite:
                    attr.Set(math.inf)
                notes.append(f"Joint {prim.GetName()}: breakForce/breakTorque not represented.")
        if prim.IsA(UsdPhysics.RevoluteJoint) or prim.IsA(UsdPhysics.PrismaticJoint):
            lo = prim.GetAttribute("physics:lowerLimit").Get()
            hi = prim.GetAttribute("physics:upperLimit").Get()
            path = str(prim.GetPath())
            if fix_locked and lo == hi and math.isfinite(lo):
                notes.append(_align(stage, joint, lo, hi))
            elif lo < hi and path in pending:
                notes.append(_align(stage, joint, lo, hi))
                pending.remove(path)
    if pending:
        raise ValueError(f"Unmatched reviewed moving joints: {sorted(pending)}")
    if roles is not None:
        notes.append(_weld(stage, bodies, joints, roles))
    if not notes:
        raise ValueError("No applicable assembly repairs")
    layer = Sdf.Layer.CreateAnonymous()
    layer.TransferContent(stage.GetRootLayer())
    layer.subLayerPaths = ["./" + source.name]
    if not layer.Export(str(dest)):
        raise OSError("Could not export assembly recovery layer")
    return " ".join(notes)
