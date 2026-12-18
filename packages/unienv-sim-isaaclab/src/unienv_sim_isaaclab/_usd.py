"""Composition of role-specific USD assets into the Isaac Lab stage."""
from itertools import combinations
import math

import numpy as np
from pxr import Gf, Sdf, Usd, UsdGeom, UsdPhysics, UsdShade, Vt

from unienv_sim import Pose
from unienv_sim.assets.handles import AdapterAssetHandle
from unienv_sim.assets.exporters.primitives import collision_groups_exclude, usd_identifier
from unienv_sim.assets.ir import MINIMAL_LINK_INERTIAL, Plane, SCALAR_JOINT_TYPES
from unienv_sim.assets._mujoco_friction import HOLD_SOLIMP, holds_friction
from unienv_sim.assets._native_visual import copy_material_binding
from unienv_sim.assets._usd_joint_dynamics import physx_armature
from unienv_sim.assets.overrides import disabled_collision_keys, disables_colliders
from unienv_sim.errors import unsupported

from ._drives import bound, drive_plan, native_pid_drives, native_tendon_drives, physical_speed_cap, physx_drive_damping
from ._parity import PHYSICS_RULES
from ._refusals import NEWTON_SPEED_CAP, refuse
from ._tendons import author_tendons, author_tendon_drives
from ._usd_joints import joint_axis


_TRANSLATION_TYPES = {
    UsdGeom.XformOp.PrecisionDouble: Gf.Vec3d,
    UsdGeom.XformOp.PrecisionFloat: Gf.Vec3f,
    UsdGeom.XformOp.PrecisionHalf: Gf.Vec3h,
}
_ORIENTATION_TYPES = {
    UsdGeom.XformOp.PrecisionDouble: Gf.Quatd,
    UsdGeom.XformOp.PrecisionFloat: Gf.Quatf,
    UsdGeom.XformOp.PrecisionHalf: Gf.Quath,
}


def _source_names(mapping, name):
    return {name, *(src for src, dest in mapping.items() if dest == name)}


def find_links(stage, root, handle, *, ir=None):
    """Resolve source names (or the core exporter's canonical link metadata)."""
    prims = [p for p in Usd.PrimRange(root) if p.IsA(UsdGeom.Xformable)]
    links = {}
    ir = handle.ir if ir is None else ir
    for link in ir.links:
        if (handle.native and ir.scene_base and link.name == ir.root
                and link.source and link.source.element_path == '/'
                and not (link.visuals or link.collisions or link.inertial)):
            # Verbatim standalone USD has no prim for the synthetic portable
            # world link. The outer placement prim, not the referenced asset's
            # datum (which can have its own transform), is this scene anchor.
            links[link.name] = root.GetParent()
            continue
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


def _pose_ops(prim):
    xf = UsdGeom.Xformable(prim)
    # An attribute can survive removal from xformOpOrder, or vice versa.
    # Resolve the attribute separately so both cases can be repaired.
    def op(name, dtype):
        attr = prim.GetAttribute(name) or prim.CreateAttribute(name, dtype, custom=False)
        return UsdGeom.XformOp(attr)

    t = xf.GetTranslateOp() or op("xformOp:translate", Sdf.ValueTypeNames.Double3)
    q = xf.GetOrientOp() or op("xformOp:orient", Sdf.ValueTypeNames.Quatd)
    if list(xf.GetXformOpOrderAttr().Get() or ()) != [t.GetOpName(), q.GetOpName()]:
        xf.SetXformOpOrder([t, q])
    return t, q, _TRANSLATION_TYPES[t.GetPrecision()], _ORIENTATION_TYPES[q.GetPrecision()]


def _write_pose_ops(ops, values):
    t, q, vec, quat = ops
    t.Set(vec(*map(float, values[:3])))
    q.Set(quat(*map(float, values[3:])))


def set_pose(prim, values):
    _write_pose_ops(_pose_ops(prim), values)


class VisualPoseWriter:
    """Own a bounded cache of authored rigid visual root ops on one USD stage."""

    # Cover 4096 environments with 64 visual roots each. Entries are lazy;
    # the measured ~0.45 kB/prim is about 120 MB at this ceiling.
    max_cached = 1 << 18

    def __init__(self, stage):
        from pxr import Tf

        self.stage = stage
        self.ops = {}
        self._notice = Tf.Notice.Register(Usd.Notice.ObjectsChanged, self._changed, stage)

    def _changed(self, notice, _sender):
        # A recompose or a removed parent can invalidate descendant handles.
        # Ordinary value writes and unrelated property changes do not.
        if not self.ops:
            return
        for path in notice.GetResyncedPaths():
            if not path.IsPropertyPath():
                self.ops.clear()
                return
            if path.name in {"xformOpOrder", "xformOp:translate", "xformOp:orient"}:
                self.ops.pop(path.GetPrimPath(), None)
        for path in notice.GetChangedInfoOnlyPaths():
            if path.name == "xformOpOrder":
                self.ops.pop(path.GetPrimPath(), None)

    def close(self):
        self._notice.Revoke()
        self.ops.clear()

    def write(self, paths, values):
        # Recover order on cache miss, including an externally cleared order.
        # Do not walk the stage to find dirty ops or continually evict handles
        # when the working set exceeds the cache. Reusing a stable subset is
        # preferable to cycling the entire working set into the cache.
        remember = {}
        with Sdf.ChangeBlock():
            for path, pose in zip(paths, values, strict=True):
                path = Sdf.Path(path)
                if (ops := self.ops.get(path)) is None:
                    prim = self.stage.GetPrimAtPath(path)
                    ops = _pose_ops(prim)
                    if len(self.ops) + len(remember) < self.max_cached:
                        remember[path] = ops
                _write_pose_ops(ops, pose)
        # Our own new/changed orders publish notices as ChangeBlock exits;
        # populate misses afterward, when the authored order is visible.
        self.ops.update(remember)

    def write_rows(self, path_format, rows, updates):
        """Write masked USD poses using one packed device-to-host transfer."""
        if not updates or not len(rows):
            return
        import torch

        # Transfer env indices and all link poses in one ordered copy. USD
        # still owns these hierarchy roots: writing just a FabricFrameView
        # would not propagate transforms to their referenced child meshes.
        poses = torch.stack([pose for _, pose in updates], dim=1)
        start = rows.numel() * rows.element_size()
        staging = torch.empty(start + poses.numel() * poses.element_size(), dtype=torch.uint8, device=rows.device)
        staging[:start].copy_(rows.view(torch.uint8))
        staging[start:].view(poses.dtype).reshape_as(poses).copy_(poses)
        host = staging.cpu()
        indices = host[:start].view(rows.dtype).tolist()
        values = host[start:].view(poses.dtype).reshape_as(poses).numpy()
        self.write(
            (path_format.format(env) + suffix for suffix, _ in updates for env in indices),
            (pose for j in range(len(updates)) for pose in values[:, j]),
        )


