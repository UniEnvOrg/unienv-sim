"""Build-time realization of a graft through OpenUSD references."""
from dataclasses import replace
from itertools import combinations
import math

from pxr import Gf, Tf, Usd, UsdGeom, UsdPhysics

from unienv_sim import Pose
from unienv_sim.assets.composition import CompositionMismatch, certify_realization
from unienv_sim.assets.convert import AssetError
from unienv_sim.errors import SelectionError
from unienv_sim.assets.exporters.primitives import collision_groups_exclude, groups_for
from unienv_sim.assets.exporters.usd import author_keyframes, set_joint, transform
from unienv_sim.assets.importers.primitives import compose_pose
from unienv_sim.assets.importers.usd import read_stage
from unienv_sim.assets.ir import JointCoupling, JointLimits, SCALAR_JOINT_TYPES, Tendon
from unienv_sim.state.kinematics import joint_motion_pose


class _CannotReference(ValueError):
    """A reference cannot express this assembly; generate the graft instead."""


def _name(prim):
    return prim.GetDisplayName() or prim.GetName()


def _ancestor_link(prim, links):
    while prim and prim.GetPath() not in links:
        prim = prim.GetParent()
    return links.get(prim.GetPath()) if prim else None


def _qualify(stage, reference, local_links, part_ir, prefix, part_index):
    """Give the native body/joint tables unambiguous leaf names as well as display names."""
    canonical = {prim.GetPath(): name for name, prim in local_links.items()}
    joints = {j.name for j in part_ir.joints}
    frames = {f.name for f in part_ir.frames}
    actuators = {a.name for a in part_ir.actuators}
    moves = []
    for prim in Usd.PrimRange(reference):
        path = prim.GetPath()
        if prim.IsInstance() or UsdGeom.Xformable(prim) and UsdGeom.Xformable(prim).GetResetXformStack():
            raise _CannotReference(f"part {part_index} uses instances or resets its transform stack")
        if path in canonical:
            name = canonical[path]
        elif prim.IsA(UsdPhysics.Joint) and _name(prim) in joints:
            name = _name(prim)
            actuator = prim.GetCustomDataByKey("unienvSimActuatorName")
            if actuator in actuators:
                prim.SetCustomDataByKey("unienvSimActuatorName", prefix + actuator)
        else:
            if prim.IsA(UsdGeom.Xform) and _name(prim) in frames:
                prim.SetDisplayName(prefix + _name(prim))
            if prim.IsA(UsdPhysics.Joint) and UsdPhysics.Joint(prim).GetExcludeFromArticulationAttr().Get():
                prim.SetDisplayName(prefix + _name(prim))
            continue
        prim.SetDisplayName(prefix + name)
        if path == reference.GetPath():
            continue  # Already uniquely named by the part number.
        leaf = f"Part{part_index}_{prim.GetName()}"
        dest = path.GetParentPath().AppendChild(leaf)
        if stage.GetPrimAtPath(dest):
            raise _CannotReference(f"cannot allocate a unique USD name for {path}")
        moves.append((path, dest))
    # NamespaceEditor authors relocates in the anonymous layer and updates
    # relationships, including colliders, joint endpoints and material bindings.
    final = dict(canonical)
    for path, dest in sorted(moves, key=lambda pair: -pair[0].pathElementCount):
        editor = Usd.NamespaceEditor(stage)
        if not editor.MovePrimAtPath(path, dest) or not editor.CanApplyEdits() or not editor.ApplyEdits():
            raise _CannotReference(f"cannot namespace referenced prim {path}")
        final = {p.ReplacePrefix(path, dest): name for p, name in final.items()}
    return {prefix + n: stage.GetPrimAtPath(p) for p, n in final.items()}


