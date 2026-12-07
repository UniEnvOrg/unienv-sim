"""Simulator-free Genesis adapter rules."""

from unienv_sim.assets.ir import Plane
from unienv_sim.scene.parity import ParityRule, ParityRules


PHYSICS_ADAPTER_RULES = ParityRules("physics", (
    ParityRule("physics.genesis.restitution", "geom.restitution", "approximated", "fit Genesis contact solver damping"),
    ParityRule("physics.genesis.contact.unsupported", "geom.contact_parameters", "refused", "reject unsupported contact settings"),
    ParityRule("physics.genesis.feedback", "actuator.feedback", "approximated", "hold adapter torque over substeps"),
    ParityRule("physics.genesis.wrench", "sensor.ForceTorque", "approximated", "balance the rigid subtree"),
))


def physics_transport(ir):
    # add_rigid rebuilds the non-scalar DOFs, dynamics and equalities; Rigid
    # consumes canonical actuator definitions, not URDF's transport limits.
    # Both implementation paths reject representations they cannot restore.
    restored = frozenset({
        "actuator", "collision_filter", "frame", "joint_armature", "joint_coupling", "joint_default", "joint_dynamics",
        "joint_layout", "joint_type",
        "loop_closure", "tendon", "unbounded_drive_transport",
    })
    # The Genesis adapter binds collision settings to their exact source, or
    # refuses ambiguous names in the native parser. Restitution's native
    # mapping is reported separately from the URDF transport decision.
    contacts = {geom.name for link in ir.links for geom in link.collisions
                if not geom.contact.backends.get("genesis")}
    planes = {geom.name for link in ir.links for geom in link.collisions if isinstance(geom.geometry, Plane)}

    def declared_restore(loss):
        return (loss.feature in restored or loss.feature == "contact_parameters" and loss.item in contacts
                or loss.feature == "collision_geometry" and loss.item in planes)

    return declared_restore
