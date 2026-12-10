"""Simulator-free Genesis adapter rules."""

from collections import Counter
from collections.abc import Mapping
from math import inf

import numpy as np

from unienv_sim.assets.ir import Box, Cylinder, Mesh, Plane, SCALAR_JOINT_TYPES, Sphere, TriangleMesh
from unienv_sim.assets.runtime_overrides import bind_overrides
from unienv_sim.errors import unsupported
from unienv_sim.scene.alternatives import SelectionError
from unienv_sim.scene.dist import Choice, Dist, Fixed, Normal, Uniform
from unienv_sim.scene.parity import ParityRule, ParityRules
from unienv_sim.world._speed_limits import UnsupportedPhysicalSpeed


physics_speed = UnsupportedPhysicalSpeed("genesis")

PHYSICS_ADAPTER_RULES = ParityRules("physics", (
    ParityRule("physics.genesis.gravity_compensation.unsupported", "body.gravity_compensation", "refused",
               "Genesis only supports uniform per-entity gravity compensation"),
    ParityRule("physics.genesis.joint_spring.native", "joint.spring", "native", "use native zero-rest DoF stiffness"),
    ParityRule("physics.genesis.joint_spring.drive", "joint.spring", "mapped", "set an unactuated DoF's fixed native position target"),
    ParityRule("physics.genesis.joint_spring.unsupported", "joint.spring", "refused", "reject a preloaded spring sharing a commanded drive"),
    ParityRule("physics.genesis.restitution", "geom.restitution", "approximated", "fit Genesis contact solver damping"),
    ParityRule("physics.genesis.coupling.unsupported", "joint.coupling", "refused", "reject unsupported joint coupling"),
    ParityRule("physics.genesis.contact.unsupported", "geom.contact_parameters", "refused", "reject unsupported contact settings"),
    ParityRule("physics.genesis.feedback", "actuator.feedback", "approximated", "hold adapter torque over substeps"),
    ParityRule("physics.genesis.contact_force", "sensor.ContactForce", "mapped", "rotate link-local force into world frame"),
    ParityRule("physics.genesis.native_joint_torque", "sensor.joint_shaft_effort", "native", "read native output-shaft effort as a separate measurement"),
    ParityRule("physics.genesis.amdgpu", "physics.amdgpu", "native", "select experimental upstream AMDGPU rigid physics"),
    ParityRule("physics.genesis.amdgpu.nonrigid", "physics.amdgpu.nonrigid", "refused", "require CPU or NVIDIA CUDA for deformables or particles"),
    ParityRule("physics.genesis.native_contact_layout", "sensor.ContactForce", "refused", "require build-time rigid links"),
    ParityRule("physics.genesis.drive_bounds", "actuator.velocity_command_bounds", "refused",
               "require sampled command bounds to intersect for every draw"),
    ParityRule("physics.genesis.wrench", "sensor.ForceTorque", "approximated", "balance the rigid subtree"),
))



def _scalar_joint_names(ir):
    return {joint.name for joint in ir.movable_joints if joint.type in SCALAR_JOINT_TYPES}


def _supports_coupling(coupling, scalar):
    return coupling.follower in scalar and (coupling.leader is None or coupling.leader in scalar)


def native_drive(drive, counts, sampled_kp):
    """The same criterion used by layout planning and the native binding."""
    return (counts[drive.joint] == 1 and drive.effort_bias == 0
            and (drive.kind != "velocity" or (drive.kp == 0 and drive.joint not in sampled_kp)))


def writes_dof_info(ir, bindings):
    if any(b.scope == "joint" and b.field != "default_position" for b in bindings):
        return True
    native_fields = {b.target for b in bindings if b.scope == "actuator" and b.field in {"kp", "kd", "effort_limit"}}
    if not native_fields:
        return False
    sampled_kp = {b.target for b in bindings if b.scope == "actuator" and b.field == "kp"}
    counts = Counter(drive.joint for drive in ir.actuators)
    return any(drive.joint in native_fields and native_drive(drive, counts, sampled_kp) for drive in ir.actuators)


