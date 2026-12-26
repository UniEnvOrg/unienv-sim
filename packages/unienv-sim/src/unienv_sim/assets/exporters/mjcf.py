"""MuJoCo 4 MJCF authored and validated with MjSpec."""
from __future__ import annotations

import math
import re
import shutil
import struct
import sys
from xml.etree import ElementTree as ET

import numpy as np

from ...scene.spec import Pose
from .._export_quality import quality_export
from ...state.kinematics import planar_axes
from .._kinematics import compose, quaternion, tensor
from .._mujoco_friction import HOLD_SOLIMP, holds_friction
from .._mujoco_material import classic_metal
from .._resources import resolve
from ..convert import AssetError, Diagnostic, native_exception
from ..ir import Box, Capsule, Cylinder, MINIMAL_LINK_INERTIAL, Mesh, Plane, Sphere
from .primitives import Output, collision_groups_exclude, groups_for
from ._glass import glass_rgba
from ._mesh import collision_mesh, geometry, image, material, material_color, visuals


def collision_name_pattern(geom_name: str) -> re.Pattern[str]:
    """Match add_asset's collision_<index>_<geom> with an optional scene prefix."""
    return re.compile(r"^(?P<prefix>.*)collision_\d+_" + re.escape(geom_name) + r"$")


class MJCFExporter:
    target = "mjcf"
    version = "31"  # phase-centred portable restitution

    def cache_tags(self, ir, role):
        tags = ()
        if role != "render" and any("compliant_contact_stiffness" in g.contact.backends.get("physx", {})
                                    for link in ir.links for g in link.collisions):
            tags = ("compliance-v1",)
        if role != "render" and any(g.mesh_approximation == "convex_decomposition" for link in ir.links for g in link.collisions):
            from ._coacd import cache_inputs

            return (*cache_inputs(), *tags)
        return tags

    @quality_export
    def export(self, ir, out_dir, *, role=None, proxy_visuals=False):
        out = Output(ir, out_dir, role, proxy_visuals, self.target)
        try:
            spec = new_spec(out)
            add_asset(spec, out)
            # The original IR world/free edge has semantic meaning. Distinguish
            # it from a standalone source's implicit scene-placement free base.
            if ir.root == "world" and any(j.parent == ir.root and j.type == "floating" for j in ir.joints):
                spec.add_text(name="unienv_sim_explicit_world_tree", data="1")
            finish(spec, out, keyframes=out.physics and bool(ir.keyframes))
        except AssetError:
            raise
        except Exception as exc:
            raise out.fail("MJCF_EXPORT", exc) from exc
        return out.result(out.root / "asset.xml")


def add_position_keyframes(spec, model, keyframes, default_keyframe):
    """Write named scalar joint positions, leaving other coordinates at qpos0."""
    import mujoco as mj

    scalar = (int(mj.mjtJoint.mjJNT_HINGE), int(mj.mjtJoint.mjJNT_SLIDE))
    columns = {model.joint(i).name: int(model.jnt_qposadr[i]) for i in range(model.njnt)
               if model.jnt_type[i] in scalar}
    for name, key in sorted(keyframes.items()):
        qpos = model.qpos0.copy()
        for joint, value in key.items():
            qpos[columns[joint]] = value
        spec.add_key(name=name, qpos=qpos)
    if default_keyframe is None and "home" in keyframes:
        spec.add_text(name="unienv_sim_no_default_keyframe", data="1")
    elif default_keyframe not in (None, "home"):
        spec.add_text(name="unienv_sim_default_keyframe", data=default_keyframe)


def new_spec(out):
    import mujoco as mj

    spec = mj.MjSpec()
    spec.modelname = out.ir.name
    spec.compiler.degree = False
    spec.modelfiledir = str(out.root)
    # Explicit excludes below implement the IR policy (rather than MuJoCo's
    # implicit, weld-tree-based parent filtering).
    spec.option.disableflags |= int(mj.mjtDisableBit.mjDSBL_FILTERPARENT)
    return spec


def finish(spec, out, filename="asset.xml", *, keyframes=False):
    # Compile with the exact relative filenames that will be serialized.
    # Leave valid native assets unchanged. If MuJoCo names an invalid collision
    # mesh, try the appropriate fallback only on that resource.
    repaired = set()
    while True:
        try:
            # Keys need the compiled joint columns. Keep this compile in the
            # same repair loop; keyless assets still compile only via to_xml.
            if keyframes:
                model = spec.compile()
                add_position_keyframes(spec, model, out.ir.keyframes, out.ir.default_keyframe)
                keyframes = False
            xml = spec.to_xml()
            break
        except ValueError as exc:
            if not _repair_native_collision(spec, out, exc, repaired):
                raise
    root = ET.fromstring(xml)
    # The native XML writer trims floats to six significant digits. Rounding a
    # principal basis can mix large moments into a small off-diagonal term; it
    # can also make a physical tensor fail the strict native triangle check.
    # Write the same explicit values that the in-memory compiler has checked.
    by_name = {body.name: body for body in spec.bodies if body.explicitinertial}
    for node in root.iter("body"):
        body = by_name.get(node.get("name"))
        if body is None:
            continue
        inertial = node.find("inertial")
        if inertial is None:
            inertial = ET.Element("inertial")
            node.insert(0, inertial)
        inertial.attrib.clear()
        for key, values in (("pos", body.ipos), ("quat", body.iquat),
                            ("mass", (body.mass,)), ("diaginertia", body.inertia)):
            inertial.set(key, " ".join(format(v, ".17g") for v in values))
    # Preserve validated scalar limits in radians/metres and SI effort. The
    # native writer can both shift wide ranges and collapse narrow intervals.
    scalar = {j.name: j for j in spec.joints if j.name and j.type.name in ("mjJNT_HINGE", "mjJNT_SLIDE")}
    for node in root.iter("joint"):
        joint = scalar.get(node.get("name"))
        if joint is not None:
            for key, values in (("range", joint.range), ("actuatorfrcrange", joint.actfrcrange)):
                if key in node.attrib:
                    node.set(key, " ".join(format(v, ".17g") for v in values))
            for key, value in (("ref", joint.ref), ("stiffness", joint.stiffness[0]), ("springref", joint.springref)):
                if key in node.attrib:
                    node.set(key, format(value, ".17g"))
    for node in root.findall("equality/*"):
        equality = spec.equality(node.get("name", ""))
        if equality is not None:
            for key in ("solref", "solimp"):
                if key in node.attrib:
                    node.set(key, " ".join(format(v, ".17g") for v in getattr(equality, key)))
    path = out.path(filename)
    path.write_text(ET.tostring(root, encoding="unicode") + "\n", encoding="utf-8")
    return path


