"""Simulator-free declarations of what the Genesis URDF adapter restores."""


def physics_transport(ir):
    # add_rigid rebuilds the non-scalar DOFs, dynamics and equalities; Rigid
    # consumes canonical actuator definitions, not URDF's transport limits.
    # Both implementation paths reject representations they cannot restore.
    restored = frozenset({
        "actuator", "collision_filter", "frame", "joint_armature", "joint_default", "joint_dynamics", "joint_layout", "joint_type",
        "loop_closure", "tendon", "unbounded_drive_transport",
    })
    # The Genesis adapter binds collision settings to their exact source, or
    # refuses ambiguous names in the native parser. Restitution's native
    # mapping is reported separately from the URDF transport decision.
    contacts = {g.name for link in ir.links for g in link.collisions}
    return lambda loss: loss.feature in restored or loss.feature == "contact_parameters" and loss.item in contacts
