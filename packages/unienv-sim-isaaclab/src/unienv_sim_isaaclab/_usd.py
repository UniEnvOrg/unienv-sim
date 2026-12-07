"""Composition of role-specific USD assets into the Isaac Lab stage."""
import math

import numpy as np
from pxr import Gf, Sdf, Usd, UsdGeom, UsdPhysics

from unienv_sim import Pose
from unienv_sim.assets.exporters._common import token
from unienv_sim.assets.exporters.usd import quaternion as matrix_quaternion, set_joint, transform
from unienv_sim.assets.importers._common import compose
from unienv_sim.assets.ir import Plane
from unienv_sim.state.kinematics import planar_axes

from ._binding import bound, drive_plan


def _source_names(mapping, name):
    return {name, *(src for src, dest in mapping.items() if dest == name)}


def find_links(stage, root, handle):
    """Resolve source names (or the core exporter's canonical link metadata)."""
    prims = [p for p in Usd.PrimRange(root) if p.IsA(UsdGeom.Xformable)]
    links = {}
    for link in handle.ir.links:
        names = _source_names(handle.body_map, link.name)
        matches = [p for p in prims if p.GetDisplayName() in names or p.GetName() in names]
        tagged = [p for p in matches if p.GetCustomDataByKey("unienvSimLink") or p.HasAPI(UsdPhysics.RigidBodyAPI)]
        matches = tagged or matches
        if len(matches) != 1:
            raise ValueError(f"Expected one USD link for {link.name!r} under {root.GetPath()}; found {len(matches)}")
        links[link.name] = matches[0]
    return links


def open_asset(handle):
    path = handle.file("usd")
    asset = Usd.Stage.Open(str(path))
    if not asset or not asset.GetDefaultPrim():
        raise ValueError(f"USD asset requires a default prim: {path}")
    if UsdGeom.GetStageUpAxis(asset) != UsdGeom.Tokens.z or UsdGeom.GetStageMetersPerUnit(asset) != 1:
        raise ValueError(f"USD asset must be Z-up and authored in metres: {path}")
    return str(path), asset


def set_pose(prim, values):
    xf = UsdGeom.Xformable(prim)
    t = xf.GetTranslateOp() or xf.AddTranslateOp()
    q = xf.GetOrientOp() or xf.AddOrientOp(UsdGeom.XformOp.PrecisionDouble)
    t.Set(Gf.Vec3d(*map(float, values[:3])))
    w, x, y, z = map(float, values[3:])
    if q.GetPrecision() == UsdGeom.XformOp.PrecisionDouble:
        q.Set(Gf.Quatd(w, x, y, z))
    else:
        q.Set(Gf.Quatf(w, x, y, z))
    xf.SetXformOpOrder([t, q])


def _joint_axis(prim):
    if prim.IsA(UsdPhysics.PrismaticJoint):
        return "trans" + UsdPhysics.PrismaticJoint(prim).GetAxisAttr().Get()
    if prim.IsA(UsdPhysics.RevoluteJoint):
        return "rot" + UsdPhysics.RevoluteJoint(prim).GetAxisAttr().Get()
    raise NotImplementedError(f"Isaac mimic requires scalar joints: {prim.GetPath()}")