def _next_index(spec, out, collection):
    counters = out.memo.setdefault("mj_indices", {})
    index = counters.get(collection)
    if index is None:
        index = len(getattr(spec, collection))
    counters[collection] = index + 1
    return index


def add_asset(spec, out, *, pose=Pose(), prefix="", fixed=True, collision_policy=None):
    out.require_supported_drives()
    import mujoco as mj

    ir = out.ir
    by_child = {j.child: j for j in ir.joints}
    links = {link.name: link for link in ir.links}
    bodies, authored_joints = {}, {}
    joint_types = {"revolute": mj.mjtJoint.mjJNT_HINGE, "continuous": mj.mjtJoint.mjJNT_HINGE,
                   "prismatic": mj.mjtJoint.mjJNT_SLIDE, "spherical": mj.mjtJoint.mjJNT_BALL,
                   "floating": mj.mjtJoint.mjJNT_FREE}
    root_link = links[ir.root]
    root_children = [j for j in ir.joints if j.parent == ir.root]
    synthetic = ir.root == "world" and root_link.inertial is None
    use_world = synthetic and not prefix and pose == Pose() and fixed
    flatten_free = synthetic and not fixed and any(j.type == "floating" for j in root_children)
    if flatten_free:
        out.loss("root_link", ir.root, "free bodies must be top-level; synthetic root mapped to world", "approximated")
    for link in ir.links:
        j = by_child.get(link.name)
        parent = bodies[j.parent] if j else spec.worldbody
        frame = j.origin if j else pose
        if (use_world or flatten_free) and not j:
            body = spec.worldbody
        else:
            if flatten_free and j and j.parent == ir.root:
                frame = compose(pose, frame)
            body = parent.add_body(name=prefix + link.name, pos=frame.position, quat=frame.quat)
        bodies[link.name] = body
        if out.physics and body != spec.worldbody:
            body.gravcomp = link.gravity_compensation
            if inertial := (MINIMAL_LINK_INERTIAL if link.fixed_massless else link.inertial):
                if link.fixed_massless:
                    out.loss("inertia", link.name, "authored the common floor for an explicitly massless fixed link", "approximated")
                principal, axes = np.linalg.eigh(tensor(inertial.inertia))
                mass = inertial.mass
                if (j and j.type != "fixed") or (not j and not fixed):
                    floor = 2 * mj.mjMINVAL
                    if 0. < mass < floor or 0. < principal[0] < floor:
                        if mass > 0.:
                            mass = max(mass, floor)
                        principal = np.where(principal > 0., np.maximum(principal, floor), principal)
                        out.loss("inertia", link.name, f"raised positive mass or moments below MuJoCo's minimum to {floor:g}",
                                 "approximated")
                # Validation allows numerical noise at the triangle boundary;
                # MuJoCo compares the three moments without that tolerance.
                limit = principal[0] + principal[1]
                if limit < principal[2] <= limit + 1e-10 * principal[2]:
                    principal[2] = limit
                    out.loss("inertia", link.name, "clamped the largest principal moment to the triangle boundary", "approximated")
                if np.linalg.det(axes) < 0:
                    axes[:, 0] *= -1
                body.mass = mass
                body.ipos = inertial.com
                body.inertia = principal
                body.iquat = quaternion(axes)
                body.explicitinertial = True
            elif not link.collisions and ((j and j.type != "fixed") or (not j and not fixed)):
                # MuJoCo requires each moving body, including an imported massless
                # intermediate body, to have positive mass and inertia.
                body.mass = 1e-8
                # MjSpec.to_xml omits the inertial when ipos is undefined,
                # even though the in-memory spec compiles with the tiny mass.
                body.ipos = (0., 0., 0.)
                body.inertia = (1e-10,)*3
                body.explicitinertial = True
                out.loss("inertia", link.name, "added tiny inertial to compile a massless moving body", "approximated")
            elif link.collisions:
                out.loss("inertia", link.name, "computed by MuJoCo from collision shapes", "approximated")
        if j and j.type != "fixed":
            if not out.physics:
                out.loss("render_joint_projection", j.name, "render MJCF uses canonical per-link poses instead of solver joints", "approximated")
            elif j.type == "floating" and parent != spec.worldbody:
                if synthetic and fixed and j.parent == ir.root and prefix:
                    out.loss("joint", j.name, "scene requested a fixed base")
                else:
                    raise out.fail("MJCF_NESTED_FREE_JOINT", "MuJoCo free joints require a top-level body", element=j.name)
            elif j.type == "planar":
                u, v, normal = planar_axes(j)
                for label, axis, kind in (("__u", u, "prismatic"), ("__v", v, "prismatic"),
                                          ("", normal, "revolute")):
                    body.add_joint(name=prefix+j.name+label, type=joint_types[kind], axis=axis,
                                   pos=getattr(j, "pivot", (0.,)*3), damping=j.damping,
                                   frictionloss=j.friction, armature=j.armature)
                altered = any((j.damping, j.friction, j.armature))
                feature = "planar_dynamics_decomposition" if altered else "planar_dof_decomposition"
                out.loss(feature, j.name, "planar joint decomposed into three scalar joints", "approximated")
                if j.limits is not None:
                    if math.isfinite(j.limits.lower) or math.isfinite(j.limits.upper):
                        out.loss("joint_limits", j.name, "scalar limits cannot constrain canonical planar coordinates")
                    if j.limits.velocity is not None:
                        out.loss("joint_velocity_limit", j.name, "no passive joint velocity limit in MJCF")
                    if j.limits.effort is not None:
                        out.loss("joint_effort_limit", j.name, "no joint-level effort limit for planar coordinates")
            else:
                scalar = j.type in ("revolute", "continuous", "prismatic")
                kwargs = (dict(axis=j.axis, ref=j.default_position) if scalar else {})
                if holds_friction(j):
                    kwargs["solimp_friction"] = HOLD_SOLIMP
                if scalar and (j.stiffness or j.springref):
                    kwargs.update(stiffness=(j.stiffness, 0., 0.), springref=j.springref)
                if j.actuator_gravity_compensation:
                    kwargs["actgravcomp"] = True
                if j.type != "floating":
                    kwargs["pos"] = getattr(j, "pivot", (0.,)*3)
                if j.limits:
                    lo, hi = j.limits.lower, j.limits.upper
                    if math.isfinite(lo) and math.isfinite(hi) and j.type in ("revolute", "prismatic", "spherical"):
                        if lo == hi:
                            # Keep the DOF and a narrow stop interval; MJCF requires
                            # strictly ordered limits and writes six significant digits.
                            delta = max(abs(lo) * 1e-5, 1e-8)
                            lo, hi = (0., delta) if j.type == "spherical" else (lo - delta, hi + delta)
                            out.loss("joint_limits", j.name, f"equal bounds represented as narrow range ({lo:g}, {hi:g})", "approximated")
                        kwargs.update(limited=True, range=(lo, hi))
                    elif math.isfinite(lo) or math.isfinite(hi):
                        out.loss("joint_limits", j.name, "MuJoCo requires finite two-sided limits")
                    if j.limits.effort is not None and scalar:
                        effort = j.limits.effort
                        if effort == 0.:
                            effort = 1e-10
                            out.loss("joint_effort_limit", j.name, "zero effort clamp represented as ±1e-10", "approximated")
                        kwargs.update(actfrclimited=True, actfrcrange=j.limits.effort_range or (-effort, effort))
                    if j.limits.velocity is not None:
                        out.loss("joint_velocity_limit", j.name, "no passive joint velocity limit in MJCF")
                body.add_joint(name=prefix+j.name, type=joint_types[j.type], damping=j.damping,
                               frictionloss=j.friction, armature=j.armature, **kwargs)
                authored_joints[j.name] = j
        elif not j and not fixed and out.physics and body != spec.worldbody:
            body.add_freejoint(name=prefix + "__base_free")

    masks, excluded = (collision_policy or collision_masks(out)) if out.physics else ({}, ())
    collision_geoms = {}
    for link in ir.links:
        body = bodies[link.name]
        offset = pose if flatten_free and link.name == ir.root else Pose()
        if out.physics:
            for index, geom in enumerate(link.collisions):
                contype, conaffinity = masks[link.name, index]
                params = contact_params(out, geom, spec.option.timestep)
                source = geom.source or link.source
                out.memo.setdefault("mj_collision_sources", {})[geom.name] = source
                if geom.mesh_approximation == "convex_decomposition":
                    shapes = _decomposed_fields(spec, out, geom, source)
                else:
                    shapes = (geom_fields(spec, out, geom.geometry, collision=True, item=geom.name,
                                          mesh_approximation=geom.mesh_approximation),)
                p = compose(offset, geom.origin)
                for shape in shapes:
                    # Each piece retains the canonical geom suffix. Runtime
                    # masks, material changes and solref retiming can find them all.
                    name = f"collision_{_next_index(spec, out, 'geoms')}_{geom.name}"
                    body.add_geom(name=name, pos=p.position, quat=p.quat, contype=contype, conaffinity=conaffinity,
                                  group=3, rgba=(0., 0., 0., 0.), **shape, **params)
                    collision_geoms.setdefault(link.name, []).append((contype, conaffinity))
        if out.visual:
            for geom in link.visuals:
                add_visual(spec, body, out, geom, compose(offset, geom.origin))
    for frame in ir.frames:
        add_site(bodies[frame.link], prefix + frame.name,
                 compose(pose, frame.origin) if flatten_free and frame.link == ir.root else frame.origin)
    if out.physics:
        # Native weld-island filtering cannot be disabled. Do not silently
        # promise collisions between bodies with no relative degrees of freedom.
        # Explicit native contact pairs use different contact mixing semantics.
        islands = {}
        for link in ir.links:
            j = by_child.get(link.name)
            islands[link.name] = islands[j.parent] if j and j.type == "fixed" else link.name
        excluded_set = {tuple(sorted(pair)) for pair in excluded}
        from itertools import combinations

        island_links = {}
        for link in collision_geoms:
            island_links.setdefault(islands[link], []).append(link)
        for members in island_links.values():
            for a, b in combinations(members, 2):
                if tuple(sorted((a, b))) in excluded_set:
                    continue
                if any((ta & ab) or (tb & aa) for ta, aa in collision_geoms[a] for tb, ab in collision_geoms[b]):
                    out.loss("collision_welded_island", "/".join(sorted((a, b))),
                             "MuJoCo suppresses contacts within one welded body island even with filterparent disabled",
                             "approximated", collision_exact=False)
        for a, b in excluded:
            if bodies[a] != bodies[b]:
                spec.add_exclude(bodyname1=bodies[a].name, bodyname2=bodies[b].name)
        add_constraints(spec, out, bodies, authored_joints, prefix,
                        root_offset=pose if flatten_free else Pose())
        for actuator in ir.actuators:
            j = authored_joints.get(actuator.joint)
            if j is None or j.type not in ("revolute", "continuous", "prismatic"):
                out.loss("actuator", actuator.name, "only authored scalar joint actuators are supported")
                continue
            gear = actuator.gear
            if not gear:
                out.loss("actuator", actuator.name, "zero gear transmits no effort")
                continue
            kwargs = {}
            if actuator.ctrl_range is not None:
                lo, hi = actuator.ctrl_range
                if lo == hi:
                    delta = max(abs(lo) * 1e-5, 1e-8)
                    lo, hi = lo - delta, hi + delta
                    out.loss("actuator_limits", actuator.name, f"constant control clamp approximated by ({lo:g}, {hi:g})", "approximated")
                kwargs.update(ctrllimited=True, ctrlrange=(lo, hi))
            if actuator.effort_limit is not None:
                force = actuator.effort_limit / abs(gear)
                if force == 0.:
                    force = 1e-10 / abs(gear)
                    out.loss("actuator_limits", actuator.name, "zero effort clamp represented as ±1e-10", "approximated")
                kwargs.update(forcelimited=True, forcerange=(-force, force))
            a = spec.add_actuator(name=prefix + actuator.name, target=prefix + j.name,
                                  trntype=mj.mjtTrn.mjTRN_JOINT, gear=(gear, 0., 0., 0., 0., 0.), **kwargs)
            if actuator.kind == "position":
                a.set_to_position(kp=actuator.kp / gear**2, kv=actuator.kd / gear**2)
            elif actuator.kind == "velocity":
                a.set_to_velocity(kv=(actuator.kd or actuator.kp) / gear**2)
            else:
                a.set_to_motor()
                if actuator.kp or actuator.kd:
                    out.loss("actuator_gains", actuator.name, "direct motor has no servo gains")
            if actuator.kind == "effort":
                if actuator.control_scale != 1.:
                    out.loss("actuator_control_scale", actuator.name, "control_scale applies to servos only")
                a.gainprm[0] = actuator.effort_gain
            else:
                a.gainprm[0] *= actuator.control_scale
            if actuator.effort_bias:
                a.biastype = mj.mjtBias.mjBIAS_AFFINE
                a.biasprm[0] = actuator.effort_bias / gear
            if actuator.velocity_limit is not None:
                # velrange is a limit used by the actuator delay/history machinery,
                # not a general output joint velocity clamp.
                out.loss("actuator_velocity_limit", actuator.name, "no physical velocity clamp")
    return bodies