def _reference_part(stage, path, part, part_ir, local_name, prefix, index, placement, *, newton):
    from ._usd import find_links, open_asset, validate_newton_usd

    try:
        source, native = open_asset(part)
    except (SelectionError, AssetError, OSError) as exc:
        raise _CannotReference(f"cannot materialize part {part_ir.name!r}: {exc}") from exc
    if part.native:
        overrides = part.overrides
        if (overrides.links or overrides.joints or overrides.actuators or overrides.geoms or overrides.collision_geoms
                or overrides.scale or part.body_map or part.joint_map):
            raise _CannotReference(f"part {part_ir.name!r} needs portable overrides or aliases on its native USD")
        if newton:
            validate_newton_usd(source, native)
    mount = UsdGeom.Xform.Define(stage, path)
    source_prim = native.GetDefaultPrim()
    reference = stage.DefinePrim(path + f"/Source{index}")
    reference.GetReferences().AddReference(source, source_prim.GetPath())
    local_links = find_links(stage, reference, part)
    root = local_links[local_name]
    cache = UsdGeom.XformCache()
    root_matrix = cache.GetLocalToWorldTransform(root)
    mount.AddTransformOp().Set(root_matrix.GetInverse() * placement)  # USD uses row vectors.
    # Foreign fixed-base anchors lock the mounted part to the outside world.
    # Remove only those anchors, retaining all internal fixed joints.
    for prim in list(Usd.PrimRange(reference)):
        if prim.HasAPI(UsdPhysics.ArticulationRootAPI):
            prim.RemoveAPI(UsdPhysics.ArticulationRootAPI)
            if prim.HasAPI(UsdPhysics.ArticulationRootAPI):
                raise _CannotReference(f"cannot remove referenced articulation root {prim.GetPath()}")
        for schema in ("PhysxArticulationAPI", "NewtonArticulationRootAPI"):
            if schema in prim.GetAppliedSchemas():
                prim.RemoveAppliedSchema(schema)
        if prim.IsA(UsdPhysics.FixedJoint):
            joint = UsdPhysics.FixedJoint(prim)
            left, right = joint.GetBody0Rel().GetTargets(), joint.GetBody1Rel().GetTargets()
            if (left or right) == [root.GetPath()] and not (left and right):
                prim.SetActive(False)
    return _qualify(stage, reference, local_links, part_ir, prefix, index)


def _filters(stage, root, ir, links, geom_names):
    paths = {prim.GetPath(): name for name, prim in links.items()}
    geometry = {(link.name, g.name): g for link in ir.links for g in link.collisions}
    records = {}
    for prim in list(Usd.PrimRange(root)):
        if prim.IsA(UsdPhysics.CollisionGroup):
            prim.SetActive(False)
            continue
        if prim.HasAPI(UsdPhysics.FilteredPairsAPI):
            UsdPhysics.FilteredPairsAPI(prim).GetFilteredPairsRel().SetTargets([])
        if not prim.HasAPI(UsdPhysics.CollisionAPI) or not UsdPhysics.CollisionAPI(prim).GetCollisionEnabledAttr().Get():
            continue
        link = _ancestor_link(prim, paths)
        name = geom_names.get(link, "") + _name(prim)
        key = link, name
        if key not in geometry or key in records:
            raise _CannotReference(f"unmapped or duplicate collider {prim.GetPath()}")
        prim.SetDisplayName(name)
        records[key] = prim
    if records.keys() != geometry.keys():
        raise _CannotReference(f"part USD does not expose graft colliders {sorted(geometry.keys() - records.keys())}")
    filt = ir.collision_filter
    whole = {tuple(sorted(pair)) for pair in filt.exclude_pairs}
    if not filt.parent_child_collisions:
        whole.update(tuple(sorted((j.parent, j.child))) for j in ir.joints)
    targets = {}

    def exclude(first, second):
        targets.setdefault(first, set()).add(second.GetPath())
        targets.setdefault(second, set()).add(first.GetPath())

    for a, b in sorted(whole):
        exclude(links[a], links[b])
    colliders = [(link, records[link, name], groups_for(filt, link, geom)) for (link, name), geom in geometry.items()]
    for (a, pa, ga), (b, pb, gb) in combinations(colliders, 2):
        if a != b and tuple(sorted((a, b))) not in whole and collision_groups_exclude(filt.group_exclusions, ga, gb):
            exclude(pa, pb)
    for prim, others in targets.items():
        UsdPhysics.FilteredPairsAPI.Apply(prim).CreateFilteredPairsRel().SetTargets(sorted(others))
    for prim in Usd.PrimRange(root):
        if prim.IsA(UsdPhysics.Joint):
            joint = UsdPhysics.Joint(prim)
            a, b = joint.GetBody0Rel().GetTargets(), joint.GetBody1Rel().GetTargets()
            if len(a) == len(b) == 1 and a[0] in paths and b[0] in paths:
                joint.CreateCollisionEnabledAttr(tuple(sorted((paths[a[0]], paths[b[0]]))) not in whole)