def _extremes(value):
    """Conservative host support of a built-in numeric distribution."""
    if isinstance(value, Fixed):
        value = value.value
    if isinstance(value, Choice):
        choices = np.asarray(value.options, dtype=float)
        if value.p is not None:
            choices = choices[np.asarray(value.p) > 0]
        return choices.min(axis=0), choices.max(axis=0)
    if isinstance(value, Uniform):
        return np.asarray(value.low, dtype=float), np.asarray(value.high, dtype=float)
    if isinstance(value, Normal):
        if np.all(np.asarray(value.std) == 0):
            x = np.clip(np.asarray(value.mean, dtype=float),
                        -inf if value.low is None else value.low, inf if value.high is None else value.high)
            return x, x
        return (np.asarray(-inf if value.low is None else value.low, dtype=float),
                np.asarray(inf if value.high is None else value.high, dtype=float))
    if isinstance(value, Dist):
        raise ValueError("distribution has no declared bounds")
    x = np.asarray(value, dtype=float)
    return x, x


def _validate_drive_bounds(name, handle):
    ir, overrides = handle.ir, handle.overrides
    sampled = {}
    for binding in bind_overrides(ir, overrides, name):
        if binding.scope == "actuator" and binding.field in {"velocity_limit", "ctrl_range"}:
            _, selector, field = binding.source
            sampled.setdefault(binding.target, {})[field] = getattr(overrides.actuators[selector], field)
    joints = {j.name: j for j in ir.movable_joints}
    for drive in ir.actuators:
        fields = sampled.get(drive.joint)
        if drive.kind != "velocity" or not fields:
            continue
        gear = drive.control_scale / drive.gear if drive.gear else 0.
        if not gear:
            continue
        command = fields.get("ctrl_range", drive.ctrl_range)
        if command is None:
            continue  # no interval to intersect
        joint_limit = getattr(joints[drive.joint].limits, "velocity", None)
        limit = fields.get("velocity_limit", inf if drive.velocity_limit is None else drive.velocity_limit)
        try:
            v_min, _ = _extremes(limit)
            if joint_limit is not None:
                v_min = np.minimum(v_min, joint_limit)
            c_min, c_max = _extremes(command)
            if gear > 0:
                lower, upper = c_max[0] * gear, c_min[1] * gear
            else:
                lower, upper = c_min[1] * gear, c_max[0] * gear
            if lower > v_min or upper < -v_min or not v_min >= 0:
                raise ValueError("ctrl_range and velocity_limit do not intersect for all draws in physical command units")
        except (ValueError, TypeError, IndexError) as exc:
            subject = f"entity/{name}/actuator/{drive.name}"
            raise unsupported(PHYSICS_ADAPTER_RULES, "physics.genesis.drive_bounds", subject,
                              f"Genesis {subject}: {exc}. Use a fixed interval or bounded distributions whose "
                              "command range intersects every possible velocity limit.",
                              consumer="genesis:physics", role="physics") from exc


def validate_scene(scene, assets):
    """Reject unsupported speed caps and couplings before starting the engine."""
    physics_speed.validate_scene(scene, assets)
    for name, handle in assets.items():
        _validate_drive_bounds(name, handle)
        scalar = _scalar_joint_names(handle.ir)
        for coupling in handle.ir.couplings:
            if not _supports_coupling(coupling, scalar):
                message = f"Genesis {name!r}: joint coupling on {coupling.follower!r} requires scalar joints"
                item = PHYSICS_ADAPTER_RULES.decide("physics.genesis.coupling.unsupported", f"entity/{name}/{coupling.follower}",
                                                   detail=message, consumer="genesis:physics", role="physics")
                raise SelectionError(message, items=(item,))


