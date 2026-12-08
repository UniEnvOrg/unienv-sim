"""Static, portable patches on a verbatim assembly's public MjSpec fields."""
from math import isfinite

import mujoco as mj
import numpy as np

from unienv_sim.assets.composition import CompositionMismatch
from unienv_sim.assets.exporters.mjcf import DIRECT_RESTITUTION_IMPEDANCE, DIRECT_RESTITUTION_STIFFNESS, direct_restitution_damping
from unienv_sim.assets.ir import Box, Capsule, Cylinder, Ellipsoid, Sphere
from unienv_sim.assets.overrides import disabled_collision_keys, disables_colliders
from unienv_sim.assets.scaling import scale_ir

from .scaling import scale_spec


def masked_geom_names(spec, overrides, body_map=None):
    """Resolve against native names; explicit pairs can use maskless geoms."""
    if not disables_colliders(overrides):
        return set()
    body_map = body_map or {}
    keys = {f"{body_map.get(g.parent.name, g.parent.name)}/{g.name}": g.name for g in spec.geoms}
    return {keys[key] for key in disabled_collision_keys(overrides, keys)}


def mask_colliders(spec, overrides, body_map=None):
    disabled = masked_geom_names(spec, overrides, body_map)
    if disabled:
        for geom in spec.geoms:
            if geom.name in disabled:
                geom.contype = geom.conaffinity = 0
        # Explicit native pairs bypass contype/conaffinity.
        for pair in tuple(spec.pairs):
            if pair.geomname1 in disabled or pair.geomname2 in disabled:
                spec.delete(pair)
    return disabled