def declared_joint_differences(prim, joint, *, newton):
    """Compare authored, effective native dynamics before filling missing USD values."""
    armature, friction, speed = joint.armature, joint.friction, physical_speed_cap(joint)
    fields = (("newton:armature", armature), ("newton:friction", friction),
              ("newton:velocityLimit", speed)) if newton else (
                  ("physxJoint:viscousFrictionCoefficient", joint.damping),
                  ("physxJoint:maxJointVelocity", math.degrees(speed) if speed is not None and joint.type != "prismatic" else speed))
    if (not newton and joint.type in SCALAR_JOINT_TYPES and (authored := physx_armature(prim, joint.type)) is not None
            and not math.isclose(authored, armature, rel_tol=1e-5, abs_tol=1e-7)):
        yield f"{joint.name!r} PhysX armature: expected {armature}, authored {authored}"
    for name, expected in fields:
        attr = prim.GetAttribute(name)
        if attr and attr.HasAuthoredValueOpinion() and (value := attr.Get()) is not None:
            expected = math.inf if expected is None else expected
            if not math.isclose(float(value), expected, rel_tol=1e-5, abs_tol=1e-7):
                yield f"{joint.name!r} {name}: expected {expected}, authored {value}"


def _joint_dynamics(prim, joint, *, newton):
    """Author physical DOF parameters, not drive-command limits."""
    armature, friction, speed = joint.armature, joint.friction, physical_speed_cap(joint)
    if newton:
        if armature or friction:
            prim.AddAppliedSchema("NewtonJointAPI")
        for field, value in (("armature", armature), ("friction", friction)):
            if value:
                prim.CreateAttribute(f"newton:{field}", Sdf.ValueTypeNames.Float).Set(float(value))
        if holds_friction(joint):
            # Isaac Lab registers SolverMuJoCo's custom DOF attributes on the builder.
            prim.CreateAttribute("mjc:solimpfriction", Sdf.ValueTypeNames.DoubleArray, custom=False).Set(
                Vt.DoubleArray(HOLD_SOLIMP))
        if joint.stiffness or joint.springref:
            for field in ("stiffness", "springref"):
                prim.CreateAttribute(f"mjc:{field}", Sdf.ValueTypeNames.Float, custom=False).Set(getattr(joint, field))
    else:
        if armature or speed is not None:
            prim.AddAppliedSchema("PhysxJointAPI")
        if armature:
            prim.CreateAttribute("physxJoint:armature", Sdf.ValueTypeNames.Float).Set(float(armature))
        if speed is not None:
            angular = joint.type != "prismatic"
            prim.CreateAttribute("physxJoint:maxJointVelocity", Sdf.ValueTypeNames.Float).Set(
                math.degrees(speed) if angular else float(speed))
        # Checked SI friction is written through the indexed articulation view.


def _newton_equality_parameters(prim, schema, constraint):
    params = constraint.solver_parameters
    if params is None:
        return
    prim.AddAppliedSchema(schema)
    for key in ("solref", "solimp"):
        prim.CreateAttribute(f"mjc:{key}", Sdf.ValueTypeNames.DoubleArray, custom=False).Set(Vt.DoubleArray(getattr(params, key)))


def _couplings(ir, prims, consumer, *, newton):
    # Affine scalar equalities are independent of passive fixed tendons.
    for c in ir.couplings:
        follower, leader = prims[c.follower], prims[c.leader]
        axis = joint_axis(follower)
        # Both verified runtimes consume this schema. The old PhysX-only
        # fallback authored a follower that stayed still in Kit 6.2.
        follower.AddAppliedSchema("NewtonMimicAPI")
        if "NewtonMimicAPI" not in follower.GetAppliedSchemas():
            refuse(consumer, "physics.isaac.coupling.unsupported", str(follower.GetPath()),
                   f"{consumer}: cannot preserve {c.follower!r} coupling; NewtonMimicAPI is unavailable. "
                   "Opening a USD stage before registering the Newton schemas freezes OpenUSD's schema registry. "
                   "In a fresh Kit-less process, call unienv_sim_isaaclab.prepare_newton_assets() before "
                   "loading USD assets, or create the Isaac Lab Newton world first.")
        follower.CreateRelationship("newton:mimicJoint").SetTargets([leader.GetPath()])
        offset = math.degrees(c.offset) if axis.startswith("rot") else c.offset
        follower.CreateAttribute("newton:mimicCoef0", Sdf.ValueTypeNames.Float).Set(offset)
        follower.CreateAttribute("newton:mimicCoef1", Sdf.ValueTypeNames.Float).Set(c.multiplier)
        if newton:
            _newton_equality_parameters(follower, "MjcEqualityJointAPI", c)


