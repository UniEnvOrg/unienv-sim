"""Canonical generalized-coordinate, actuator and slot layouts."""


def joint_slices(ir):
    """Joint name -> (q offset, q width, v offset, v width), in canonical order."""
    q = v = 0
    slices = {}
    for joint in ir.movable_joints:
        nq, nv = {"spherical": (4, 3), "floating": (7, 6)}.get(joint.type, (1, 1))
        slices[joint.name] = (q, nq, v, nv)
        q, v = q + nq, v + nv
    return slices


def joint_units(joint_type):
    """Units of the coordinates and of a scalar actuator on the joint, if known."""
    if joint_type == "prismatic":
        return ["m"], ["m/s"], "N"
    if joint_type == "spherical":
        return ["1"] * 4, ["rad/s"] * 3, "1"
    if joint_type == "floating":
        return ["m"] * 3 + ["1"] * 4, ["m/s"] * 3 + ["rad/s"] * 3, "1"
    return ["rad"], ["rad/s"], "N*m"


def asset_layout(ir):
    bodies = tuple(link.name for link in ir.links) if len(ir.links) != 1 else (None,)
    joints = tuple((joint.name, joint.type) for joint in ir.movable_joints)
    actuators = tuple((a.name, a.joint, a.kind) for a in ir.actuators)
    return bodies, joints, actuators


def slot_asset_key(slot, choice):
    return f"{slot}/{choice}"


def slot_entity(slot, choice):
    return f"{slot}.{choice}"


def split_slot_assets(scene, assets):
    """Slots whose choices need separate state entities rather than one shared layout."""
    return frozenset(slot.name for slot in scene.slots if len({
        asset_layout(assets[slot_asset_key(slot.name, choice.name)].ir) for choice in slot.choices
    }) > 1)