def add_site(body, name, pose):
    body.add_site(name=name, pos=pose.position, quat=pose.quat, size=[.003, .003, .003])


def collision_masks(out):
    ir = out.ir
    filt = ir.collision_filter
    signatures = {(link.name, i): groups_for(filt, link.name, geom)
                  for link in ir.links for i, geom in enumerate(link.collisions)}
    unique = tuple(dict.fromkeys(signatures.values()))
    excluded = {tuple(sorted(pair)) for pair in filt.exclude_pairs}
    if not filt.parent_child_collisions:
        excluded.update(tuple(sorted((j.parent, j.child))) for j in ir.joints if j.parent != "world")
    if not filt.group_exclusions:
        return dict.fromkeys(signatures, (1, 1)), sorted(excluded)
    if len(unique) <= 31:
        bits = {g: 1 << i for i, g in enumerate(unique)}
        masks = {g: (bits[g], sum(bits[h] for h in unique if not collision_groups_exclude(filt.group_exclusions, g, h)))
                 for g in unique}
        return {key: masks[g] for key, g in signatures.items()}, sorted(excluded)
    from itertools import combinations

    # More distinct memberships than available bits: body pairs are exact only
    # when every geom pair has the same collision policy.
    memberships = {}
    for (link, _), g in signatures.items():
        memberships.setdefault(link, set()).add(g)
    for a, b in combinations(memberships, 2):
        checks = {collision_groups_exclude(filt.group_exclusions, x, y) for x in memberships[a] for y in memberships[b]}
        if checks == {True}:
            excluded.add(tuple(sorted((a, b))))
        elif len(checks) > 1 and tuple(sorted((a, b))) not in excluded:
            out.loss("collision_filter", f"{a}/{b}", "too many mask signatures; mixed geom exclusions not encoded",
                     collision_exact=False)
    return dict.fromkeys(signatures, (1, 1)), sorted(excluded)


