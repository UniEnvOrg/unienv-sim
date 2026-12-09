"""Torch-free drive decisions shared by USD authoring and native binding."""

from collections import Counter
import math

from unienv_sim.assets.ir import SCALAR_JOINT_TYPES


def native_tendon_drives(ir):
    """Bind a position command to its imported native fixed tendon on Newton."""
    return {i: a for i, a in enumerate(ir.actuators) if a.tendon is not None and a.kind == "position"}


def native_pid_drives(ir):
    return {i: a for i, a in enumerate(ir.actuators) if a.kind == 'pid'}


def drive_plan(ir, overrides=(), *, skip=()):
    """Use implicit drives for ordinary servo joints; keep independent limits for compound drives."""
    count = Counter(a.joint for a in ir.actuators)
    # Newton chooses gain-dependent target topology at model compile. An
    # explicit portable servo allows draws to cross zero without a rebuild.
    explicit = {draw.target for draw in overrides if draw.scope == "actuator" and draw.field in {"kp", "kd"}}
    return {a.joint: a for i, a in enumerate(ir.actuators) if i not in skip and a.joint not in explicit and count[a.joint] == 1 and a.kind != "effort"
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