def reference_stage(composition, *, newton):
    stage = Usd.Stage.CreateInMemory("UniEnvComposition.usda")
    root = UsdGeom.Xform.Define(stage, "/Asset").GetPrim()
    stage.SetDefaultPrim(root)
    UsdGeom.SetStageUpAxis(stage, UsdGeom.Tokens.z)
    UsdGeom.SetStageMetersPerUnit(stage, 1.)
    ir = composition.ir
    author_keyframes(root, ir)
    mounts = {j.child: j for j in ir.joints if j.type == "fixed" and
              composition.names[j.parent][0] != composition.names[j.child][0]}
    roots, links, prefixes = {}, {}, {}
    # Use graft order, not insertion order in the recipe's part mapping.
    order = dict.fromkeys(composition.names[link.name][0] for link in ir.links)
    for index, name in enumerate(order):
        part = composition.parts[name]
        part_ir = part.selected_part_ir()
        local = part_ir.root
        body = next(link.name for link in ir.links if composition.names[link.name] == (name, local))
        prefix = body.removesuffix(local)
        roots[name] = body
        mount = mounts.get(body)
        placement = Gf.Matrix4d(1)
        if mount is not None:
            # Use the actual referenced parent's authored configuration. A
            # native file can start at a different coordinate from the merged key.
            p = mount.origin
            placement.SetRotate(Gf.Quatd(p.quat[0], Gf.Vec3d(*p.quat[1:])))
            placement.SetTranslateOnly(Gf.Vec3d(*p.position))
            placement *= UsdGeom.XformCache().GetLocalToWorldTransform(links[mount.parent])
        mapped = _reference_part(stage, f"/Asset/Mount{index}", part, part_ir, local, prefix, index, placement, newton=newton)
        if ir.movable_joints and not part.native and not part_ir.movable_joints:
            # A generated standalone fixed part has static xforms. Once
            # grafted into an articulation its links must be rigid bodies so
            # both mounting joints bind, just as in a full graft export.
            for prim in mapped.values():
                UsdPhysics.RigidBodyAPI.Apply(prim)
        links.update(mapped)
        prefixes.update(dict.fromkeys(mapped, prefix))
    part_roots = set(roots.values())
    for i, joint in enumerate(ir.joints):
        if joint.child not in part_roots:
            continue
        mount = UsdPhysics.FixedJoint.Define(stage, f"/Asset/FixedMount{i}")
        mount.GetPrim().SetDisplayName(joint.name)
        set_joint(mount, links[joint.parent].GetPath(), links[joint.child].GetPath(), joint.origin, Pose(), collision=False)
    paths = {p.GetPath(): n for n, p in links.items()}
    existing = {(_ancestor_link(p, paths), _name(p)) for p in Usd.PrimRange(root)
                if p.IsA(UsdGeom.Xform) and p.GetPath() not in paths}
    for i, frame in enumerate(ir.frames):
        if (frame.link, frame.name) not in existing:
            marker = UsdGeom.Xform.Define(stage, links[frame.link].GetPath().AppendChild(f"UniEnvFrame{i}"))
            marker.GetPrim().SetDisplayName(frame.name)
            transform(marker, frame.origin)
    _filters(stage, root, ir, links, prefixes)
    return stage, links