def _newton_d6(prim, joint):
    from unienv_sim.assets.exporters.usd import quaternion as matrix_quaternion, set_joint
    from unienv_sim.assets.importers.primitives import compose_pose
    from unienv_sim.state.kinematics import planar_axes

    # Newton's USD parser only creates axes with authored limits. Express the
    # unbounded coordinates explicitly, using the canonical (x,y,normal) basis.
    native = UsdPhysics.Joint(prim)
    native.CreateExcludeFromArticulationAttr(False)
    axes = ("transX", "transY", "transZ", "rotX", "rotY", "rotZ")
    basis = matrix_quaternion(np.column_stack(planar_axes(joint)))
    local = Pose(joint.pivot, basis)
    set_joint(native, *[rel.GetTargets()[0] for rel in (native.GetBody0Rel(), native.GetBody1Rel())],
              compose_pose(joint.origin, local), local, collision=native.GetCollisionEnabledAttr().Get())
    free_axes = ("transX", "transY", "rotZ")
    for axis in axes:
        limit = UsdPhysics.LimitAPI.Apply(prim, axis)
        free = axis in free_axes
        limit.CreateLowAttr(-float("inf") if free else 1.)
        limit.CreateHighAttr(float("inf") if free else -1.)


def _newton_floating(stage, root, prim, joint):
    """A parent-frame XYZ translation chain with a native unit-quaternion ball."""
    from unienv_sim.assets.exporters.usd import set_joint

    old = UsdPhysics.Joint(prim)
    parent, child = (rel.GetTargets()[0] for rel in (old.GetBody0Rel(), old.GetBody1Rel()))
    original_parent = parent
    collide = old.GetCollisionEnabledAttr().Get()
    old.GetPrim().SetActive(False)
    scope = root.GetPath().AppendChild(f"UniEnvFloating_{prim.GetName()}")
    UsdGeom.Scope.Define(stage, scope)
    cache = UsdGeom.XformCache()
    origin = cache.GetLocalToWorldTransform(stage.GetPrimAtPath(child))
    scope_to_world = cache.GetLocalToWorldTransform(root)
    transform = origin * scope_to_world.GetInverse()
    names = []
    for i, axis in enumerate(("X", "Y", "Z")):
        part = UsdGeom.Xform.Define(stage, scope.AppendChild(f"SlideBody{axis}"))
        part.AddTransformOp().Set(transform)
        UsdPhysics.RigidBodyAPI.Apply(part.GetPrim())
        mass = UsdPhysics.MassAPI.Apply(part.GetPrim())
        mass.CreateMassAttr(1.e-6)
        mass.CreateDiagonalInertiaAttr(Gf.Vec3f(1.e-9))
        mass.CreateCenterOfMassAttr(Gf.Vec3f(0.))
        mass.CreatePrincipalAxesAttr(Gf.Quatf(1.))
        name = f"{scope.name}_slide_{axis}"
        native = UsdPhysics.PrismaticJoint.Define(stage, scope.AppendChild(name))
        native.CreateAxisAttr(axis)
        set_joint(native, parent, part.GetPath(), joint.origin if not i else Pose(), Pose(), collision=False)
        names.append(name)
        parent = part.GetPath()
    ball_name = f"{scope.name}_ball"
    ball = UsdPhysics.SphericalJoint.Define(stage, scope.AppendChild(ball_name))
    set_joint(ball, parent, child, Pose(), Pose(), collision=False)
    if not collide:
        UsdPhysics.FilteredPairsAPI.Apply(stage.GetPrimAtPath(child)).CreateFilteredPairsRel().AddTarget(original_parent)
    return (*names, ball_name)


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
        # Retain source identity for terminal loaded-collision audits; the
        # RepX snapshot still supplies the actual cooked shape and transform.
        target.SetCustomDataByKey("unienvSimWeldSource", str(source.GetPath()))
        source.RemoveAPI(UsdPhysics.CollisionAPI)
        UsdGeom.Imageable(source).MakeInvisible()
        UsdGeom.Imageable(target).CreateVisibilityAttr().Set(UsdGeom.Tokens.inherited)
        # Collision geometry, not render geometry: renderers that draw the stage itself (OVRTX) skip guides.
        UsdGeom.Imageable(target).CreatePurposeAttr().Set(UsdGeom.Tokens.guide)
    for prim in prims:
        if prim.IsA(UsdPhysics.Joint):
            prim.SetActive(False)


def _author_welded_mass(root, ir):
    """Carry generated link mass properties onto the native fixed-weld root."""
    from unienv_sim.assets._kinematics import quaternion
    from unienv_sim.assets._welded import aggregate_inertial
    from unienv_sim.assets.exporters.usd import quat, vector
    from unienv_sim.state.kinematics import link_pose_map

    poses = link_pose_map(ir)
    aggregate = aggregate_inertial((MINIMAL_LINK_INERTIAL if link.fixed_massless else link.inertial, poses[link.name])
                                   for link in ir.links)
    if aggregate is None:
        return  # No canonical mass; leave native static geometry handling intact.
    mass, com, tensor = aggregate
    principal, axes = np.linalg.eigh(tensor)
    if np.linalg.det(axes) < 0.:
        axes[:, 0] *= -1.
    api = UsdPhysics.MassAPI.Apply(root)
    api.CreateMassAttr(mass)
    api.CreateCenterOfMassAttr(vector(com))
    api.CreateDiagonalInertiaAttr(vector(principal))
    api.CreatePrincipalAxesAttr(quat(quaternion(axes)))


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


def _lower_collision_groups(stage, links, prims, ir):
    # Preserve authored exclusions without assigning each collider to a second group.
    # All pair edits are within the prototype, so cloning remains linear in the batch.
    filt = ir.collision_filter
    if filt.group_exclusions:
        records = []
        for link in ir.links:
            for i, geom in enumerate(link.collisions):
                path = links[link.name].GetPath().AppendChild(f"C{i}_{usd_identifier(geom.name)}")
                prim = stage.GetPrimAtPath(path)
                if not prim or not prim.HasAPI(UsdPhysics.CollisionAPI):
                    raise ValueError(f"Expected a generated collider at {path}")
                groups = frozenset(geom.groups) | frozenset(
                    name for name, members in filt.groups.items()
                    if link.name in members or f"{link.name}/{geom.name}" in members)
                records.append((link.name, prim, groups))
        targets = {}
        for (link, a, groups_a), (other, b, groups_b) in combinations(records, 2):
            if link != other and collision_groups_exclude(filt.group_exclusions, groups_a, groups_b):
                targets.setdefault(a, []).append(b.GetPath())
        for prim, excluded in targets.items():
            rel = UsdPhysics.FilteredPairsAPI.Apply(prim).CreateFilteredPairsRel()
            rel.SetTargets(sorted(set(rel.GetTargets()) | set(excluded)))
    for prim in prims:
        if prim.IsA(UsdPhysics.CollisionGroup):
            prim.SetActive(False)


