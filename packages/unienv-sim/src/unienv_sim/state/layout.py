"""Canonical generalized-coordinate, actuator and slot layouts."""

from collections.abc import Iterator, Sequence

import numpy as np


def joint_widths(joint_type):
    """Number of generalized position and velocity coordinates for a joint type."""
    return {
        "fixed": (0, 0), "floating": (7, 6), "spherical": (4, 3), "planar": (3, 3),
        "revolute": (1, 1), "continuous": (1, 1), "prismatic": (1, 1),
    }[joint_type]


def joint_reference_position(joint):
    """Coordinates at which the child frame equals the joint's authored origin."""
    width, _ = joint_widths(joint.type)
    if joint.type in ("floating", "spherical"):
        return (0.,) * (width - 4) + (1., 0., 0., 0.)
    if width == 1:
        return (joint.default_position,)
    return (0.,) * width


def joint_slices(ir):
    """Joint name -> (q offset, q width, v offset, v width), in canonical order."""
    q = v = 0
    slices = {}
    for joint in ir.movable_joints:
        nq, nv = joint_widths(joint.type)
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
    if joint_type == "planar":
        return ["m", "m", "rad"], ["m/s", "m/s", "rad/s"], "1"
    return ["rad"], ["rad/s"], "N*m"


def asset_layout(ir):
    bodies = tuple(link.name for link in ir.links) if len(ir.links) != 1 else (None,)
    joints = tuple((joint.name, joint.type) for joint in ir.movable_joints)
    actuators = tuple((a.name, a.joint, a.kind) for a in ir.actuators)
    return bodies, joints, actuators, tuple(c.follower for c in ir.couplings)


def slot_asset_key(slot, choice):
    return f"{slot}/{choice}"


def slot_entity(slot, choice):
    return f"{slot}.{choice}"


def split_slot_assets(scene, assets):
    """Slots whose choices need separate state entities rather than one shared layout."""
    return frozenset(slot.name for slot in scene.slots if len({
        asset_layout(assets[slot_asset_key(slot.name, choice.name)].ir) for choice in slot.choices
    }) > 1)


def quaternion_slices(ir) -> Iterator[slice]:
    """Return the four quaternion coordinates of each ball or free joint."""
    return (slice(q + n - 4, q + n) for q, n, _, _ in joint_slices(ir).values() if n in (4, 7))


def resolve_actuator_ids(ir, entity: str, kind: str, ids: Sequence[int] | None, backend_name: str,
                         *, on_invalid=None) -> list[int]:
    """Resolve optional integer columns, rejecting wrong kinds and duplicates.

    Adapters that accept other index-like scalars normalize them before calling.
    ``on_invalid`` optionally constructs a backend-specific validation error.
    """
    if ids is None:
        return [i for i, a in enumerate(ir.actuators) if getattr(a, "command_kind", a.kind) == kind]
    targets = list(ids)
    if any(not isinstance(i, (int, np.integer)) or not 0 <= i < len(ir.actuators) or getattr(ir.actuators[i], "command_kind", ir.actuators[i].kind) != kind
           for i in targets) or len(set(targets)) != len(targets):
        if on_invalid is not None:
            raise on_invalid(targets)
        raise ValueError(f"{backend_name}: invalid {kind} actuator IDs for {entity!r}")
    return targets


def split_asset_key(key: str) -> tuple[str, str]:
    """Split a native asset key, keeping slashes in the choice intact."""
    slot, choice = key.split("/", 1)
    return slot, choice
