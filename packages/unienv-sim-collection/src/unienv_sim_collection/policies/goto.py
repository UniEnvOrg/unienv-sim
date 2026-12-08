"""Move one TCP to a world, observation, slot or computed target."""

from .program import Carry, EntryTCP, Fn, Graph, MoveTo, Obs, Slot, World


def goto(target, *, name="goto", **motion):
    """One MoveTo phase. For the lambda variant pass ``Fn(fn)``."""
    if not isinstance(target, (World, Slot, Obs, EntryTCP, Fn, Carry)):
        target = World(target)
    return Graph((MoveTo(name, target, **motion),))
