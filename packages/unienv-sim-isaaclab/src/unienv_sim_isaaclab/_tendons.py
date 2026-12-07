"""Author passive fixed tendons after their canonical USD joint paths resolve."""
import math

from pxr import Gf, Sdf

from ._usd_joints import joint_axis

# Units are native force per unit tendon-length error; the solver may exceed
# the bounds under load. A portable tendon does not specify this penalty gain.
PHYSX_LIMIT_STIFFNESS = 500.


def _attribute(prim, name, typ, value):
    prim.CreateAttribute(name, typ).Set(value)


def author_tendons(stage, root, ir, prims, *, newton):
    types = Sdf.ValueTypeNames
    joints = {joint.name: joint for joint in ir.movable_joints}
    for i, tendon in enumerate(ir.tendons):
        if not (tendon.stiffness or tendon.damping or tendon.range is not None):
            continue  # Inert bookkeeping tendons do not exert a force.
        rest = tendon.spring_length
        if rest is None:
            length = sum(coef * joints[name].default_position for name, coef in tendon.joints)
            rest = (length, length)
        entries = [(prims[name], joints[name], float(coef)) for name, coef in tendon.joints]
        if newton:
            prim = stage.DefinePrim(root.GetPath().AppendChild(f"UniEnvFixedTendon_{i}"), "MjcTendon")
            _attribute(prim, "mjc:type", types.Token, "fixed")
            _attribute(prim, "mjc:limited", types.Token, "true" if tendon.range is not None else "false")
            _attribute(prim, "mjc:stiffness", types.Float, float(tendon.stiffness))
            _attribute(prim, "mjc:damping", types.Float, float(tendon.damping))
            _attribute(prim, "mjc:springlength", types.Float2, Gf.Vec2f(*rest))
            prim.CreateRelationship("mjc:path").SetTargets([p.GetPath() for p, _, _ in entries])
            _attribute(prim, "mjc:path:coef", types.FloatArray, [coef for _, _, coef in entries])
            if tendon.range is not None:
                for end, value in zip(("min", "max"), tendon.range):
                    _attribute(prim, f"mjc:range:{end}", types.Float, float(value))
        else:
            children = {j.child for _, j, _ in entries}
            tag = f"UniEnvFixedTendon_{i}"
            ns = f"physxTendon:{tag}:"
            for prim, joint, coef in entries:
                is_root = joint.parent not in children
                prim.AddAppliedSchema(f"PhysxTendonAxis{'Root' if is_root else ''}API:{tag}")
                _attribute(prim, ns + "gearing", types.FloatArray,
                           [coef * math.pi / 180 if joint.type != "prismatic" else coef])
                _attribute(prim, ns + "forceCoefficient", types.FloatArray, [coef])
                _attribute(prim, ns + "jointAxis", types.TokenArray, [joint_axis(prim)])
                if not is_root:
                    continue
                for field, value in (("stiffness", tendon.stiffness), ("damping", tendon.damping),
                                     ("restLength", rest[0])):
                    _attribute(prim, ns + field, types.Float, float(value))


def write_physx_limits(world, name, bind):
    from ._refusals import refuse

    native = bind.native
    names = list(native.fixed_tendon_names)
    ids, limits = [], []
    for i, tendon in enumerate(bind.ir.tendons):
        if tendon.range is None:
            continue
        label = f"UniEnvFixedTendon_{i}"
        if names.count(label) != 1:
            refuse(world.backend_name, "physics.isaac.tendon.unsupported", f"entity/{name}/{tendon.name}",
                   f"{world.backend_name}: {name}/{tendon.name} has no unique native fixed tendon {label!r}")
        ids.append(names.index(label))
        limits.append(tendon.range)
    indices = world._ids_tensor(tuple(ids))
    bounds = world._array(limits)[None].expand(world.batch_size, -1, -1).contiguous()
    native.set_fixed_tendon_position_limit_index(limit=bounds, fixed_tendon_ids=indices)
    native.set_fixed_tendon_limit_stiffness_index(limit_stiffness=PHYSX_LIMIT_STIFFNESS, fixed_tendon_ids=indices)
    native.write_fixed_tendon_properties_to_sim_index(fixed_tendon_ids=indices)