def add_constraints(spec, out, bodies, joints, prefix, root_offset):
    import mujoco as mj

    def solver_kwargs(constraint):
        params = constraint.solver_parameters
        return dict(solref=params.solref, solimp=params.solimp) if params is not None else {}

    used_sites = {site.name for site in spec.sites}
    for i, closure in enumerate(out.ir.loop_closures):
        sites = []
        for side, link, anchor in (("a", closure.link_a, closure.anchor_a), ("b", closure.link_b, closure.anchor_b)):
            name = prefix + f"__closure_{i}_{side}"
            while name in used_sites:
                name += "_"
            used_sites.add(name)
            add_site(bodies[link], name, compose(root_offset, anchor) if link == out.ir.root else anchor)
            sites.append(name)
        spec.add_equality(name=prefix + closure.name, name1=sites[0], name2=sites[1],
                          objtype=mj.mjtObj.mjOBJ_SITE,
                          type=mj.mjtEq.mjEQ_CONNECT if closure.kind == "point" else mj.mjtEq.mjEQ_WELD,
                          **solver_kwargs(closure))
    for i, c in enumerate(out.ir.couplings):
        follower = joints.get(c.follower)
        leader = joints.get(c.leader)
        if follower is None or (c.leader is not None and leader is None) or any(
                j.type not in ("revolute", "continuous", "prismatic") for j in (follower, leader) if j):
            out.loss("joint_coupling", c.follower, "MJCF equalities require scalar joints")
            continue
        offset = c.offset - follower.default_position + (c.multiplier * leader.default_position if leader else 0.)
        name = prefix + f"__coupling_{i}"
        while spec.equality(name) is not None:
            name += "_"
        eq = spec.add_equality(name=name, name1=prefix+c.follower, name2=prefix+c.leader if leader else None,
                               type=mj.mjtEq.mjEQ_JOINT, objtype=mj.mjtObj.mjOBJ_JOINT, **solver_kwargs(c))
        # Set only the polynomial coefficients; mjNEQDATA differs across MuJoCo
        # releases (11 in 3.x, 12 in 4.x), so keep the spec's defaults for the rest.
        eq.data[:5] = [offset, c.multiplier if leader else 0., 0., 0., 0.]
    for t in out.ir.tendons:
        if not t.joints or any(j not in joints or joints[j].type not in ("revolute", "continuous", "prismatic")
                               for j, _ in t.joints):
            out.loss("tendon", t.name, "fixed tendons require scalar joints")
            continue
        kwargs = dict(limited=True, range=t.range) if t.range is not None else {}
        if getattr(t, "spring_length", None) is not None:
            kwargs["springlength"] = t.spring_length
        tendon = spec.add_tendon(name=prefix+t.name, stiffness=t.stiffness, damping=t.damping, **kwargs)
        for j, coefficient in t.joints:
            tendon.wrap_joint(prefix+j, coefficient)


