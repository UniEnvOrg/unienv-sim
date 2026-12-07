"""Simulator-free declarations of what the Genesis URDF adapter restores."""


def physics_transport(ir):
    # add_rigid rebuilds the non-scalar DOFs, dynamics and equalities; Rigid
    # consumes canonical actuator definitions, not URDF's transport limits.
    # Both implementation paths reject representations they cannot restore.
    restored = frozenset({
        "actuator", "collision_filter", "frame", "joint_armature", "joint_default", "joint_dynamics", "joint_layout", "joint_type",
        "loop_closure", "tendon", "unbounded_drive_transport",
    })
    # Link-wide uniform friction is restored; foreign backend settings do not
    # apply. Positive restitution or Genesis-specific settings are actual losses.
    contacts, blocked = set(), set()
    for link in ir.links:
        friction = {geom.contact.friction for geom in link.collisions}
        if len(friction) != 1:
            blocked.update(geom.name for geom in link.collisions)
            continue
        if (value := next(iter(friction))) is not None and value <= 0:
            blocked.update(geom.name for geom in link.collisions)
            continue  # Genesis applies a nonzero solver floor
        for geom in link.collisions:
            target = contacts if geom.contact.restitution in {None, 0.0} and not geom.contact.backends.get("genesis") else blocked
            target.add(geom.name)
    contacts.difference_update(blocked)
    return lambda loss: loss.feature in restored or loss.feature == "contact_parameters" and loss.item in contacts
