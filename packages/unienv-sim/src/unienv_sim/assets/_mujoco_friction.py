"""Per-joint dry friction for MuJoCo-family solvers, including Newton SolverMuJoCo."""
from collections.abc import Iterable

from .ir import AssetIR, Joint

# Near-rigid stiction at rest. Preserve the slip threshold (frictionloss) and
# solreffriction: increasing constraint damping instead causes chatter at 5 ms.
HOLD_SOLIMP = (.9999, .9999, .001, .5, 2.)


def holds_friction(joint: Joint) -> bool:
    return joint.friction_hold and joint.friction > 0.


def friction_hold_options(assets: Iterable[tuple[str, AssetIR]]) -> dict:
    """Native-options entry for active overrides only, grouped by built asset key."""
    affected = {}
    for key, ir in assets:
        names = [j.name for j in ir.joints if holds_friction(j)]
        if names:
            affected[key] = names
    if not affected:
        return {}
    return {'friction_hold': {'solimpfriction': HOLD_SOLIMP, 'joints': affected}}