DIRECT_RESTITUTION_STIFFNESS = 3000.
DIRECT_RESTITUTION_IMPEDANCE = (.995, .995, .001, .5, 2.)


def direct_restitution_damping(coefficient, timestep):
    """MuJoCo direct solref damping for one-step normal velocity reversal."""
    # Centre the spring impulse at half a step of overlap. Compress only
    # the near-elastic tail to leave a margin against numerical energy gain.
    # Arithmetic must broadcast over NumPy, Torch and JAX as well as scalars.
    phase = .5 * DIRECT_RESTITUTION_STIFFNESS * timestep**2
    if not 0 < timestep or not phase < 1.:
        raise ValueError("portable restitution needs a positive physics timestep below sqrt(2/K)")
    excess = coefficient - .9
    guarded = coefficient - .4 * excess * (excess > 0.)
    return -(1. + guarded - phase) / timestep


def contact_params(out, geom, timestep):
    native = geom.contact.backends.get("mujoco", {})
    supported = ("friction", "solref", "solimp", "condim", "margin", "gap", "priority", "solreffriction")
    params = {k: v for k, v in native.items() if k in supported and k != "solreffriction"}
    compliance = "compliant_contact_stiffness" in geom.contact.backends.get("physx", {}) and "solref" in params
    for backend, values in geom.contact.backends.items():
        for k in values:
            if compliance and backend == "physx" and k in ("compliant_contact_stiffness", "compliant_contact_damping"):
                continue
            if backend == "mujoco" and k == "solmix":
                out.loss("contact_parameter", geom.name,
                         "mujoco.solmix was removed per geom in MuJoCo 4.1; set scene-wide option.solmix instead")
            elif backend != "mujoco" or k not in params:
                out.loss("contact_parameter", geom.name, f"{backend}.{k}")
    if geom.contact.friction is not None:
        base = params.get("friction", (1., .005, .0001))
        params["friction"] = (geom.contact.friction, *base[1:])
    r = geom.contact.restitution
    if r is not None and "solref" not in params:
        params["solref"] = (-DIRECT_RESTITUTION_STIFFNESS, direct_restitution_damping(r, timestep))
        if "solimp" in params and tuple(params["solimp"]) != DIRECT_RESTITUTION_IMPEDANCE:
            out.loss("contact_parameter", geom.name, "mujoco.solimp replaced by portable restitution impedance")
        params["solimp"] = DIRECT_RESTITUTION_IMPEDANCE
        out.loss("restitution", geom.name, f"direct MuJoCo solref at timestep {timestep:g} s", "approximated")
    elif r is not None and not (compliance and r == 0):
        out.loss("restitution", geom.name, "authored solref takes precedence")
    return params


def geom_fields(spec, out, shape, *, collision=False, mesh=None, item=None, mesh_approximation=None):
    import mujoco as mj

    G = mj.mjtGeom
    if mesh is None:
        if isinstance(shape, Box):
            return dict(type=G.mjGEOM_BOX, size=np.asarray(shape.size)*.5)
        if isinstance(shape, Sphere):
            return dict(type=G.mjGEOM_SPHERE, size=(shape.radius, 0., 0.))
        if type(shape).__name__ == "Ellipsoid":
            return dict(type=G.mjGEOM_ELLIPSOID, size=shape.radii)
        if isinstance(shape, (Capsule, Cylinder)):
            return dict(type=G.mjGEOM_CAPSULE if isinstance(shape, Capsule) else G.mjGEOM_CYLINDER,
                        size=(shape.radius, shape.length/2, 0.))
        if isinstance(shape, Plane):
            return dict(type=G.mjGEOM_PLANE, size=(*[v/2 for v in shape.size], .1))
    mode = getattr(shape, "inertia_mode", None) if collision else "shell"
    key = None
    if collision:
        if mesh_approximation != "convex_hull":
            out.loss("mesh_collision", item, "MuJoCo collision uses the mesh convex hull", "approximated",
                     collision_exact=False)
        if isinstance(shape, Mesh):
            src = resolve(out.ir, shape.path)
            key = ("mj_collision", src, tuple(shape.scale), shape.reference, mode)
            if key in out.memo:
                fields, approximation = out.memo[key]
                out.memo["mj_mesh_inputs"][fields["meshname"]][1].add(item)
                if approximation:
                    out.loss("mesh_collision", item, approximation, "approximated", collision_exact=False)
                return fields
            suffix = src.suffix.lower()
            if suffix in (".obj", ".msh") or (suffix == ".stl" and _native_stl(src)):
                path = out.resource(suffix)
                shutil.copyfile(src, path)
                kwargs = dict(scale=shape.scale, refpos=shape.reference.position, refquat=shape.reference.quat)
                return _mesh_fields(spec, out, path, mode, kwargs, key=key, item=item, collision=True, shape=shape)

    if mesh is None:
        mesh = collision_mesh(out, shape)
    return _converted_mesh_fields(spec, out, mesh, mode, key=key, item=item, collision=collision, shape=shape)


def _decomposed_fields(spec, out, geom, source):
    from ..ir import TriangleMesh
    from ._coacd import cache_inputs, decompose

    item = geom.name
    try:
        if not isinstance(geom.geometry, (Mesh, TriangleMesh)):
            raise TypeError("convex decomposition requires a triangle mesh")
        pieces = getattr(out.ir, '_quality_decomposition', {}).get(id(geom))
        if pieces is None:
            pieces = decompose(out, geom.geometry)
    except (ImportError, OSError) as exc:
        raise out.fail("MJCF_CONVEX_DECOMPOSITION", "cannot use CoACD; install unienv-sim[mesh-decomposition] and check the cache is readable",
                       element=item, native=native_exception("CoACD", exc)) from exc
    except (TypeError, ValueError, RuntimeError, AssetError) as exc:
        raise out.fail("MJCF_CONVEX_DECOMPOSITION", f"requested CoACD decomposition failed: {exc}; supply explicit convex pieces",
                       element=item, native=native_exception("CoACD", exc)) from exc
    _, options, coacd_version, *_ = cache_inputs()
    settings = ", ".join(f"{k}={v}" for k, v in options)
    detail = f"MuJoCo generated {len(pieces)} convex collision piece(s) with CoACD {coacd_version} ({settings})"
    out.loss("mesh_collision", item, detail, "approximated", collision_exact=False)
    out.diagnostics.append(Diagnostic.at("warning", "MJCF_COLLISION_DECOMPOSED", detail, source, element=item,
                                         hint="Author explicit convex pieces to share this collision shape across backends."))
    for piece in pieces:
        path = out.resource(".msh")
        _write_msh(path, piece, collision=True)
        fields = _mesh_fields(spec, out, path, "convex", {}, key=None, item=item, collision=True, shape=geom.geometry)
        out.memo.setdefault("mj_decomposed_meshes", set()).add(fields["meshname"])
        yield fields