def apply_composition_overrides(spec, before, after, overrides):
    """Apply only changed portable fields; do not reconstruct unrelated native data."""
    def unsupported(subject):
        raise CompositionMismatch(f"MuJoCo composition {after.name!r}: override cannot preserve native {subject}")

    if overrides.scale not in (None, 1.):
        scale = overrides.scale
        try:
            scale_spec(spec, scale, after.name, preserve_density=False)
        except ValueError as exc:
            raise CompositionMismatch(str(exc)) from exc
        before = scale_ir(before, scale)
    masked = mask_colliders(spec, overrides)
    for first, link in zip(before.links, after.links):
        body = spec.body(link.name)
        patches = {g.name: g for g in link.collisions}
        changed_shapes = first.collisions != link.collisions and any(
            g.name in patches and (g.geometry != patches[g.name].geometry or g.origin != patches[g.name].origin)
            for g in first.collisions)
        if first.inertial != link.inertial or (changed_shapes and link.inertial is not None):
            if body is None or body == spec.worldbody or link.inertial is None:
                unsupported(f"inertia on {link.name!r}")
            i = link.inertial
            xx, yy, zz, xy, xz, yz = i.inertia
            body.mass, body.ipos, body.fullinertia = i.mass, i.com, (xx, yy, zz, xy, xz, yz)
            body.inertia[:] = 0.
            body.explicitinertial = True
        if first.collisions == link.collisions:
            continue
        if body is None:
            unsupported(f"colliders on {link.name!r}")
        visuals = {g.name for g in link.visuals}
        for original in first.collisions:
            geom = spec.geom(original.name)
            if geom is None:
                # Portable MJCF exports allocate globally unique collider names.
                from .segmentation import canonical_geom_name

                matches = [g for g in body.geoms if canonical_geom_name(g.name, generated=True, collision=True) == original.name]
                if len(matches) == 1:
                    geom = matches[0]
            patch = patches.get(original.name)
            if original == patch or (patch is None and original.name in masked):
                continue
            if geom is None:
                unsupported(f"collider {link.name}/{original.name}")
            if patch is None:
                if link.inertial is not None and not body.explicitinertial:
                    unsupported(f"removing the inertia-defining geom {link.name}/{original.name}")
                # A native geom may also supply visuals; don't delete it if
                # only its physics role was removed.
                if original.name in visuals:
                    geom.contype = geom.conaffinity = 0
                else:
                    spec.delete(geom)
                continue
            if patch.geometry != original.geometry:
                shape = patch.geometry
                sizes = ((mj.mjtGeom.mjGEOM_BOX, tuple(x/2 for x in shape.size)) if isinstance(shape, Box) else
                         (mj.mjtGeom.mjGEOM_SPHERE, (shape.radius, 0., 0.)) if isinstance(shape, Sphere) else
                         (mj.mjtGeom.mjGEOM_CAPSULE, (shape.radius, shape.length/2, 0.)) if isinstance(shape, Capsule) else
                         (mj.mjtGeom.mjGEOM_CYLINDER, (shape.radius, shape.length/2, 0.)) if isinstance(shape, Cylinder) else
                         (mj.mjtGeom.mjGEOM_ELLIPSOID, shape.radii) if isinstance(shape, Ellipsoid) else None)
                if sizes is None:
                    unsupported(f"geometry on {link.name}/{patch.name}")
                geom.type, geom.size = sizes
                geom.meshname = geom.hfieldname = ""
                geom.fromto[:] = np.nan
            if patch.origin != original.origin or patch.geometry != original.geometry:
                from unienv_sim.assets.ir import Mesh

                if isinstance(patch.geometry, Mesh) and patch.geometry.reference != original.geometry.reference:
                    unsupported(f"mesh origin on {link.name}/{patch.name}")
                if geom.frame is not None:
                    unsupported(f"framed geom origin on {link.name}/{patch.name}")
                geom.pos, geom.quat = patch.origin.position, patch.origin.quat
                geom.alt.type = mj.mjtOrientation.mjORIENTATION_QUAT
                geom.fromto[:] = np.nan
            if patch.contact.friction != original.contact.friction:
                geom.friction[0] = patch.contact.friction
            if patch.contact.restitution != original.contact.restitution:
                if "solref" in original.contact.backends.get("mujoco", {}):
                    unsupported(f"restitution on {link.name}/{patch.name} with an authored solref")
                geom.solref = (-DIRECT_RESTITUTION_STIFFNESS, direct_restitution_damping(patch.contact.restitution, spec.option.timestep))
                geom.solimp = DIRECT_RESTITUTION_IMPEDANCE
            if patch.groups != original.groups:
                unsupported(f"collision mask groups on {link.name}/{patch.name}")
    if after.collision_filter.groups != before.collision_filter.groups or after.collision_filter.group_exclusions != before.collision_filter.group_exclusions:
        unsupported("collision mask groups")
    if before.collision_filter.parent_child_collisions != after.collision_filter.parent_child_collisions:
        unsupported("parent–child collision policy")
    exclusions = {frozenset((e.bodyname1, e.bodyname2)) for e in spec.excludes}
    for a, b in after.collision_filter.exclude_pairs:
        if (a, b) not in before.collision_filter.exclude_pairs and frozenset((a, b)) not in exclusions:
            spec.add_exclude(bodyname1=a, bodyname2=b)
    for frame in after.frames[len(before.frames):]:
        body = spec.body(frame.link)
        if body is None or spec.site(frame.name) is not None:
            unsupported(f"frame {frame.name!r} on {frame.link!r}")
        body.add_site(name=frame.name, pos=frame.origin.position, quat=frame.origin.quat)
    for first, joint in zip(before.joints, after.joints):
        native = spec.joint(joint.name)
        if first == joint:
            continue
        if native is None or native.type not in (mj.mjtJoint.mjJNT_HINGE, mj.mjtJoint.mjJNT_SLIDE):
            unsupported(f"joint {joint.name!r}")
        if first.default_position != joint.default_position:
            # Composition defaults are merged into keys; preserve the native
            # spring/equality coordinates instead of moving the solver reference.
            if after.default_keyframe is None or after.keyframes[after.default_keyframe].get(joint.name) != joint.default_position:
                unsupported(f"reference position on joint {joint.name!r} outside a default key")
        for field, mapped in (("damping", "damping"), ("friction", "frictionloss"), ("armature", "armature")):
            if getattr(first, field) != getattr(joint, field):
                if field == "damping" and not np.isscalar(native.damping):
                    native.damping = (joint.damping, *native.damping[1:])
                else:
                    setattr(native, mapped, getattr(joint, field))
        if first.limits != joint.limits:
            limits = joint.limits
            if limits and limits.velocity is not None and (first.limits is None or limits.velocity != first.limits.velocity):
                unsupported(f"physical speed limit on joint {joint.name!r}")
            if limits and any(map(isfinite, (limits.lower, limits.upper))):
                if not all(map(isfinite, (limits.lower, limits.upper))) or limits.lower >= limits.upper:
                    unsupported(f"position limits on joint {joint.name!r}")
                factor = 180/np.pi if native.compiler.degree and native.type == mj.mjtJoint.mjJNT_HINGE else 1.
                native.limited, native.range = True, (limits.lower*factor, limits.upper*factor)
            else:
                native.limited = False
            effort = limits.effort if limits else None
            native.actfrclimited = effort is not None
            if effort is not None:
                native.actfrcrange = (-effort, effort)
    by_name = {a.name: a for a in before.actuators}
    for drive in after.actuators:
        old = by_name.get(drive.name)
        if old == drive:
            continue
        a = spec.actuator(drive.name)
        if a is None:
            a = spec.add_actuator(name=drive.name, target=drive.joint, trntype=mj.mjtTrn.mjTRN_JOINT,
                                  gear=(drive.gear, 0., 0., 0., 0., 0.))
        if old is None or (drive.kind, drive.kp, drive.kd) != (old.kind, old.kp, old.kd):
            if a.trntype != mj.mjtTrn.mjTRN_JOINT:
                unsupported(f"non-joint actuator {drive.name!r} gain or type")
            gear2 = drive.gear**2
            if drive.kind == "position":
                a.set_to_position(kp=drive.kp/gear2, kv=drive.kd/gear2)
            elif drive.kind == "velocity":
                a.set_to_velocity(kv=(drive.kd or drive.kp)/gear2)
            else:
                a.set_to_motor()
            a.gainprm[0] = drive.effort_gain if drive.kind == "effort" else a.gainprm[0]*drive.control_scale
        if old is None or drive.ctrl_range != old.ctrl_range:
            a.ctrllimited = drive.ctrl_range is not None
            if drive.ctrl_range is not None:
                a.ctrlrange = drive.ctrl_range
        if old is None or drive.effort_limit != old.effort_limit:
            a.forcelimited = drive.effort_limit is not None
            if drive.effort_limit is not None:
                value = drive.effort_limit/abs(drive.gear)
                a.forcerange = (-value, value)
        if drive.velocity_limit is not None and (old is None or old.velocity_limit != drive.velocity_limit):
            unsupported(f"physical speed limit on actuator {drive.name!r}")