def _readback(stage, root, graft, *, newton):
    """Complete only the portable values the Isaac builder owns outside UsdPhysics."""
    from ._parity import physics_transport
    from unienv_sim.assets.convert import LossEntry

    articulation = bool(graft.movable_joints)
    # Newton honors joint collision flags even inside articulations; PhysX does not.
    actual = read_stage(stage, root=root, articulation=articulation, joint_collision=newton or not articulation)
    restored = physics_transport(graft, newton=newton)
    from ._usd import declared_joint_differences

    canonical = {j.name: j for j in graft.joints}
    declared = []
    authored = {_name(p): p for p in stage.Traverse() if p.IsA(UsdPhysics.Joint)}
    joints = []
    for j in actual.joints:
        expected = canonical.get(j.name)
        if expected is None or j.type not in SCALAR_JOINT_TYPES:
            joints.append(j)
            continue
        prim = authored.get(j.name)
        if prim is None:
            joints.append(j)
            continue
        declared.extend(declared_joint_differences(prim, expected, newton=newton))
        changes, limits = {}, {}
        for field, feature in (("armature", "joint_armature"), ("friction", "joint_friction"),
                               ("velocity", "joint_velocity_limit"), ("damping", "joint_damping")):
            if restored(LossEntry(feature, j.name, "dropped")):
                if field == "velocity":
                    limits[field] = getattr(expected.limits, field, None)
                else:
                    changes[field] = getattr(expected, field)
        if restored(LossEntry("joint_effort_limit", j.name, "dropped")):
            limits["effort"] = getattr(expected.limits, "effort", None)
        if limits:
            changes["limits"] = replace(j.limits or JointLimits(-math.inf, math.inf), **limits)
        # Native initial coordinates vary per part. The adapter writes the
        # merged startup key; leave the native FK function unchanged.
        q = expected.default_position
        changes.update(origin=compose_pose(j.origin, joint_motion_pose(j, q)), default_position=q)
        joints.append(replace(j, **changes))
    drives = {drive.name: drive for drive in actual.actuators}
    for a in graft.actuators:
        d = drives.get(a.name)
        if d is None:
            # A native single drive has no portable actuator name unless
            # the file was authored with UniEnv's existing display metadata.
            matched = [d for d in drives.values() if d.joint == a.joint]
            if len(matched) == sum(drive.joint == a.joint for drive in graft.actuators) == 1:
                d = matched[0]
                drives.pop(d.name)
        if d is None:
            if restored(LossEntry("actuator", a.name, "dropped")):
                drives[a.name] = a
        else:
            drives[a.name] = replace(d, name=a.name, gear=a.gear, control_scale=a.control_scale, effort_gain=a.effort_gain,
                                     ctrl_range=a.ctrl_range, velocity_limit=a.velocity_limit)
    couplings = {c.follower: c for c in graft.couplings}
    for name, prim in authored.items():
        relation = prim.GetRelationship("newton:mimicJoint")
        if relation and relation.GetTargets():
            targets = relation.GetTargets()
            if len(targets) != 1 or not (leader := stage.GetPrimAtPath(targets[0])):
                raise CompositionMismatch(f"{prim.GetPath()}: mimic joint requires one valid target")
            offset = float(prim.GetAttribute("newton:mimicCoef0").Get() or 0.)
            coefficient = prim.GetAttribute("newton:mimicCoef1").Get()
            multiplier = 1. if coefficient is None else float(coefficient)
            if UsdPhysics.RevoluteJoint(prim):
                offset = math.radians(offset)
            enabled = prim.GetAttribute("newton:mimicEnabled")
            if enabled and enabled.Get() is False:
                couplings.pop(name, None)
            else:
                couplings[name] = JointCoupling(name, _name(leader), multiplier, offset)
    tendons, native_differences = _read_tendons(stage, graft, authored, newton=newton)
    colliders = {link.name: {g.name for g in link.collisions} for link in actual.links}
    presence = tuple(f"{link.name!r}: expected enabled colliders {sorted(names)}, got {sorted(found)}"
                     for link in graft.links if (names := {g.name for g in link.collisions}) != (found := colliders.get(link.name, set())))
    return (replace(actual, joints=tuple(joints), actuators=tuple(drives.values()), couplings=tuple(couplings.values()),
                    tendons=tendons, keyframes=graft.keyframes, default_keyframe=graft.default_keyframe),
            (*native_differences, *presence, *declared))