def _mesh_fields(spec, out, path, mode, kwargs, *, key, item, collision, shape, approximation=None):
    import mujoco as mj

    name = f"mesh_{_next_index(spec, out, 'meshes')}"
    if mode is not None:
        kwargs["inertia"] = getattr(mj.mjtMeshInertia, f"mjMESH_INERTIA_{mode.upper()}")
    spec.add_mesh(name=name, file=path.relative_to(out.root).as_posix(), **kwargs)
    fields = dict(type=mj.mjtGeom.mjGEOM_MESH, meshname=name)
    out.memo.setdefault("mj_mesh_inputs", {})[name] = (shape, {item}, collision)
    if key is not None:
        out.memo[key] = fields, approximation
    if approximation:
        out.loss("mesh_collision", item, approximation, "approximated", collision_exact=False)
    return fields


def _converted_mesh_fields(spec, out, mesh, mode, *, key, item, collision, shape):
    approximation = None
    if collision:
        mesh, approximation = _solid_collision_mesh(mesh)
        if approximation:
            mode = "convex"
    path = out.resource(".msh")
    _write_msh(path, mesh, collision)
    return _mesh_fields(spec, out, path, mode, {}, key=key, item=item, collision=collision, shape=shape,
                        approximation=approximation)


def _write_msh(path, mesh, collision):
    # MuJoCo's native binary MSH supports a shared index for position, normal,
    # and UV, just like the unmerged Trimesh data. It uses top-origin UVs.
    vertices, faces = np.asarray(mesh.vertices), np.asarray(mesh.faces)
    normals = (np.asarray(mesh.vertex_normals) if "vertex_normals" in mesh._cache.cache else np.empty((0, 3)))
    uv = None if collision else getattr(mesh.visual, "uv", None)
    texcoords = np.column_stack((uv[:, 0], 1. - uv[:, 1])) if uv is not None else np.empty((0, 2))
    if not collision and len(vertices) == 3:
        # The native reader requires four records; the unused duplicate does
        # not change any triangle or corner data.
        vertices = np.concatenate((vertices, vertices[:1]))
        normals = np.concatenate((normals, normals[:1]))
        texcoords = np.concatenate((texcoords, texcoords[:1]))
    with path.open("wb") as stream:
        stream.write(struct.pack("<4i", len(vertices), len(normals), len(texcoords), len(faces)))
        for array, dtype in ((vertices, "<f4"), (normals, "<f4"), (texcoords, "<f4"), (faces, "<i4")):
            stream.write(memoryview(np.ascontiguousarray(array, dtype=dtype)).cast("B") if array.size else b"")


def _repair_native_collision(spec, out, exc, repaired):
    import mujoco as mj

    message = str(exc)
    match = re.search(r"Element name '([^']+)'", message)
    inputs = out.memo.get("mj_mesh_inputs", {}).get(match[1]) if match else None
    if not inputs or match[1] in repaired:
        return False
    name = match[1]
    shape, items, collision = inputs
    if name in out.memo.get("mj_decomposed_meshes", ()):
        raise out.fail("MJCF_CONVEX_DECOMPOSITION", "MuJoCo rejected a generated CoACD piece; supply explicit convex pieces",
                       element=", ".join(sorted(items)), native=native_exception("MuJoCo", exc)) from exc
    mesh = spec.mesh(name)
    if not collision:
        # Only the verbatim native fast path can fall back to an actual
        # geometry conversion here; do not hide errors in converted assets.
        if name not in out.memo.get("mj_native_visuals", ()):
            return False
        from trimesh.util import concatenate

        path = out.resource(".msh")
        _write_msh(path, concatenate(geometry(out, shape)), collision=False)
        mesh.file = path.relative_to(out.root).as_posix()
        repaired.add(name)
        return True
    inertia_only = "mesh volume is too small" in message
    if inertia_only:
        mesh.inertia = mj.mjtMeshInertia.mjMESH_INERTIA_SHELL
        detail = "used shell rather than volume integration for a collision mesh with insufficient enclosed volume"
    elif "coplanar vertices" in message or "at least 4 vertices required" in message:
        hull, detail = _solid_collision_mesh(collision_mesh(out, shape))
        if detail is None:
            return False
        path = out.resource(".msh")
        _write_msh(path, hull, collision=True)
        mesh.file = path.relative_to(out.root).as_posix()
        mesh.refpos, mesh.refquat, mesh.scale = (0., 0., 0.), (1., 0., 0., 0.), (1., 1., 1.)
        mesh.inertia = mj.mjtMeshInertia.mjMESH_INERTIA_CONVEX
    else:
        return False
    repaired.add(name)
    for item in sorted(items):
        # Switching only the mass integration mode does not change the collider.
        out.loss("mesh_collision", item, detail, "approximated", collision_exact=inertia_only)
        source = out.memo["mj_collision_sources"].get(item)
        out.diagnostics.append(Diagnostic.at("warning", "MJCF_COLLISION_MESH_REPAIRED", detail, source, element=item,
                                             hint="Supply a non-degenerate closed collision hull to avoid this approximation.",
                                             native=native_exception("MuJoCo", exc)))
    return True