def gravity_compensation(ir, disable_gravity, name):
    if disable_gravity:
        return 1.
    # Ignore synthetic frames and other massless links. A link with collisions
    # but no explicit inertial can acquire mass in the upstream parser.
    values = {link.gravity_compensation for link in ir.links if link.inertial is not None or link.collisions}
    if any(j.actuator_gravity_compensation for j in ir.joints):
        reason = "cannot apply gravity compensation through the actuator force clamp"
    elif len(values) > 1:
        reason = "native gravity compensation is per entity; cannot preserve these per-body values"
    else:
        return next(iter(values), 0.)
    message = f"Genesis {name!r}: {reason}"
    item = PHYSICS_ADAPTER_RULES.decide("physics.genesis.gravity_compensation.unsupported", f"entity/{name}",
                                       detail=message, consumer="genesis:physics", role="physics")
    raise SelectionError(message, items=(item,))


def mesh_collision_mode(ir):
    """FileMorph controls all cooked colliders; never change unspecified mesh policy."""
    modes = {g.mesh_approximation for link in ir.links for g in link.collisions
             if not isinstance(g.geometry, (Box, Cylinder, Plane, Sphere))}
    if len(modes) == 1:
        return next(iter(modes))
    return None


def mesh_collision_options(ir, tuning):
    if not isinstance(tuning, Mapping):
        raise ValueError("Genesis mesh_collision tuning must be a mapping")
    mode = mesh_collision_mode(ir)
    if mode == "mesh":
        return {"convexify": False}
    if mode == "convex_hull":
        return dict(convexify=True, decompose_object_error_threshold=float("inf"),
                    decompose_robot_error_threshold=float("inf"))
    if mode == "convex_decomposition":
        return {"convexify": True, "decompose_object_error_threshold": 0.,
                "decompose_robot_error_threshold": 0., **tuning}
    return {}


def physics_transport(ir):
    # add_rigid rebuilds the non-scalar DOFs, dynamics and equalities; Rigid
    # consumes canonical actuator definitions, not URDF's transport limits.
    # Both implementation paths reject representations they cannot restore.
    restored = frozenset({
        "actuator", "actuator_gravity_compensation", "collision_filter", "frame", "gravity_compensation", "joint_armature",
        "joint_default", "joint_dynamics",
        "joint_layout", "joint_type",
        "loop_closure", "tendon", "unbounded_drive_transport",
    })
    # The Genesis adapter binds collision settings to their exact source, or
    # refuses ambiguous names in the native parser. Restitution's native
    # mapping is reported separately from the URDF transport decision.
    contacts = {geom.name for link in ir.links for geom in link.collisions
                if not geom.contact.backends.get("genesis")}
    planes = {geom.name for link in ir.links for geom in link.collisions if isinstance(geom.geometry, Plane)}

    scalar = _scalar_joint_names(ir)
    couplings = {c.follower for c in ir.couplings if _supports_coupling(c, scalar)}

    mesh_mode = mesh_collision_mode(ir)
    mapped_meshes = {g.name for link in ir.links for g in link.collisions
                     if mesh_mode and isinstance(g.geometry, (Mesh, TriangleMesh)) and g.mesh_approximation == mesh_mode}

    def declared_restore(loss):
        if loss.feature == "equality_solver_parameters":
            # Scene-dependent clipping is checked after the native build.
            return "asset.equality_solver_parameters.transport", "Bind from canonical IR, not URDF"
        if loss.feature == "mesh_collision" and loss.item in mapped_meshes:
            return "asset.mesh_collision.mapped", f"Map entity-wide {mesh_mode} to Genesis FileMorph mesh cooking"
        return (loss.feature in restored or loss.feature == "joint_coupling" and loss.item in couplings or loss.feature == "contact_parameters" and loss.item in contacts
                or loss.feature == "collision_geometry" and loss.item in planes)

    return declared_restore
