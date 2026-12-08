"""Build-time realization of a graft through OpenUSD references."""
from dataclasses import replace
from itertools import combinations
import math

from pxr import Usd, UsdGeom, UsdPhysics

from unienv_sim import Pose
from unienv_sim.assets.composition import certify_realization
from unienv_sim.assets.exporters.primitives import collision_groups_exclude, groups_for, usd_identifier
from unienv_sim.assets.exporters.usd import set_joint, transform
from unienv_sim.assets.importers.primitives import compose_pose, inverse
from unienv_sim.assets.importers.usd import read_stage
from unienv_sim.assets.ir import SCALAR_JOINT_TYPES
from unienv_sim.state.kinematics import joint_motion_pose, link_pose_map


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


def _reference_part(stage, path, part, part_ir, local_name, prefix, index, pose, *, newton):
    from ._usd import find_links, open_asset, validate_newton_usd

    source, native = open_asset(part)
    if newton and part.native:
        validate_newton_usd(source, native)
    mount = UsdGeom.Xform.Define(stage, path)
    source_prim = native.GetDefaultPrim()
    reference = stage.DefinePrim(path + f"/Source{index}")
    reference.GetReferences().AddReference(source, source_prim.GetPath())
    local_links = find_links(stage, reference, part)
    root = local_links[local_name]
    cache = UsdGeom.XformCache()
    root_matrix = cache.GetLocalToWorldTransform(root)
    transform(mount, pose)
    placement = UsdGeom.Xformable(mount).GetLocalTransformation()
    mount.ClearXformOpOrder()
    mount.AddTransformOp().Set(root_matrix.GetInverse() * placement)  # USD uses row vectors.
    # Foreign fixed-base anchors lock the mounted part to the outside world.
    # Remove only those anchors, retaining all internal fixed joints.
    for prim in list(Usd.PrimRange(reference)):
        if prim.HasAPI(UsdPhysics.ArticulationRootAPI):
            prim.RemoveAPI(UsdPhysics.ArticulationRootAPI)
            if prim.HasAPI(UsdPhysics.ArticulationRootAPI):
                raise _CannotReference(f"cannot remove referenced articulation root {prim.GetPath()}")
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
    poses = {}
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
        overrides = part.overrides
        if (part.native and (overrides.links or overrides.joints or overrides.actuators or overrides.geoms or overrides.scale)
                or part.body_map or part.joint_map):
            raise _CannotReference(f"part {name!r} needs portable overrides or aliases on its native USD")
        mount = mounts.get(body)
        pose = Pose() if mount is None else compose_pose(poses[mount.parent], mount.origin)
        mapped = _reference_part(stage, f"/Asset/Mount{index}", part, part_ir, local, prefix, index, pose, newton=newton)
        links.update(mapped)
        prefixes.update(dict.fromkeys(mapped, prefix))
        poses.update((prefix + n, p) for n, p in link_pose_map(part_ir, root=pose).items())
    for i, joint in enumerate(ir.joints):
        if joint.child not in roots.values():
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

    actual = read_stage(stage, root=root)
    restored = physics_transport(graft, newton=newton)
    canonical = {j.name: j for j in graft.joints}
    authored = {_name(p): p for p in stage.Traverse() if p.IsA(UsdPhysics.Joint)}
    joints = []
    for j in actual.joints:
        expected = canonical.get(j.name)
        if expected is None or j.type not in SCALAR_JOINT_TYPES:
            joints.append(j)
            continue
        prim = authored[j.name]
        changes, limits = {}, {}
        for field, feature, names, angular in (
            ("armature", "joint_armature", ("newton:armature", "physxJoint:armature"), False),
            ("friction", "joint_friction", ("newton:friction",), False),
            ("velocity", "joint_velocity_limit", ("newton:velocityLimit", "physxJoint:maxJointVelocity"), True),
        ):
            values = [(attr.Get(), name) for name in names if (attr := prim.GetAttribute(name)) and attr.HasAuthoredValue()]
            if values:
                value, name = values[0]
                if angular and name.startswith("physxJoint:") and j.type != "prismatic":
                    value = math.radians(value)
            elif restored(LossEntry(feature, j.name, "dropped")):
                value = getattr(expected.limits, field, None) if field == "velocity" else getattr(expected, field)
            else:
                continue
            if field == "velocity":
                limits[field] = value
            else:
                changes[field] = value
        if not prim.GetCustomDataByKey("unienvSimPassiveDamping") and restored(LossEntry("joint_damping", j.name, "dropped")):
            changes["damping"] = expected.damping
        if restored(LossEntry("joint_effort_limit", j.name, "dropped")):
            limits["effort"] = getattr(expected.limits, "effort", None)
        if limits:
            from unienv_sim.assets.ir import JointLimits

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
            if restored(LossEntry("actuator", a.name, "dropped")):
                drives[a.name] = a
        else:
            drives[a.name] = replace(d, gear=a.gear, control_scale=a.control_scale, effort_gain=a.effort_gain,
                                     ctrl_range=a.ctrl_range, velocity_limit=a.velocity_limit)
    couplings = {c.follower: c for c in graft.couplings}
    for name, prim in authored.items():
        relation = prim.GetRelationship("newton:mimicJoint")
        if relation and relation.GetTargets():
            from unienv_sim.assets.ir import JointCoupling

            leader, = relation.GetTargets()
            offset = float(prim.GetAttribute("newton:mimicCoef0").Get())
            multiplier = float(prim.GetAttribute("newton:mimicCoef1").Get())
            if UsdPhysics.RevoluteJoint(prim):
                offset = math.radians(offset)
            couplings[name] = JointCoupling(name, _name(stage.GetPrimAtPath(leader)), multiplier, offset)
    return replace(actual, joints=tuple(joints), actuators=tuple(drives.values()), couplings=tuple(couplings.values()),
                   tendons=graft.tendons, keyframes=graft.keyframes, default_keyframe=graft.default_keyframe)


def composed_stage(handle, *, consumer, newton):
    from ._usd import find_links, open_asset, validate_newton_usd

    composition = handle.composition
    if composition.realization == "verbatim":
        try:
            if handle.overrides.links or handle.overrides.geoms or handle.overrides.joints or handle.overrides.actuators or handle.overrides.scale:
                raise _CannotReference("composition overrides need a single portable USD export")
            stage, links = reference_stage(composition, newton=newton)
        except (ValueError, RuntimeError) as exc:
            handle.generate_composition(f"cannot reference the part USDs: {exc}")
            composition = handle.composition
        else:
            source = stage.GetRootLayer().identifier
            return _checked(handle, stage, links, source, consumer, newton)
    source, stage = open_asset(handle)
    if newton and handle.supplied:
        validate_newton_usd(source, stage)
    links = find_links(stage, stage.GetDefaultPrim(), handle)
    return _checked(handle, stage, links, source, consumer, newton)


def _checked(handle, stage, links, source, consumer, newton):
    composition = handle.composition
    actual = _readback(stage, links[composition.ir.root], composition.ir, newton=newton)
    handle.record_composition_check(certify_realization(composition, actual, consumer,
        toolchain=(consumer, Usd.GetVersion()), inputs=composition.input_fingerprints()))
    return source, stage