def _solid_collision_mesh(mesh):
    """An MJCF colliding mesh requires a 3-D convex hull."""
    import trimesh

    points = np.asarray(mesh.vertices)
    centered = points - points.mean(axis=0)
    # Work in metres. A symmetric thickness leaves the collider's center and
    # in-plane footprint unchanged, unlike replacing every surface by a box.
    eig, basis = np.linalg.eigh(centered.T @ centered)
    extent = float(np.ptp(points, axis=0).max())
    threshold = 1e-14 * max(eig[2], 1e-16)
    if eig[0] > threshold:
        return mesh, None
    if eig[1] <= threshold:
        raise ValueError("a zero-area mesh cannot form an MJCF collision hull")
    thickness = max(1e-5, extent * 1e-4)
    delta = basis[:, 0] * (thickness / 2)
    hull = trimesh.convex.convex_hull(np.concatenate((points + delta, points - delta)))
    return hull, f"thickened the coplanar mesh convex hull to {thickness:.6g} m for native collision"


def _native_stl(path):
    # MuJoCo accepts binary STL only, with at most 200,000 facets. The OBJ
    # conversion path also supports ASCII STL and larger meshes.
    with path.open("rb") as stream:
        header = stream.read(84)
    if len(header) != 84:
        return False
    count = int.from_bytes(header[80:84], "little")
    return 1 <= count <= 200_000 and path.stat().st_size == 84 + 50 * count


# Literal LF prefixes let the regex engine skip non-candidate bytes, unlike
# multiline ^. The tokens and the whitespace following them are disjoint;
# possessive quantifiers avoid pointless backtracking on ordinary triangles.
def _obj_probe(pattern):
    # Python 3.10 does not provide possessive quantifiers.
    if sys.version_info < (3, 11):
        pattern = pattern.replace(b"++", b"+")
    return re.compile(pattern), re.compile(rb"\n" + pattern)


_OBJ_FORMAT = (_obj_probe(rb"v[ \t]++(?:\S++[ \t]++){3}[^\s#]"),
               _obj_probe(rb"f[ \t]++(?:[^\s#]++[ \t]++){3}[^\s#]"))
_OBJ_VERTICES = re.compile(rb"\nv[ \t]+")
_OBJ_MATERIAL = re.compile(rb"(?m)^[ \t]*usemtl[ \t]+([^\r\n]+)")


def _native_obj(path):
    raw = path.read_bytes()
    if b"usemtl" in raw and len(set(_OBJ_MATERIAL.findall(raw))) > 1:
        return False
    if any(first.match(raw) or rest.search(raw) for first, rest in _OBJ_FORMAT):
        return False
    vertices = _OBJ_VERTICES.finditer(raw)
    needed = 3 if raw.startswith((b"v ", b"v\t")) else 4
    return all(next(vertices, None) is not None for _ in range(needed))


def _direct_visual(spec, out, geom):
    """Bypass trimesh when one plain native mesh is fully overridden by IR PBR."""
    shape, pbr = geom.geometry, geom.material
    if out.proxy or not isinstance(shape, Mesh) or pbr is None:
        return None
    if any(getattr(pbr, field) for field in ("base_color_texture", "metallic_roughness_texture", "normal_texture",
                                             "occlusion_texture", "emissive_texture", "metallic_texture",
                                             "roughness_texture", "opacity_texture")):
        return None  # Missing UVs still need the regular UV-generation and diagnostics path.
    source = resolve(out.ir, shape.path)
    suffix = source.suffix.lower()
    key = ("mj_visual", source, shape.scale, shape.reference)
    if key in out.memo:
        return out.memo[key]
    if suffix == ".obj":
        if not _native_obj(source):
            return None
    elif suffix != ".stl" or not _native_stl(source):
        return None
    if shape.scale != (1., 1., 1.) or shape.reference != Pose():
        return None  # Avoid changing transform/negative-scale semantics.
    path = out.resource(suffix)
    shutil.copyfile(source, path)
    fields = _mesh_fields(spec, out, path, "shell", {}, key=None, item=geom.name, collision=False, shape=shape)
    out.memo[key] = fields
    out.memo.setdefault("mj_native_visuals", set()).add(fields["meshname"])
    return fields


def add_visual(spec, body, out, geom, pose):
    shape = geom.geometry
    if fields := _direct_visual(spec, out, geom):
        body.add_geom(name=f"visual_{_next_index(spec, out, 'geoms')}_{geom.name}", pos=pose.position, quat=pose.quat,
                      contype=0, conaffinity=0, mass=0., material=add_material(spec, out, geom, None), **fields)
        return
    data = visuals(out, geom, uv_only=True) if isinstance(shape, Mesh) or type(shape).__name__ == "TriangleMesh" else [None]
    for mesh in data:
        if not out.proxy:
            pbr = material(mesh) if mesh is not None and geom.material is None else None
            if geom.material is not None or pbr is not None:
                mat = add_material(spec, out, geom, pbr)
            else:
                mat = ""
                if mesh is not None and mesh.visual.kind in ("vertex", "face"):
                    out.loss("mesh_colors", geom.name, "MJCF OBJ does not carry vertex/face colors")
        else:
            mat = ""
        body.add_geom(name=f"visual_{_next_index(spec, out, 'geoms')}_{geom.name}", pos=pose.position, quat=pose.quat,
                      contype=0, conaffinity=0, mass=0., material=mat, **geom_fields(spec, out, shape, mesh=mesh))