def _replicable_native_groups(base, prims):
    """Preserve native intra-asset opt-out rules in the rigid replicator."""
    groups = [UsdPhysics.CollisionGroup(p) for p in prims if p.IsA(UsdPhysics.CollisionGroup)]
    if not groups:
        return ()
    known = {g.GetPath() for g in groups}
    exclusions = {g.GetPath(): g.GetFilteredGroupsRel().GetTargets() for g in groups}
    if any(g.GetInvertFilteredGroupsAttr().Get() or g.GetMergeGroupNameAttr().Get() for g in groups) or any(
            target not in known for targets in exclusions.values() for target in targets):
        refuse("isaaclab", "physics.isaac.clone_groups.unsupported", base,
               "isaaclab: rigid replication cannot preserve native USD collision groups with inverted, merged "
               "or external group references; use one environment or portable IR exclusions")
    queries = {g.GetPath(): g.GetCollidersCollectionAPI().ComputeMembershipQuery() for g in groups}
    colliders = [p for p in prims if p.HasAPI(UsdPhysics.CollisionAPI)]
    members = {group: [p for p in colliders if query.IsPathIncluded(p.GetPath())] for group, query in queries.items()}
    targets = {}
    for group, excluded in exclusions.items():
        for other in excluded:
            for prim in members[group]:
                targets.setdefault(prim, set()).update(p.GetPath() for p in members[other] if p != prim)
    for prim, excluded in targets.items():
        rel = UsdPhysics.FilteredPairsAPI.Apply(prim).CreateFilteredPairsRel()
        rel.SetTargets(sorted(set(rel.GetTargets()) | excluded))
    for group in groups:
        group.GetPrim().SetActive(False)
    return tuple(str(path) for path, excluded in exclusions.items() if excluded)


def validate_newton_usd(source, asset):
    # Native speed caps may not be present in the canonical IR. Check the
    # selected USD before authoring anything on the stage.
    for p in Usd.PrimRange(asset.GetDefaultPrim()):
        if p.IsA(UsdPhysics.Joint):
            for attr in p.GetAuthoredAttributes():
                if (attr.GetName() in {"physxJoint:maxJointVelocity", "newton:velocityLimit"}
                        or (attr.GetName().startswith("physxJointAxis:") and
                            attr.GetName().endswith(":maxJointVelocity"))):
                    if attr.ValueMightBeTimeVarying() or attr.Get() not in (None, math.inf):
                        refuse("isaaclab-newton", "physics.isaac.speed.unsupported", str(p.GetPath()), f"{NEWTON_SPEED_CAP}: {source}:{p.GetPath()}")


def _disable_native_colliders(asset, root, handle, consumer):
    # Use the selected USD's canonical geom names and exact authored paths,
    # not display-name guesses (multiple shapes may share a display name).
    from unienv_sim.assets.importers.usd import read_stage

    source = asset.GetDefaultPrim().GetPath()
    ir = read_stage(asset)
    keys = {f"{handle.body_map.get(link.name, link.name)}/{g.name}": g.source.element_path
            for link in ir.links for g in link.collisions}
    for key in sorted(disabled_collision_keys(handle.overrides, keys)):
        path = Sdf.Path(keys[key])
        if path.HasPrefix(source):
            path = path.ReplacePrefix(source, root.GetPath())
            prim = root.GetStage().GetPrimAtPath(path)
            if prim and prim.HasAPI(UsdPhysics.CollisionAPI) and not prim.IsInstanceProxy():
                if UsdPhysics.CollisionAPI(prim).CreateCollisionEnabledAttr().Set(False):
                    continue
        refuse(consumer, "physics.isaac.override_target.unsupported", str(path),
               f"{consumer}: cannot disable native USD collider {key!r} on the working stage")


def source_collider_paths(ir, source_root):
    """USD readback identities relative to the prim we will instantiate."""
    paths = []
    for link in ir.links:
        for collider in link.collisions:
            authored = collider.source.element_path if collider.source else None
            if not authored or not Sdf.Path.IsValidPathString(authored):
                continue
            path = Sdf.Path(authored)
            if path.IsPrimPath() and path.HasPrefix(source_root):
                paths.append((path.MakeRelativePath(source_root), (link.name, collider.name)))
    return tuple(paths)


def _validate_triangle_colliders(prims, consumer):
    # Inspect effective USD, including supplied/composed layers. With no mesh
    # approximation opinion, USD defaults to a triangle mesh.
    for prim in prims:
        if not prim.IsA(UsdGeom.Mesh) or not prim.HasAPI(UsdPhysics.CollisionAPI):
            continue
        enabled = UsdPhysics.CollisionAPI(prim).GetCollisionEnabledAttr()
        if not enabled.Get() and not any(enabled.Get(t) for t in enabled.GetTimeSamples()):
            continue
        approx = prim.GetAttribute("physics:approximation")
        if not approx or any(approx.Get(t) in (None, "none", "meshSimplification")
                             for t in (Usd.TimeCode.Default(), *approx.GetTimeSamples())):
            path = str(prim.GetPath())
            refuse(consumer, "physics.isaac.triangle_mesh.unsupported", path,
                   f"{consumer}: triangle mesh collider {path} requires an unarticulated fixed body; "
                   "use ObjectSpec(fixed=True) or author convex colliders")


