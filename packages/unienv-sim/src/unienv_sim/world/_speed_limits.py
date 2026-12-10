"""Shared build refusal for adapters with no physical joint speed implementation."""
from math import inf

from ..errors import UnsupportedError
from ..scene.fallbacks import VELOCITY_LIMIT, fallback_choices
from ..scene.parity import ParityRule, ParityRules


class UnsupportedPhysicalSpeed:
    """Reject physical caps without importing or initializing a simulator."""

    def __init__(self, backend):
        self.backend = backend
        self.rule_id = f"physics.{backend}.speed.unsupported"
        self.rules = ParityRules(f"physics.{backend}", (
            ParityRule(self.rule_id, VELOCITY_LIMIT, "refused", "reject"),
        ))

    def _require_uncapped(self, scene, assets):
        choices = ", ".join(fallback_choices(scene.fallback_policy, self.backend, VELOCITY_LIMIT))
        items = []
        for entity, ir in assets:
            for joint in ir.movable_joints:
                limit = joint.limits.velocity if joint.limits is not None else None
                if limit is None or limit == inf:
                    continue
                subject = f"entity/{entity}/joint/{joint.name}"
                detail = (f"{self.backend}: {subject} requests physical joint.velocity_limit={limit} (SI); "
                          f"no native limit or implemented clamp (policy: {choices})")
                items.append(self.rules.decide(self.rule_id, subject, detail=detail,
                                               consumer=f"{self.backend}:physics", role="physics"))
        if items:
            raise UnsupportedError("; ".join(item.detail for item in items), items=items)

    def validate_scene(self, scene, assets):
        # Catch the authored requirement before source selection/transport can drop it.
        self._require_uncapped(scene, ((name, handle.canonical_ir) for name, handle in assets.items()))

    def validate_build(self, scene, assets):
        # Check the effective choice too, including hosted handles and every
        # slot choice that could become active on a later reload.
        self._require_uncapped(scene, ((name, handle.ir) for name, handle in assets.items()))