def _couplings(ir, prims, *, newton):
    # Affine scalar mimic constraints are native. A passive fixed tendon must
    # not be silently dropped if its IR declares spring, damping or limits.
    for tendon in ir.tendons:
        if tendon.stiffness or tendon.damping or tendon.range is not None:
            raise NotImplementedError(f"Isaac Lab: fixed tendon dynamics are not supported for {tendon.name!r}")
    for c in ir.couplings:
        if c.leader is None:
            raise NotImplementedError(f"Isaac Lab: constant joint coupling for {c.follower!r} is not supported")
        follower, leader = prims[c.follower], prims[c.leader]
        axis = _joint_axis(follower)
        _joint_axis(leader)
        if not newton or not Usd.SchemaRegistry().GetTypeFromName("NewtonMimicAPI"):
            # PhysX reads only PhysX mimic metadata. Newton also recognizes
            # it when its schema plugin could not register NewtonMimicAPI.
            prefix = f"physxMimicJoint:{axis}"
            follower.AddAppliedSchema(f"PhysxMimicJointAPI:{axis}")
            follower.CreateRelationship(f"{prefix}:referenceJoint").SetTargets([leader.GetPath()])
            follower.CreateAttribute(f"{prefix}:offset", Sdf.ValueTypeNames.Float).Set(-c.offset)
            follower.CreateAttribute(f"{prefix}:gearing", Sdf.ValueTypeNames.Float).Set(-c.multiplier)
        else:
            follower.AddAppliedSchema("NewtonMimicAPI")
            if "NewtonMimicAPI" not in follower.GetAppliedSchemas():
                raise NotImplementedError("NewtonMimicAPI unavailable in the installed USD runtime")
            follower.CreateRelationship("newton:mimicJoint").SetTargets([leader.GetPath()])
            offset = math.degrees(c.offset) if axis.startswith("rot") else c.offset
            follower.CreateAttribute("newton:mimicCoef0", Sdf.ValueTypeNames.Double).Set(offset)
            follower.CreateAttribute("newton:mimicCoef1", Sdf.ValueTypeNames.Double).Set(c.multiplier)


def _newton_planar(prim, joint):
    # Newton's USD parser only creates axes with authored limits. Express the
    # unbounded coordinates explicitly, using the canonical (x,y,normal) basis.
    basis = matrix_quaternion(np.column_stack(planar_axes(joint)))
    local = Pose(joint.pivot, basis)
    native = UsdPhysics.Joint(prim)
    set_joint(native, *[rel.GetTargets()[0] for rel in (native.GetBody0Rel(), native.GetBody1Rel())],
              compose(joint.origin, local), local, collision=native.GetCollisionEnabledAttr().Get())
    for axis in ("transX", "transY", "transZ", "rotX", "rotY", "rotZ"):
        limit = UsdPhysics.LimitAPI.Apply(prim, axis)
        free = axis in {"transX", "transY", "rotZ"}
        limit.CreateLowAttr(-float("inf") if free else 1.)
        limit.CreateHighAttr(float("inf") if free else -1.)


def _weld_colliders(stage, root, links, prims):
    """Move non-root colliders onto the kinematic body of a fixed weld."""
    cache = UsdGeom.XformCache()
    inverse = cache.GetLocalToWorldTransform(root).GetInverse()
    link_paths = {link.GetPath() for link in links.values()}
    colliders = [p for p in prims if p.HasAPI(UsdPhysics.CollisionAPI)]
    for i, source in enumerate(colliders):
        parent = source.GetParent()
        while parent and parent.GetPath() not in link_paths:
            parent = parent.GetParent()
        if not parent or parent == root:
            continue
        local = cache.GetLocalToWorldTransform(source) * inverse
        target = stage.DefinePrim(root.GetPath().AppendChild(f"WeldedCollision{i}"), source.GetTypeName())
        target.GetReferences().AddInternalReference(source.GetPath())
        xf = UsdGeom.Xformable(target)
        op = xf.AddTransformOp(opSuffix="welded")
        op.Set(local)
        xf.SetXformOpOrder([op])
        UsdPhysics.CollisionAPI.Apply(target)
        source.RemoveAPI(UsdPhysics.CollisionAPI)
        UsdGeom.Imageable(source).MakeInvisible()
        UsdGeom.Imageable(target).CreateVisibilityAttr().Set(UsdGeom.Tokens.inherited)
    for prim in prims:
        if prim.IsA(UsdPhysics.Joint):
            prim.SetActive(False)