def _prepare_asset_prim(stage, base, handle, pose, newton, resolved=None, *, consumer):
    # Core's USD exporter also reaches into compute backend initialization.
    # Keep that dependency off the stage-reader/preflight import path.
    from unienv_sim.assets.exporters.usd import transform

    if resolved is None:
        source, asset = open_asset(handle)
        paths = source_collider_paths(handle.ir, asset.GetDefaultPrim().GetPath()) if handle.native else ()
    else:
        source, asset, paths = resolved
    if newton and handle.supplied and resolved is None:
        validate_newton_usd(source, asset)
    prim = UsdGeom.Xform.Define(stage, base).GetPrim()
    transform(prim, Pose(tuple(pose[:3]), tuple(pose[3:])))
    root = stage.DefinePrim(base + "/Asset", "Xform")
    root.GetReferences().AddReference(source)
    if handle.native and disables_colliders(handle.overrides):
        _disable_native_colliders(asset, root, handle, consumer)
    links = find_links(stage, root, handle)
    return tuple((root.GetPath().AppendPath(path), key) for path, key in paths), root, links


def _newton_restitution(prims):
    from ._contact import author_restitution

    for prim in prims:
        if not prim.HasAPI(UsdPhysics.CollisionAPI) or prim.GetAttribute("mjc:solref").HasAuthoredValue():
            continue  # An explicit native contact reference takes precedence.
        material, _ = UsdShade.MaterialBindingAPI(prim).ComputeBoundMaterial(materialPurpose="physics")
        api = UsdPhysics.MaterialAPI(material.GetPrim()) if material else None
        if api:
            attr = api.GetRestitutionAttr()
            if attr.ValueMightBeTimeVarying():
                refuse("isaaclab-newton", "physics.isaac.restitution.unsupported", str(prim.GetPath()),
                       f"isaaclab-newton: time-varying USD restitution is not supported: {attr.GetPath()}")
            if attr.HasAuthoredValue():
                author_restitution(prim, attr.Get())
                yield str(prim.GetPath())


def _tune_newton_colliders(prims):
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


def _author_articulation(stage, base, root, canonical_root, roots, prims, pose, fixed, *, explicit_root=False, ovphysx=False):
    fixed_joints = [UsdPhysics.FixedJoint(p) for p in prims if p.IsA(UsdPhysics.FixedJoint)
                    and not UsdPhysics.Joint(p).GetBody0Rel().GetTargets()]
    for p in roots:
        p.RemoveAPI(UsdPhysics.ArticulationRootAPI)
    spare = base + "/BaseJoint"
    for native in fixed_joints:
        native.GetPrim().SetActive(False)
    if fixed:
        from unienv_sim.assets.exporters.usd import set_joint

        anchor = UsdPhysics.FixedJoint.Define(stage, spare)
        set_joint(anchor, None, canonical_root.GetPath(), Pose(tuple(pose[:3]), tuple(pose[3:])), Pose(), collision=False)
        UsdPhysics.ArticulationRootAPI.Apply(stage.GetPrimAtPath(base) if ovphysx else anchor.GetPrim())
    else:
        # A container tag leaves PhysX free to choose a central link as
        # its floating root. Bind the canonical root actor for portable USD.
        UsdPhysics.ArticulationRootAPI.Apply(canonical_root if explicit_root else root)


def _author_drives(stage, root, prims, handle, newton, overrides, consumer):
    joints, joint_prims = {}, {}
    tendons = native_tendon_drives(handle.ir) if newton else {}
    pids = native_pid_drives(handle.ir) if newton else {}
    servos = drive_plan(handle.ir, overrides, skip=tendons.keys() | pids.keys())
    drive_damped = set() if newton else physx_drive_damping(handle.ir, servos, overrides)
    for p in prims:
        if not p.IsA(UsdPhysics.Joint):
            continue
        name = p.GetDisplayName() or p.GetName()
        for j in handle.ir.movable_joints:
            if name in _source_names(handle.joint_map, j.name):
                joints[j.name] = p.GetName()
                joint_prims[j.name] = p
                _joint_dynamics(p, j, newton=newton)
                if newton and j.type == "planar":
                    _newton_d6(p, j)
                if newton and j.type == "floating":
                    joints[j.name] = _newton_floating(stage, root, p, j)
        # The plugin owns drive dispatch, including multiple actuators per joint.
        # Remove authored drives so they cannot apply an extra/pseudo target.
        for axis in ("angular", "linear"):
            if p.HasAPI(UsdPhysics.DriveAPI, axis):
                p.RemoveAPI(UsdPhysics.DriveAPI, axis)
        j = next((j for j in handle.ir.movable_joints if joints.get(j.name) == p.GetName()), None)
        if j is not None and j.type in SCALAR_JOINT_TYPES:
            a = servos.get(j.name)
            angular = j.type != "prismatic"
            factor = math.pi / 180 if angular else 1.
            drive = UsdPhysics.DriveAPI.Apply(p, "angular" if angular else "linear")
            drive.CreateTypeAttr("force")
            spring = j.stiffness if not newton else 0.
            drive.CreateStiffnessAttr((spring or (a.kp if a and a.kind == "position" else 0.)) * factor)
            damping = (a.kd if a else 0.) + (j.damping if j.name in drive_damped else 0.)
            drive.CreateDampingAttr(damping * factor)
            drive.CreateTargetPositionAttr(j.springref / factor if spring else 0.)
            drive.CreateTargetVelocityAttr(0.)
            # Do not apply an actuator effort cap to a passive spring.
            drive.CreateMaxForceAttr(math.inf if spring else bound(a.effort_limit if a else None, getattr(j.limits, "effort", None)))
    if set(joints) != {j.name for j in handle.ir.movable_joints if j.name != handle.ir.scene_base}:
        raise ValueError(f"Unable to resolve USD joint names for {handle.ir.name!r}: {joints}")
    if pids:
        from ._pid import author

        author(stage, root, joint_prims, pids.values())
    _couplings(handle.ir, joint_prims, consumer, newton=newton)
    if newton:
        by_name = {p.GetDisplayName() or p.GetName(): p for p in prims if p.IsA(UsdPhysics.Joint)}
        for loop in handle.ir.loop_closures:
            if loop.solver_parameters is None:
                continue
            prim = by_name.get(loop.name)
            if prim is None or not UsdPhysics.Joint(prim).GetExcludeFromArticulationAttr().Get():
                refuse(consumer, "physics.isaac.coupling.unsupported", loop.name,
                       f"{consumer}: no out-of-tree USD joint to carry {loop.name!r} equality tuning")
            schema = "MjcEqualityConnectAPI" if loop.kind == "point" else "MjcEqualityWeldAPI"
            _newton_equality_parameters(prim, schema, loop)
    if handle.ir.tendons:
        authored = author_tendons(stage, root, handle.ir, joint_prims, newton=newton,
                                 driven={a.tendon for a in tendons.values()})
        if tendons:
            author_tendon_drives(stage, root, handle.ir, tendons, authored, overrides, consumer)
    if newton:
        from ._newton_limits import author_limits

        return joints, author_limits(handle, joint_prims)
    return joints, 0


