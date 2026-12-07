"""Torch-free drive decisions shared by USD authoring and native binding."""

from collections import Counter
import math

from unienv_sim.assets.ir import SCALAR_JOINT_TYPES


def drive_plan(ir, overrides=(), *, vbd=False):
    """Use implicit drives for ordinary servo joints; keep independent limits for compound drives."""
    count = Counter(a.joint for a in ir.actuators)
    # Newton chooses gain-dependent target topology at model compile. An
    # explicit portable servo allows draws to cross zero without a rebuild.
    explicit = {draw.target for draw in overrides if draw.scope == "actuator" and draw.field in {"kp", "kd"}}
    if vbd:
        # VBD does not enforce native drive force caps. Use the existing
        # explicit, clipped servo law instead, not an unbounded native drive.
        limits = {j.name: getattr(j.limits, "effort", None) for j in ir.movable_joints}
        explicit.update(a.joint for a in ir.actuators if math.isfinite(bound(a.effort_limit, limits.get(a.joint))))
        sampled = {d.target for d in overrides if d.field == "effort_limit" and d.scope == "actuator"}
        explicit.update(a.joint for a in ir.actuators if a.name in sampled)
    return {a.joint: a for a in ir.actuators if a.joint not in explicit and count[a.joint] == 1 and a.kind != "effort"
            and (a.kind != "velocity" or not a.kp) and not a.effort_bias}


def bound(*limits):
    return min((x for x in limits if x is not None), default=float("inf"))


def physx_drive_damping(ir, servos, overrides):
    """Passive damping can share an unlimited zero-velocity position drive.

    ``kp*(target-q) - kd*qdot - damping*qdot`` has the same force law as
    the summed drive. With a force cap or a nonzero velocity target it does
    not: clipping must not clip passive damping or add it to target feed-in.
    """
    capped = {draw.target for draw in overrides if draw.scope == "actuator" and draw.field == "effort_limit"}
    return {j.name for j in ir.movable_joints if (a := servos.get(j.name)) is not None
            and j.type in SCALAR_JOINT_TYPES and a.kind == "position"
            and j.name not in capped and bound(a.effort_limit, getattr(j.limits, "effort", None)) == math.inf}


def physical_speed_cap(joint):
    value = joint.limits.velocity if joint.limits is not None else None
    return value if value is not None and value != math.inf else None
