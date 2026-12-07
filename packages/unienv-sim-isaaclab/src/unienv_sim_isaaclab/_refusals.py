"""Typed physics refusals and authored limits, independent of USD and Torch."""
import math

from unienv_sim.scene.alternatives import SelectionError

from ._parity import PHYSICS_RULES


NEWTON_RESTITUTION = "isaaclab-newton: the MuJoCo Warp solver does not consume rigid restitution"


def refuse(backend, rule, subject, message):
    item = PHYSICS_RULES.decide(f"physics.isaac.{rule}.unsupported", subject, detail=message,
                                consumer=f"{backend}:physics", role="physics")
    raise SelectionError(message, items=(item,))


NEWTON_SPEED_CAP = "isaaclab-newton: MuJoCo Warp does not enforce a physical joint.velocity_limit"


def physical_speed_cap(joint):
    value = joint.limits.velocity if joint.limits is not None else None
    return value if value is not None and value != math.inf else None