def _finalize_rigid(canonical_root, links, roots, fixed):
    for p in roots:
        p.RemoveAPI(UsdPhysics.ArticulationRootAPI)
    for p in links.values():
        if p != canonical_root and p.HasAPI(UsdPhysics.RigidBodyAPI):
            p.RemoveAPI(UsdPhysics.RigidBodyAPI)
    UsdPhysics.RigidBodyAPI.Apply(canonical_root).CreateKinematicEnabledAttr(fixed)


def _restore_plane_geometry(stage, links, handle):
    # The portable exporter represents planes as meshes for non-physics readers.
    for link in handle.ir.links:
        for i, g in enumerate(link.collisions):
            if not isinstance(g.geometry, Plane):
                continue
            collider = stage.GetPrimAtPath(links[link.name].GetPath().AppendChild(f"C{i}_{usd_identifier(g.name)}"))
            if collider and collider.IsA(UsdGeom.Mesh) and collider.HasAPI(UsdPhysics.CollisionAPI):
                collider.SetTypeName("Plane")
                plane = UsdGeom.Plane(collider)
                plane.CreateAxisAttr("Z")
                w, h = g.geometry.size
                plane.CreateWidthAttr(float(w))
                plane.CreateLengthAttr(float(h))
                collider.RemoveAPI(UsdPhysics.MeshCollisionAPI)


def _static_articulation_planes(stage, base, ir, links, prims):
    """Newton attaches analytic planes only to static frames, even on a fixed articulation."""
    anchored = {ir.root}
    for joint in ir.joints:
        if joint.type == 'fixed' and joint.parent in anchored:
            anchored.add(joint.child)
    cache = UsdGeom.XformCache()
    scope_path = Sdf.Path(base + '/StaticColliders')
    moves, owners = {}, {}
    for link in sorted(anchored):
        for source in Usd.PrimRange(links[link]):
            if not source.IsA(UsdGeom.Plane) or not source.HasAPI(UsdPhysics.CollisionAPI):
                continue
            if not moves:
                UsdGeom.Xform.Define(stage, scope_path)
            path = scope_path.AppendChild(f'Plane{len(moves)}')
            dest = stage.DefinePrim(path, 'Plane')
            dest.GetReferences().AddInternalReference(source.GetPath())
            xf = UsdGeom.Xformable(dest)
            matrix = cache.GetLocalToWorldTransform(source) * cache.GetLocalToWorldTransform(stage.GetPrimAtPath(scope_path)).GetInverse()
            op = xf.AddTransformOp(opSuffix='staticPlane')
            op.Set(matrix)
            xf.SetXformOpOrder([op])
            UsdPhysics.CollisionAPI.Apply(dest)
            source.RemoveAPI(UsdPhysics.CollisionAPI)
            moves[source.GetPath()] = path
            owners[source.GetPath()] = links[link].GetPath()
    if not moves:
        return
    for prim in (*prims, *(stage.GetPrimAtPath(path) for path in moves.values())):
        if prim.HasAPI(UsdPhysics.FilteredPairsAPI):
            rel = UsdPhysics.FilteredPairsAPI(prim).GetFilteredPairsRel()
            targets = rel.GetTargets()
            moved = [dest for src, dest in moves.items() if owners[src] in targets]
            rel.SetTargets(sorted({*(moves.get(path, path) for path in targets), *moved}))
    for source_path, dest_path in moves.items():
        dest = stage.GetPrimAtPath(dest_path)
        owner = stage.GetPrimAtPath(owners[source_path])
        if owner.HasAPI(UsdPhysics.FilteredPairsAPI):
            target = UsdPhysics.FilteredPairsAPI.Apply(dest).CreateFilteredPairsRel()
            paths = UsdPhysics.FilteredPairsAPI(owner).GetFilteredPairsRel().GetTargets()
            target.SetTargets(sorted(set(target.GetTargets()).union(paths) - {dest_path}))
        # Audit lineage only: the geometric data still come from Newton.
        dest.SetCustomDataByKey('unienvSimStaticOwner', str(owner.GetPath()))


def _is_collider(prim):
    # SimReady also applies CollisionAPI to render meshes, explicitly disabled.
    return (prim.HasAPI(UsdPhysics.CollisionAPI)
            and UsdPhysics.CollisionAPI(prim).GetCollisionEnabledAttr().Get() is not False)


def _hide_physics_visuals(prims):
    # Trust the render role for visuals, never duplicate physics-source visuals.
    for p in prims:
        if p.IsA(UsdGeom.Gprim) and not _is_collider(p):
            UsdGeom.Imageable(p).MakeInvisible()


