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


def _weld_pair(stage, cache, parent_body, child_body):
    main, path = parent_body.GetPath(), child_body.GetPath()
    parent = cache.GetLocalToWorldTransform(parent_body)
    rotation = _rotation(parent)
    target = stage.GetDefaultPrim().GetPath().AppendChild(f"weld_{path.name}")
    if stage.GetPrimAtPath(target):
        raise ValueError(f"Weld name collision: {target}")
    child = cache.GetLocalToWorldTransform(child_body)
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
    return target


def _weld(stage, bodies, joints, roles):
    groups = _groups(stage, bodies, joints)
    if len(groups) < 2:
        raise ValueError("Expected disconnected rigid bodies")
    main = _main(groups)
    cache = UsdGeom.XformCache()
    labels = []
    for path in sorted(set(groups) - {main}):
        role = roles.get(path.name)
        if not role:
            raise ValueError(f"Supply a reviewed role for loose group {path}")
        _weld_pair(stage, cache, bodies[main], bodies[path])
        labels.append(f"{path.name} ({role})")
    return (f"{len(labels)} loose part groups welded to the main body at their authored pose "
            f"({main.name}): {', '.join(labels)}. Payload items are not separable in this package.")


def _joint_frames(stage, joint):
    """Return the authored pose in frame 0 and transforms needed to realign frame 1."""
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
    return x, a, child, rotation, axis, delta, v


def _align(stage, joint, lower, upper):
    """Make the authored pose coordinate zero by changing only the child frame."""
    prim = joint.GetPrim()
    x, a, child, rotation, axis, delta, v = _joint_frames(stage, joint)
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


def _replace_lock(stage, joint, value):
    prim = joint.GetPrim()
    path = prim.GetPath().GetParentPath().AppendChild("fixed_" + prim.GetName())
    if stage.GetPrimAtPath(path):
        raise ValueError(f"Fixed joint name collision: {path}")
    _, _, _, _, axis, delta, rotation = _joint_frames(stage, joint)
    revolute = prim.IsA(UsdPhysics.RevoluteJoint)
    home = math.degrees(rotation[axis]) if revolute else delta[axis]
    if abs(home) > (1e-6 if revolute else 1e-9):
        # Same anchor on both ends would snap a nonzero home to zero.
        _align(stage, joint, value, value)
    elif np.linalg.norm(delta) > 1e-4 or np.linalg.norm(rotation) > 1e-6:
        raise ValueError(f"Misaligned locked joint: {prim.GetPath()}")
    fixed = UsdPhysics.FixedJoint.Define(stage, path)
    fixed.CreateBody0Rel().SetTargets(joint.GetBody0Rel().GetForwardedTargets())
    fixed.CreateBody1Rel().SetTargets(joint.GetBody1Rel().GetForwardedTargets())
    fixed.CreateLocalPos0Attr(joint.GetLocalPos0Attr().Get())
    fixed.CreateLocalPos1Attr(joint.GetLocalPos1Attr().Get())
    fixed.CreateLocalRot0Attr(joint.GetLocalRot0Attr().Get())
    fixed.CreateLocalRot1Attr(joint.GetLocalRot1Attr().Get())
    fixed.CreateCollisionEnabledAttr(joint.GetCollisionEnabledAttr().Get())
    prim.SetActive(False)
    return f"fixed {str(path).lstrip('/')} at authored home {home:.9g}"


_TRAY = "/root/E_Flipframe_2_1/RevoluteJoint_flip_shoe_cabinet_1_left_1"
_SISTER = "RevoluteJoint_flip_shoe_cabinet_1_left_2"


def normalize_joint_limits(stage, source_id):
    """Apply the reviewed scalar-limit policy to a disposable wrapper layer.

    Return a TOML string array for attribution.joint_limit_corrections. Run
    before reversing joint directions, so bounds refer to the source axes.
    """
    corrections = []
    for prim in list(stage.Traverse(Usd.TraverseInstanceProxies())):
        revolute = prim.IsA(UsdPhysics.RevoluteJoint)
        if not (revolute or prim.IsA(UsdPhysics.PrismaticJoint)):
            continue
        joint = UsdPhysics.Joint(prim)
        if not joint.GetJointEnabledAttr().Get():
            continue
        path = str(prim.GetPath())
        lower, upper = prim.GetAttribute("physics:lowerLimit"), prim.GetAttribute("physics:upperLimit")
        lo, hi = lower.Get(), upper.Get()
        if (lo, hi) == (-math.inf, math.inf) or (math.isfinite(lo) and math.isfinite(hi) and lo < hi):
            continue
        source = f"{path.lstrip('/')}: {'revolute' if revolute else 'prismatic'} [{lo}, {hi}]"
        if math.isfinite(lo) and math.isfinite(hi):
            if lo == hi:
                target = _replace_lock(stage, joint, lo)
                corrections.append(f"{source} -> {target}; locked-to-fixed")
                continue
            new_lo, new_hi, rule = hi, lo, "sorted-inverted"
        elif revolute and lo < hi and math.isfinite(lo) != math.isfinite(hi):
            _, _, _, _, axis, _, rotation = _joint_frames(stage, joint)
            home = math.degrees(rotation[axis])
            if lo <= home <= hi:
                new_lo, new_hi = (lo, lo + 359.) if math.isfinite(lo) else (hi - 359., hi)
                if not new_lo <= home <= new_hi:
                    raise ValueError(f"359 degree stop would exclude home: {path}")
                rule = "one-sided-359"
            elif (source_id == "shoe_cabinet_flip_shoe_cabinet_1" and path == _TRAY
                  and (lo, hi) == (60., math.inf) and abs(home) < 1e-4 and axis == 0):
                new_lo, new_hi = 0., 60.
                rule = f"reviewed tray correction from sister joint {_SISTER} (same size, axis, home and drive)"
            else:
                raise ValueError(f"Home outside one-sided limits: {path}")
        else:
            raise ValueError(f"Unsupported non-finite limits: {path}")
        lower.Set(new_lo)
        upper.Set(new_hi)
        corrections.append(f"{source} -> [{new_lo}, {new_hi}]; {rule}")
    return corrections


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
