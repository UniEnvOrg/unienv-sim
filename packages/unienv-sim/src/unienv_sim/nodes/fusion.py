"""Explicit per-concrete-type node policy for hosted control intervals."""
from typing import NamedTuple


class FusionPolicy(NamedTuple):
    defer_targets: bool
    reads_state_after_step: bool


def fusion_policy(node) -> FusionPolicy:
    """Return this concrete node type's opt-in policy, not inherited guesses.

    A subclass can change lifecycle hooks, so it must declare the two
    fields in its own class. ``reads_state_after_step`` may be a property
    (for example, a delta controller). Query this function, not raw fields.
    """
    declared = vars(type(node))
    return FusionPolicy(
        "interval_fusable" in declared and bool(node.interval_fusable),
        "reads_state_after_step" in declared and bool(node.reads_state_after_step),
    )