def add_material(spec, out, geom, embedded):
    import mujoco as mj
    from PIL import Image, ImageStat

    pbr = geom.material
    key = ("mj_material", pbr) if pbr else None
    if key is not None and key in out.memo:
        name, entries = out.memo[key]
        for feature, detail, action in entries:
            out.loss(feature, geom.name, detail, action)
        return name
    prior_losses = len(out.losses)
    texture_names = [""] * int(mj.mjtTextureRole.mjNTEXROLE)

    def layer(role, img):
        if img is None:
            return
        path = out.png(img, "RGBA" if role == "RGBA" else "RGB")
        # Color PNGs are sRGB, while numeric maps are already linear. One
        # file can be sampled in both roles, so cannot key on path alone.
        space = mj.mjtColorSpace
        color = role in ("RGB", "RGBA", "EMISSIVE")
        colorspace = space.mjCOLORSPACE_SRGB if color else space.mjCOLORSPACE_LINEAR
        key = ("mj_texture", path, colorspace)
        name = out.memo.get(key)
        if name is None:
            name = f"tex_{_next_index(spec, out, 'textures')}"
            spec.add_texture(name=name, type=mj.mjtTexture.mjTEXTURE_2D, colorspace=colorspace,
                             file=path.relative_to(out.root).as_posix())
            out.memo[key] = name
        texture_names[int(getattr(mj.mjtTextureRole, "mjTEXROLE_" + role))] = name

    from .._texture_sampling import baked_samples

    samples = baked_samples(out, geom, image)

    def tex(ours, theirs):
        if pbr is None:
            return getattr(embedded, theirs, None)
        if samples is not None:
            return samples.get(ours)
        ref = getattr(pbr, ours, None)
        return image(out, ref) if ref else None

    rgba = pbr.base_color if pbr else material_color(embedded)
    mode = pbr.alpha_mode if pbr else (embedded.alphaMode or "opaque").lower()
    glass = pbr and pbr.transmission > 0.
    if glass:
        mode = "blend"  # apply the glass factor below, once ORM is packed
    elif mode == "opaque":
        rgba = (*rgba[:3], 1.)
    elif mode == "mask":
        out.loss("alpha_mode", geom.name, "alpha cutoff is not encoded; using alpha blending", "approximated")
    elif (pbr and pbr.source and (pbr.source.file or "").lower().endswith((".usd", ".usda", ".usdc", ".usdz"))
          and pbr.roughness <= .1 and pbr.metallic <= .05 and 0. < rgba[3] < .2
          and not (pbr.base_color_texture or pbr.opacity_texture or pbr.texture_samples)):
        # Approximate a nearly clear, smooth dielectric pane. MJCF has no
        # optical transmission; a slight tint keeps it readable in GL and
        # Filament. Preserve stronger authored tints and other blend materials.
        rgba = (*(max(color, tint) for color, tint in zip(rgba, (.34, .47, .52))), .25)
        out.loss("alpha_mode", geom.name, "approximated clear USD glass with a tinted alpha-blended surface", "approximated")
    base = tex("base_color_texture", "baseColorTexture")
    if base and mode == "opaque" and base.convert("RGBA").getchannel("A").getextrema() != (255, 255):
        out.loss("texture_alpha_unused", geom.name, "opaque base-color texture drops the unused alpha channel", "approximated")
    packed = tex("metallic_roughness_texture", "metallicRoughnessTexture")
    ao = tex("occlusion_texture", "occlusionTexture")
    rough = tex("roughness_texture", "_missing")
    metal = tex("metallic_texture", "_missing")
    orm = None
    if packed or ao or rough or metal:
        if pbr and (ao or rough or metal or packed):
            # glTF only defines G/B for metallic-roughness. In MuJoCo the
            # corresponding ORM image also carries R = ambient occlusion.
            out.loss("texture_orm_packing", geom.name,
                     "standardized glTF G/B and optional separate occlusion into one MuJoCo RGB ORM image", "approximated")
        size = next(img.size for img in (packed, ao, rough, metal) if img is not None)
        white = Image.new("L", size, 255)
        if packed:
            _, green, blue = packed.convert("RGB").split()
        else:
            green = blue = white

        def channel(img, fallback):
            if img is None:
                return fallback
            if img.size != size:
                out.loss("texture_resolution", geom.name, "resampled channel to common ORM dimensions", "approximated")
            return img.convert("RGB").getchannel("R").resize(size, Image.Resampling.BILINEAR)

        orm = Image.merge("RGB", (channel(ao, white), channel(rough, green), channel(metal, blue)))
    opacity = tex("opacity_texture", "_missing")
    if glass:
        rgba, base = glass_rgba(out, geom, orm, base, opacity)
        opacity = None  # folded into the base texture before glass blending
    layer("RGBA" if mode != "opaque" and base and "A" in base.getbands() else "RGB", base)
    layer("ORM", orm)
    layer("NORMAL", tex("normal_texture", "normalTexture"))
    layer("OPACITY", opacity)
    emissive = tex("emissive_texture", "emissiveTexture")
    emissive_factor = pbr.emissive if pbr else embedded.emissiveFactor
    e = np.asarray(emissive_factor if emissive_factor is not None else (0.,)*3)
    if pbr and (emissive is not None and not np.all(e == 1.) or emissive is None and np.any(e)):
        out.loss("texture_emissive_layer", geom.name, "baked glTF emissive factor into the MuJoCo emissive layer", "approximated")
    if emissive is not None:
        data = np.asarray(emissive.convert("RGB"), dtype=float) / 255
        linear = np.where(data <= .04045, data/12.92, ((data+.055)/1.055)**2.4) * e
        srgb = np.where(linear <= .0031308, 12.92*linear, 1.055*linear**(1/2.4)-.055)
        layer("EMISSIVE", Image.fromarray(np.uint8(np.clip(srgb, 0, 1)*255 + .5)))
    elif np.any(e):
        srgb = np.where(e <= .0031308, 12.92*e, 1.055*e**(1/2.4)-.055)
        layer("EMISSIVE", Image.new("RGB", (1, 1), tuple(int(x*255+.5) for x in np.clip(srgb, 0, 1))))
    name = f"material_{_next_index(spec, out, 'materials')}"
    metallic = pbr.metallic if pbr else embedded.metallicFactor
    roughness = pbr.roughness if pbr else embedded.roughnessFactor
    classic = pbr.classic if pbr is not None else None
    if classic is None and metallic is not None and metallic > 0.:
        metal_factor, rough_factor = metallic, roughness if roughness is not None else 1.
        if orm is not None:
            _, green_mean, blue_mean = ImageStat.Stat(orm).mean
            metal_factor *= blue_mean / 255.
            rough_factor *= green_mean / 255.
        if metal_factor > 0.:
            classic = classic_metal(metal_factor, rough_factor)[1:]
    # Only the legacy lobe changes: rgba is also Filament's base color. Keep
    # native classic defaults (and XML bytes) for unannotated/nonmetal assets.
    legacy = dict(zip(("specular", "shininess", "reflectance"), classic)) if classic is not None else {}
    spec.add_material(name=name, rgba=rgba, textures=texture_names, **legacy,
                      metallic=metallic if metallic is not None else 1.,
                      roughness=roughness if roughness is not None else 1.,
                      emission=float(max(e)))
    if key is not None:
        out.memo[key] = name, tuple((e.feature, e.detail, e.action) for e in out.losses[prior_losses:])
    return name
