"""Typed physics refusals and authored limits, independent of USD and Torch."""
from unienv_sim.scene.alternatives import SelectionError

from ._parity import PHYSICS_RULES


NEWTON_RESTITUTION = "isaaclab-newton: the MuJoCo Warp solver does not consume rigid restitution"


def refuse(backend, rule_id, subject, message):
    item = PHYSICS_RULES.decide(rule_id, subject, detail=message,
                                consumer=f"{backend}:physics", role="physics")
    raise SelectionError(message, items=(item,))


NEWTON_SPEED_CAP = "isaaclab-newton: MuJoCo Warp does not enforce a physical joint.velocity_limit"
