"""Author native fixed tendons after their canonical USD joint paths resolve."""
import math

from pxr import Gf, Sdf

from ._usd_joints import joint_axis

def rest_interval(tendon):
    rest = tendon.spring_length
    return rest if tendon.stiffness and rest is not None and rest[0] != rest[1] else None


def physx_penalty(world, tendon):
    if tendon.range is not None:
        return tendon.range, world._tendon_limit_stiffness
    if interval := rest_interval(tendon):
        return interval, tendon.stiffness
    return None


def _attribute(prim, name, typ, value):
    prim.CreateAttribute(name, typ).Set(value)


def tendon_label(index):
    return f"UniEnvFixedTendon_{index}"


def author_tendons(stage, root, ir, prims, *, newton, driven=()):
    types = Sdf.ValueTypeNames
    joints = {joint.name: joint for joint in ir.movable_joints}
    authored = {}
    for i, tendon in enumerate(ir.tendons):
        if not (tendon.stiffness or tendon.damping or tendon.range is not None or tendon.name in driven):
            continue  # Inert bookkeeping tendons do not exert a force.
        rest = tendon.spring_length
        if rest is None:
            length = sum(coef * joints[name].default_position for name, coef in tendon.joints)
            rest = (length, length)
        terms = dict(tendon.joints)
        if newton:
            # USD relationships deduplicate targets, but their parallel
            # coefficient array does not. Combine repeated MJCF paths first.
            terms = {}
            for name, coef in tendon.joints:
                terms[name] = terms.get(name, 0.) + coef
        entries = [(prims[name], joints[name], float(coef)) for name, coef in terms.items()]
        if newton:
            prim = authored[tendon.name] = stage.DefinePrim(root.GetPath().AppendChild(tendon_label(i)), "MjcTendon")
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
                for field, value in (("stiffness", 0. if rest_interval(tendon) else tendon.stiffness), ("damping", tendon.damping),
                                     ("restLength", rest[0])):
                    _attribute(prim, ns + field, types.Float, float(value))

    return authored


def author_tendon_drives(stage, root, ir, drives, tendons, overrides, consumer):
    """Restore the authored force distribution in the working USD, not on the input file."""
    from ._refusals import refuse

    def reject(a, message):
        refuse(consumer, "physics.isaac.tendon.unsupported", a.name, f"{consumer}: {a.name}: {message}")

    if len({a.tendon for a in drives.values()}) != len(drives):
        reject(next(iter(drives.values())), "one native command per fixed tendon is required")
    bindings = {t.name: t.joints for t in ir.tendons}
    relations = {(c.follower, c.leader): c for c in ir.couplings}
    types = Sdf.ValueTypeNames
    for index, a in drives.items():
        if (a.tendon not in tendons or not a.gear or not a.kp or not a.control_scale
                or any(d.scope == "actuator" and d.target == a.joint for d in overrides)):
            reject(a, "requires a fixed tendon and a static affine position drive")
        slope, offset = 0., 0.
        for joint, coefficient in bindings[a.tendon]:
            if joint == a.joint:
                slope += coefficient
            elif (coupling := relations.get((joint, a.joint))) is not None:
                slope += coefficient * coupling.multiplier
                offset += coefficient * coupling.offset
            else:
                reject(a, "fixed tendon is not reducible onto the command joint")
        if not slope:
            reject(a, "fixed tendon has no effective command slope")
        gear = a.gear / slope
        kp, kd = a.kp / a.gear**2, a.kd / a.gear**2
        bias = a.effort_bias / a.gear + kp * gear * offset
        prim = stage.DefinePrim(root.GetPath().AppendChild(f"UniEnvTendonDrive_{index}"), "MjcActuator")
        prim.CreateRelationship("mjc:target").SetTargets([tendons[a.tendon].GetPath()])
        _attribute(prim, "mjc:biasType", types.Token, "affine")
        _attribute(prim, "mjc:gear", types.DoubleArray, [gear, *([0.] * 5)])
        _attribute(prim, "mjc:gainPrm", types.DoubleArray, [kp * a.control_scale, *([0.] * 9)])
        _attribute(prim, "mjc:biasPrm", types.DoubleArray, [bias, -kp, -kd, *([0.] * 7)])
        for name, bounds in (("ctrlRange", a.ctrl_range), ("forceRange", None if a.effort_limit is None else
                              (-a.effort_limit / abs(a.gear), a.effort_limit / abs(a.gear)))):
            if bounds is not None:
                for bound, value in zip(("min", "max"), bounds):
                    _attribute(prim, f"mjc:{name}:{bound}", types.Double, value)


def write_physx_limits(world, name, bind):
    from ._refusals import refuse

    native = bind.native
    names = list(native.fixed_tendon_names)
    ids, limits, gains = [], [], []
    for i, tendon in enumerate(bind.ir.tendons):
        if (penalty := physx_penalty(world, tendon)) is None:
            continue
        label = f"UniEnvFixedTendon_{i}"
        if names.count(label) != 1:
            refuse(world.backend_name, "physics.isaac.tendon.unsupported", f"entity/{name}/{tendon.name}",
                   f"{world.backend_name}: {name}/{tendon.name} has no unique native fixed tendon {label!r}")
        ids.append(names.index(label))
        limits.append(penalty[0])
        gains.append(penalty[1])
    if not ids:
        return
    indices = world._ids_tensor(tuple(ids))
    bounds = world._array(limits)[None].expand(world.batch_size, -1, -1).contiguous()
    native.set_fixed_tendon_position_limit_index(limit=bounds, fixed_tendon_ids=indices)
    stiffness = world._array(gains)[None].expand(world.batch_size, -1).contiguous()
    native.set_fixed_tendon_limit_stiffness_index(limit_stiffness=stiffness, fixed_tendon_ids=indices)
    native.write_fixed_tendon_properties_to_sim_index(fixed_tendon_ids=indices)