def _author_gravity(consumer, ir, links, prims, disable_gravity, *, newton):
    if disable_gravity:
        if newton:
            for prim in prims:
                # Match the MuJoCo-family scene override: force limits on an
                # authored actuator must not limit the requested cancellation.
                attr = prim.GetAttribute("mjc:actuatorgravcomp")
                if attr and attr.Get():
                    attr.Set(False)
        settings = ((prim, 1.) for prim in prims if prim.HasAPI(UsdPhysics.RigidBodyAPI))
    else:
        for joint in ir.joints:
            if joint.actuator_gravity_compensation:
                reason = ("Newton's imported drive does not preserve the joint's actuator force clamp"
                          if newton else "PhysX only supports disabling gravity on a body")
                refuse(consumer, "physics.isaac.gravity_compensation.unsupported", joint.name,
                       f"{consumer}: {joint.name} requests actuator-routed gravity compensation; {reason}")
        settings = ((links[link.name], link.gravity_compensation) for link in ir.links if link.gravity_compensation)
    for prim, compensation in settings:
        if newton:
            # Newton's rigid MJWarp solver imports this native custom attribute.
            prim.CreateAttribute("mjc:gravcomp", Sdf.ValueTypeNames.Float, custom=False).Set(compensation)
        else:
            if compensation != 1.:
                path = str(prim.GetPath())
                refuse(consumer, "physics.isaac.gravity_compensation.unsupported", path,
                       f"{consumer}: {path} requests gravity compensation {compensation:g}; PhysX requires 0 or 1")
            # Author the schema token directly: Kit-less OvPhysX can read it
            # without registering the Python PhysxSchema plugin.
            prim.AddAppliedSchema("PhysxRigidBodyAPI")
            prim.CreateAttribute("physxRigidBody:disableGravity", Sdf.ValueTypeNames.Bool, custom=False).Set(True)


def _owns_collider(body):
    prims = iter(Usd.PrimRange(body, Usd.TraverseInstanceProxies()))
    for prim in prims:
        if prim != body and prim.HasAPI(UsdPhysics.RigidBodyAPI):
            prims.PruneChildren()
        elif prim.HasAPI(UsdPhysics.CollisionAPI):
            return True
    return False


def _author_frame_inertia(ir, links):
    # Inspect the working stage after welding. A native collider can supply
    # mass or density even when the canonical link has no inertial.
    frames = set()
    for link in ir.links:
        if link.inertial is not None:
            continue
        body = links[link.name]
        if (not body.HasAPI(UsdPhysics.RigidBodyAPI) or body.HasAPI(UsdPhysics.MassAPI)
                or _owns_collider(body)):
            continue
        frames.add(link.name)
        floor = MINIMAL_LINK_INERTIAL
        mass = UsdPhysics.MassAPI.Apply(body)
        mass.CreateMassAttr(floor.mass)
        mass.CreateCenterOfMassAttr(Gf.Vec3f(*floor.com))
        mass.CreateDiagonalInertiaAttr(Gf.Vec3f(*floor.inertia[:3]))
    return frozenset(frames)


def _require_articulation_dofs(prims, handle):
    # An out-of-articulation scalar constraint is not an indexed PhysX DOF.
    # Mapping it by name would later build a zero-width view (or omit part
    # of a larger articulation). Never change native joint membership to
    # make it fit the portable tree. Excluded weld/point closures are not
    # scalar DOFs and must keep their authored exclusion.
    joints = {name for j in handle.ir.movable_joints if j.type in SCALAR_JOINT_TYPES
              for name in _source_names(handle.joint_map, j.name)}
    for p in prims:
        if (p.IsA(UsdPhysics.Joint) and (p.GetDisplayName() or p.GetName()) in joints
                and UsdPhysics.Joint(p).GetExcludeFromArticulationAttr().Get()):
            refuse("ovphysx", "physics.isaac.articulation_membership.unsupported", str(p.GetPath()),
                   f"ovphysx: scalar joint {p.GetPath()} is excluded from the articulation; "
                   "the adapter cannot bind it as an articulation DOF without changing the source physics")


