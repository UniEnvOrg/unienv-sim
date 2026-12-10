"""CPU MuJoCo physics eligibility checks, without importing the simulator."""
from math import inf

from unienv_sim.errors import UnsupportedError
from unienv_sim.scene.fallbacks import VELOCITY_LIMIT, fallback_choices
from unienv_sim.scene.parity import ParityRule, ParityRules


_SPEED_RULE = "physics.mujoco.speed.unsupported"
_RULES = ParityRules("physics.mujoco", (
    ParityRule(_SPEED_RULE, VELOCITY_LIMIT, "refused", "reject"),
))


def _require_uncapped(scene, assets):
    items = []
    for entity, ir in assets:
        for joint in ir.movable_joints:
            limit = joint.limits.velocity if joint.limits is not None else None
            if limit is None or limit == inf:
                continue
            choices = ", ".join(fallback_choices(scene.fallback_policy, "mujoco", VELOCITY_LIMIT))
            subject = f"entity/{entity}/joint/{joint.name}"
            detail = (f"mujoco: {subject} requests physical joint.velocity_limit={limit} (SI); "
                      f"no native limit or implemented clamp (policy: {choices})")
            items.append(_RULES.decide(_SPEED_RULE, subject, detail=detail, consumer="mujoco:physics", role="physics"))
    if items:
        raise UnsupportedError("; ".join(item.detail for item in items), items=items)


def validate_scene(scene, assets):
    # Check the authored requirement before a ranked or verbatim MJCF route
    # can drop it. A pure export can still report that transport loss.
    _require_uncapped(scene, ((name, handle.canonical_ir) for name, handle in assets.items()))


def validate_build(scene, assets):
    # Check the effective representation too, including hosted handles and
    # inactive slot choices that could be selected on a later full reload.
    _require_uncapped(scene, ((name, handle.ir) for name, handle in assets.items()))
