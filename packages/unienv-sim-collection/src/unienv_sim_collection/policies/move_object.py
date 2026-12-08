"""Move a grasped object without re-solving its grasp transform each step."""

from .goto import goto
from .program import Carry, PoseTarget, World


def move_object(goal, obj, *, name="move_object", **motion):
    """Move the TCP so the carried object reaches ``goal``. See :class:`Carry`."""
    if not isinstance(goal, (str, PoseTarget)):
        goal = World(goal)
    return goto(Carry(goal, obj), name=name, **motion)