def _read_tendons(stage, graft, joints, *, newton):
    """UsdPhysics has no tendon; read the native declarations if a source carries one."""
    result = {t.name: t for t in graft.tendons}
    differences = []
    for prim in stage.Traverse():
        if prim.GetTypeName() != "MjcTendon":
            continue
        name = _name(prim)
        def attr(key):
            return prim.GetAttribute("mjc:" + key).Get()
        rel = prim.GetRelationship("mjc:path")
        targets = rel.GetTargets() if rel else ()
        coef = attr("path:coef")
        if attr("type") != "fixed" or coef is None or len(coef) != len(targets):
            differences.append(f"unsupported native tendon {prim.GetPath()}")
            continue
        bindings = tuple((_name(stage.GetPrimAtPath(p)), float(c)) for p, c in zip(targets, coef))
        # Adapter-generated names are indices, not names of portable tendons.
        if (index := name.removeprefix("UniEnvFixedTendon_")) != name and index.isdecimal():
            if int(index) < len(graft.tendons):
                name = graft.tendons[int(index)].name
        rest = attr("springlength")
        bounds = (attr("range:min"), attr("range:max")) if attr("limited") == "true" else None
        result[name] = Tendon(name, bindings, attr("stiffness") or 0., attr("damping") or 0.,
                              bounds, tuple(rest) if rest is not None else None)
    if not newton:
        # A native PhysX tendon cannot be overwritten safely by the portable
        # authoring helper (it creates a separate instance). Surface it in
        # the check instead of pretending that its authored values were read.
        for prim in joints.values():
            if any(schema.startswith("PhysxTendonAxis") for schema in prim.GetAppliedSchemas()):
                differences.append(f"unchecked native PhysX tendon schema on {prim.GetPath()}")
    return tuple(result.values()), tuple(differences)


def composed_stage(handle, *, consumer, newton):
    """Return the selected USD reference and its checked, root-relative collider identities."""
    from unienv_sim.assets.overrides import disables_colliders

    from ._usd import _disable_native_colliders, find_links, open_asset, validate_newton_usd

    composition = handle.composition
    if composition.realization == "verbatim":
        try:
            overrides = handle.overrides
            if (overrides.links or overrides.geoms or overrides.collision_geoms or overrides.joints
                    or overrides.actuators or overrides.scale):
                raise _CannotReference("composition overrides need a single portable USD export")
            stage, links = reference_stage(composition, newton=newton)
        except (_CannotReference, Tf.ErrorException, ValueError) as exc:
            handle.generate_composition(f"cannot reference the part USDs: {exc}")
            composition = handle.composition
        else:
            handle.prepare()  # Record the selected reference realization without exporting the graft.
            source = stage.GetRootLayer().identifier
            return source, stage, _checked(handle, stage, links, consumer, newton)
    source, stage = open_asset(handle)
    if newton and handle.supplied:
        validate_newton_usd(source, stage)
    # Spawn references just the default prim: inspect the same composition
    # boundary, not other opinions in the source file's scene.
    effective = Usd.Stage.CreateInMemory("UniEnvCompositionCheck.usda")
    root = effective.DefinePrim("/Asset")
    effective.SetDefaultPrim(root)
    UsdGeom.SetStageUpAxis(effective, UsdGeom.Tokens.z)
    UsdGeom.SetStageMetersPerUnit(effective, 1.)
    root.GetReferences().AddReference(source)
    if handle.native and disables_colliders(handle.overrides):
        _disable_native_colliders(stage, root, handle, consumer)
    links = find_links(effective, root, handle)
    return source, stage, _checked(handle, effective, links, consumer, newton)


def _checked(handle, stage, links, consumer, newton):
    from ._usd import source_collider_paths

    composition = handle.composition
    root = links[composition.ir.root]
    actual, differences = _readback(stage, root, composition.ir, newton=newton)
    if composition.ir.movable_joints:
        differences += tuple(f"{name!r}: expected an enabled, non-kinematic rigid body"
                             for name, prim in links.items() if (
                                 not prim.HasAPI(UsdPhysics.RigidBodyAPI) or
                                 not UsdPhysics.RigidBodyAPI(prim).GetRigidBodyEnabledAttr().Get() or
                                 UsdPhysics.RigidBodyAPI(prim).GetKinematicEnabledAttr().Get()))
    # Binding resolves native joints and bodies by name. USD readback can
    # enumerate a branched articulation in a different order from the graft.
    handle.record_composition_check(certify_realization(composition, actual, consumer, toolchain=(consumer, Usd.GetVersion()),
        inputs=composition.input_fingerprints(), native_differences=differences, state_by_name=True))
    # The graft can point to leaf MJCF/URDF paths. The checked realization
    # supplies both the collider identity and its USD prim at the reference
    # boundary, which may have an entirely different namespace.
    return source_collider_paths(actual, stage.GetDefaultPrim().GetPath())