def spawn_physics(stage, base, handle: AdapterAssetHandle, pose, fixed, *, newton=False, isolate_clones=False,
                  replicate_rigids=False, overrides=(), consumer="isaaclab", resolved=None, disable_gravity=False,
                  frozen_fixed_base=False):
    ir = handle.ir
    scene_base = ir.scene_base_joint
    if frozen_fixed_base and consumer == "ovphysx":
        refuse(consumer, "physics.isaac.zero_dof_articulation.unsupported", base,
               f"ovphysx: fully frozen articulation {ir.name!r} triggers empty joint-buffer pinning in "
               "isaaclab_ov articulation_data._pin_proxy_arrays; keep at least one joint live or use Newton/MuJoCo")
    articulated = frozen_fixed_base or any(j is not scene_base for j in ir.movable_joints)
    fixed_rigid = fixed and scene_base is None
    if not articulated and not fixed_rigid and len(ir.mobile_links) != 1:
        if scene_base is None:
            remedy = ("Author the welded parts as one rigid link, "
                      "or use ObjectSpec(fixed=True) if it should be stationary.")
        else:
            stationary = f"remove or weld the inner free joint {scene_base.name!r}"
            if not fixed:
                stationary += " and use ObjectSpec(fixed=True)"
            remedy = f"Author the mobile subtree as one rigid link, or {stationary} if it should be stationary."
        message = (f"{consumer}: asset {ir.name!r} at {base} has multiple welded links and cannot use the "
                   f"single-body dynamic route. {remedy}")
        raise unsupported(PHYSICS_RULES, "physics.isaac.dynamic_weld.unsupported", base, message,
                          consumer=f"{consumer}:physics", role="physics")
    collider_paths, root, links = _prepare_asset_prim(stage, base, handle, pose, newton, resolved, consumer=consumer)
    canonical_root = links[scene_base.child if scene_base else ir.root]
    prims = list(Usd.PrimRange(root))
    if newton and (not handle.native or resolved is not None):
        _tune_newton_colliders(prims)
    if not handle.native and (newton or isolate_clones or replicate_rigids):
        _lower_collision_groups(stage, links, prims, handle.ir)
    elif isolate_clones and any(p.IsA(UsdPhysics.CollisionGroup) for p in prims):
        reason = ("the OvPhysX rigid replicator does not support native nested groups; full-stage deformables use a clone filter"
                  if consumer == "ovphysx" else "the clone-local filter cannot preserve native groups")
        refuse(consumer, "physics.isaac.clone_groups.unsupported", base,
               f"{consumer}: cannot preserve native USD collision groups ({reason}); "
               "use one environment or express the exclusions in portable IR")
    roots = [p for p in prims if p.HasAPI(UsdPhysics.ArticulationRootAPI)]
    pinned_base = fixed and ir.standalone_scene_base is not None
    if articulated:
        if frozen_fixed_base:
            # A fully welded USD export has fixed edges but no rigid-body APIs.
            for name in ir.mobile_links:
                UsdPhysics.RigidBodyAPI.Apply(links[name])
        if consumer == "ovphysx":
            _require_articulation_dofs(prims, handle)
        if handle.native and handle.composition is None:
            by_name = {_source: joint for joint in handle.ir.movable_joints
                       for _source in _source_names(handle.joint_map, joint.name)}
            differences = [detail for p in prims if p.IsA(UsdPhysics.Joint)
                           and (joint := by_name.get(p.GetDisplayName() or p.GetName())) is not None
                           for detail in declared_joint_differences(p, joint, newton=newton)]
            if differences:
                from unienv_sim.assets.composition import CompositionMismatch

                raise CompositionMismatch(f"{consumer}: {handle.ir.name!r}: {'; '.join(differences)}")
        anchor_pose = pose
        if pinned_base:
            # The native weld needs the actor's existing world transform,
            # not the outer scene datum, which may differ from the root link.
            matrix = UsdGeom.XformCache().GetLocalToWorldTransform(canonical_root)
            q = matrix.ExtractRotationQuat().GetNormalized()
            anchor_pose = (*matrix.ExtractTranslation(), q.GetReal(), *q.GetImaginary())
        _author_articulation(stage, base, root, canonical_root, roots, prims, anchor_pose,
                             fixed and (scene_base is None or pinned_base),
                             explicit_root=(scene_base is not None or consumer == 'ovphysx'
                                            or (consumer == 'isaaclab' and not handle.native)),
                             ovphysx=consumer == "ovphysx")
        joints, limit_count = _author_drives(stage, root, prims, handle, newton, overrides, consumer)
    else:
        mobile_links = {name: links[name] for name in ir.mobile_links} if scene_base else links
        _finalize_rigid(canonical_root, mobile_links, roots, fixed_rigid)
        joints, limit_count = {}, 0
    mapped = tuple(_newton_restitution(prims)) if newton else ()
    _restore_plane_geometry(stage, links, handle)
    if not fixed_rigid or articulated:
        _validate_triangle_colliders(Usd.PrimRange(root, Usd.TraverseInstanceProxies()), consumer)
    if newton and fixed and articulated and scene_base is None:
        _static_articulation_planes(stage, base, ir, links, prims)
    if fixed and not articulated and scene_base is None:
        _weld_colliders(stage, canonical_root, links, prims)
        if len(links) > 1 and not handle.native:
            _author_welded_mass(canonical_root, handle.ir)
        if newton:
            _kinematic_planes(canonical_root)
    empty_frames = _author_frame_inertia(handle.ir, links)
    _author_gravity(consumer, handle.ir, links, prims, disable_gravity, newton=newton)
    groups = _replicable_native_groups(base, list(Usd.PrimRange(root))) if replicate_rigids and handle.native else ()
    _hide_physics_visuals(prims)
    sdf_paths = {}
    if consumer == "isaaclab":
        from ._sdf import author

        try:
            sdf_paths = author(handle, stage, links, collider_paths)
        except (ValueError, RuntimeError, OSError) as exc:
            refuse(consumer, "physics.isaac.sdf.unsupported", handle.ir.name, str(exc))
    return links, joints, mapped, groups, empty_frames, collider_paths, sdf_paths, limit_count


def _link_visuals(body):
    """Keep every direct child slot (even skipped ones); append descendants in USD order."""
    direct = {child: i for i, child in enumerate(body.GetChildren())}
    nested = len(direct)
    prims = iter(Usd.PrimRange(body, Usd.TraverseInstanceProxies()))
    for prim in prims:
        if prim != body and (prim.GetCustomDataByKey("unienvSimLink") or prim.HasAPI(UsdPhysics.RigidBodyAPI)
                             or _is_collider(prim)):
            prims.PruneChildren()
            continue
        image = UsdGeom.Imageable(prim)
        if image and (image.GetPurposeAttr().Get() in (UsdGeom.Tokens.guide, UsdGeom.Tokens.proxy)
                      or image.GetVisibilityAttr().Get() == UsdGeom.Tokens.invisible):
            prims.PruneChildren()
            continue
        if prim == body or not prim.IsA(UsdGeom.Gprim):
            continue
        if prim in direct:
            yield direct[prim], prim
        else:
            yield nested, prim
            nested += 1


def attach_visuals(stage, handle, destinations, *, label=None):
    file, asset = open_asset(handle)
    source = find_links(asset, asset.GetDefaultPrim(), handle)
    cache = UsdGeom.XformCache()
    for key, parent in destinations.items():
        body = source[key]
        for i, child in _link_visuals(body):
            path = parent.GetPath().AppendChild(f"Visual_{i}")
            # The reference already carries the Gprim's own transform. Bake only
            # the intervening ancestors, relative to this link, into a wrapper.
            if child.GetParent() != body:
                # Direct children keep today's path unchanged, resetXformStack included.
                matrix, reset = cache.ComputeRelativeTransform(child.GetParent(), body)
                if reset or UsdGeom.Xformable(child).GetResetXformStack():
                    raise ValueError(f"Cannot attach USD visual {child.GetPath()} across resetXformStack "
                                     f"relative to link {body.GetPath()}")
                UsdGeom.Xform.Define(stage, path).AddTransformOp().Set(matrix)
                path = path.AppendChild("mesh")
            target = stage.DefinePrim(path)
            target.GetReferences().AddReference(file, child.GetPath())
            copy_material_binding(stage, file, child, target)
            for subset in UsdShade.MaterialBindingAPI(child).GetMaterialBindSubsets():
                subset_target = target.GetChild(subset.GetPrim().GetName())
                if subset_target:
                    copy_material_binding(stage, file, subset.GetPrim(), subset_target)
            if label is not None:
                label(target, key, child.GetDisplayName() or child.GetName())
