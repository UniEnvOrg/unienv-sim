"""Simulator-free Genesis adapter rules."""

from unienv_sim.assets.ir import Plane
from unienv_sim.scene.alternatives import SelectionError
from unienv_sim.scene.parity import ParityRule, ParityRules


PHYSICS_ADAPTER_RULES = ParityRules("physics", (
    ParityRule("physics.genesis.restitution", "geom.restitution", "approximated", "fit Genesis contact solver damping"),
    ParityRule("physics.genesis.coupling.unsupported", "joint.coupling", "refused", "reject unsupported joint coupling"),
    ParityRule("physics.genesis.contact.unsupported", "geom.contact_parameters", "refused", "reject unsupported contact settings"),
    ParityRule("physics.genesis.feedback", "actuator.feedback", "approximated", "hold adapter torque over substeps"),
    ParityRule("physics.genesis.wrench", "sensor.ForceTorque", "approximated", "balance the rigid subtree"),
))


SCALAR_JOINTS = frozenset({"revolute", "continuous", "prismatic"})


def _scalar_joint_names(ir):
    return {joint.name for joint in ir.movable_joints if joint.type in SCALAR_JOINTS}


def _supports_coupling(coupling, scalar):
    return coupling.follower in scalar and (coupling.leader is None or coupling.leader in scalar)


def validate_scene(scene, assets):
    """Reject unsupported couplings before either the simulator or its host starts."""
    for name, handle in assets.items():
        scalar = _scalar_joint_names(handle.ir)
        for coupling in handle.ir.couplings:
            if not _supports_coupling(coupling, scalar):
                message = f"Genesis {name!r}: joint coupling on {coupling.follower!r} requires scalar joints"
                item = PHYSICS_ADAPTER_RULES.decide("physics.genesis.coupling.unsupported", f"entity/{name}/{coupling.follower}",
                                                   detail=message, consumer="genesis:physics", role="physics")
                raise SelectionError(message, items=(item,))


def physics_transport(ir):
    # add_rigid rebuilds the non-scalar DOFs, dynamics and equalities; Rigid
    # consumes canonical actuator definitions, not URDF's transport limits.
    # Both implementation paths reject representations they cannot restore.
    restored = frozenset({
        "actuator", "collision_filter", "frame", "joint_armature", "joint_default", "joint_dynamics",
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

    def declared_restore(loss):
        return (loss.feature in restored or loss.feature == "joint_coupling" and loss.item in couplings or loss.feature == "contact_parameters" and loss.item in contacts
                or loss.feature == "collision_geometry" and loss.item in planes)

    return declared_restore