def _kinematic_planes(root):
    # Newton's analytic planes are static and cannot be part of the rigid
    # view used for masked teleports. Preserve the top face and authored extent.
    for prim in Usd.PrimRange(root):
        if not prim.IsA(UsdGeom.Plane) or not prim.HasAPI(UsdPhysics.CollisionAPI):
            continue
        plane = UsdGeom.Plane(prim)
        w, h = plane.GetWidthAttr().Get(), plane.GetLengthAttr().Get()
        axis = plane.GetAxisAttr().Get()
        dimensions = dict(X=(.1, w, h), Y=(w, .1, h), Z=(w, h, .1))[axis]
        offset = dict(X=(-.05, 0., 0.), Y=(0., -.05, 0.), Z=(0., 0., -.05))[axis]
        xf = UsdGeom.Xformable(prim)
        xf.AddTranslateOp(opSuffix="belowPlane").Set(Gf.Vec3d(*offset))
        xf.AddScaleOp(opSuffix="planeExtent").Set(Gf.Vec3f(*dimensions))
        prim.SetTypeName("Cube")
        UsdGeom.Cube(prim).CreateSizeAttr(1.)


def spawn_physics(stage, base, handle, pose, fixed, *, newton=False):
    source, asset = open_asset(handle)
    prim = UsdGeom.Xform.Define(stage, base).GetPrim()
    transform(prim, Pose(tuple(pose[:3]), tuple(pose[3:])))
    root = stage.DefinePrim(base + "/Asset", "Xform")
    root.GetReferences().AddReference(source)
    links = find_links(stage, root, handle)
    canonical_root = links[handle.ir.root]
    articulated = bool(handle.ir.movable_joints)
    prims = list(Usd.PrimRange(root))
    selection = getattr(handle, "selection", None) or {}
    authored = getattr(getattr(handle, "provenance", None), "native", False) or selection.get("native", False)
    source_path = getattr(handle, "source_path", None)
    authored |= source_path is not None and str(source_path) == source
    if newton and not authored:
        for p in prims:
            api = UsdPhysics.MeshCollisionAPI(p)
            if not api or api.GetApproximationAttr().Get() != "convexHull" or p.HasAPI("NewtonMeshCollisionAPI"):
                continue
            # The portable source did not request simplification. Preserve the
            # complete convex hull rather than accepting Newton's default cap.
            points = UsdGeom.Mesh(p).GetPointsAttr().Get()
            if points is not None and len(points) > 64:
                # Newton forwards the same ceiling to its MuJoCo bridge;
                # zero means unlimited in the cooker but fails in MuJoCo.
                p.AddAppliedSchema("NewtonMeshCollisionAPI")
                p.CreateAttribute("newton:maxHullVertices", Sdf.ValueTypeNames.Int).Set(len(points))
    roots = [p for p in prims if p.HasAPI(UsdPhysics.ArticulationRootAPI)]
    fixed_joints = [UsdPhysics.FixedJoint(p) for p in prims if p.IsA(UsdPhysics.FixedJoint)
                    and not UsdPhysics.Joint(p).GetBody0Rel().GetTargets()]
    if articulated:
        for p in roots:
            p.RemoveAPI(UsdPhysics.ArticulationRootAPI)
        spare = base + "/BaseJoint"
        for native in fixed_joints:
            native.GetPrim().SetActive(False)
        if fixed:
            anchor = UsdPhysics.FixedJoint.Define(stage, spare)
            set_joint(anchor, None, canonical_root.GetPath(), Pose(tuple(pose[:3]), tuple(pose[3:])), Pose(), collision=False)
            UsdPhysics.ArticulationRootAPI.Apply(anchor.GetPrim())
        else:
            UsdPhysics.ArticulationRootAPI.Apply(root)
        joints, joint_prims = {}, {}
        servos = drive_plan(handle.ir)
        for p in prims:
            if not p.IsA(UsdPhysics.Joint):
                continue
            name = p.GetDisplayName() or p.GetName()
            for j in handle.ir.movable_joints:
                if name in _source_names(handle.joint_map, j.name):
                    joints[j.name] = p.GetName()
                    joint_prims[j.name] = p
                    if newton and j.type == "planar":
                        _newton_planar(p, j)
            # The plugin owns drive dispatch, including multiple actuators per joint.
            # Remove authored drives so they cannot apply an extra/pseudo target.
            for axis in ("angular", "linear"):
                if p.HasAPI(UsdPhysics.DriveAPI, axis):
                    p.RemoveAPI(UsdPhysics.DriveAPI, axis)
            j = next((j for j in handle.ir.movable_joints if joints.get(j.name) == p.GetName()), None)
            if j is not None and j.type in ("revolute", "continuous", "prismatic"):
                a = servos.get(j.name)
                angular = j.type != "prismatic"
                factor = math.pi / 180 if angular else 1.
                drive = UsdPhysics.DriveAPI.Apply(p, "angular" if angular else "linear")
                drive.CreateTypeAttr("force")
                drive.CreateStiffnessAttr((a.kp if a and a.kind == "position" else 0.) * factor)
                drive.CreateDampingAttr((j.damping + (a.kd if a else 0.)) * factor)
                drive.CreateTargetPositionAttr(0.)
                drive.CreateTargetVelocityAttr(0.)
                drive.CreateMaxForceAttr(bound(a.effort_limit if a else None, getattr(j.limits, "effort", None)))
        if set(joints) != {j.name for j in handle.ir.movable_joints}:
            raise ValueError(f"Unable to resolve USD joint names for {handle.ir.name!r}: {joints}")
        _couplings(handle.ir, joint_prims, newton=newton)
    else:
        joints = {}
        if len(links) != 1 and not fixed:
            raise NotImplementedError("A welded multi-link object cannot use the single-body dynamic path")
        for p in roots:
            p.RemoveAPI(UsdPhysics.ArticulationRootAPI)
        for p in links.values():
            if p != canonical_root and p.HasAPI(UsdPhysics.RigidBodyAPI):
                p.RemoveAPI(UsdPhysics.RigidBodyAPI)
        UsdPhysics.RigidBodyAPI.Apply(canonical_root).CreateKinematicEnabledAttr(fixed)
    # The portable exporter represents planes as meshes for non-physics readers.
    for link in handle.ir.links:
        for i, g in enumerate(link.collisions):
            if not isinstance(g.geometry, Plane):
                continue
            collider = stage.GetPrimAtPath(links[link.name].GetPath().AppendChild(f"C{i}_{token(g.name)}"))
            if collider and collider.IsA(UsdGeom.Mesh) and collider.HasAPI(UsdPhysics.CollisionAPI):
                collider.SetTypeName("Plane")
                plane = UsdGeom.Plane(collider)
                plane.CreateAxisAttr("Z")
                w, h = g.geometry.size
                plane.CreateWidthAttr(float(w))
                plane.CreateLengthAttr(float(h))
                collider.RemoveAPI(UsdPhysics.MeshCollisionAPI)
    if fixed and not articulated:
        _weld_colliders(stage, canonical_root, links, prims)
        if newton:
            _kinematic_planes(canonical_root)
    # Trust the render role for visuals, never duplicate physics-source visuals.
    for p in prims:
        if p.IsA(UsdGeom.Gprim) and not p.HasAPI(UsdPhysics.CollisionAPI):
            UsdGeom.Imageable(p).MakeInvisible()
    return root, links, joints


def attach_visuals(stage, handle, destinations, *, label=None):
    file, asset = open_asset(handle)
    source = find_links(asset, asset.GetDefaultPrim(), handle)
    for key, parent in destinations.items():
        for i, child in enumerate(source[key].GetChildren()):
            # Avoid importing nested child links, physics geometry or another articulation.
            if child.GetCustomDataByKey("unienvSimLink") or child.HasAPI(UsdPhysics.RigidBodyAPI):
                continue
            if not child.IsA(UsdGeom.Gprim) or child.HasAPI(UsdPhysics.CollisionAPI):
                continue
            target = stage.DefinePrim(f"{parent.GetPath()}/Visual_{i}")
            target.GetReferences().AddReference(file, child.GetPath())
            if label is not None:
                label(target, key, child.GetDisplayName() or child.GetName())
