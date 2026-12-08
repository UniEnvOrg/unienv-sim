"""Offline providers return object-local fingertip poses in scaled metres."""
from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Protocol

if TYPE_CHECKING:
    from unienv_sim import Asset

    from ...embodiments import GripperProfile
    from ...objects import ObjectEntry


@dataclass(frozen=True)
class GraspSet:
    position: Any  # float32 [K, 3]; TCP at the fingertip, not contact midpoint
    approach: Any  # float32 [K, 3]; pointing into the object
    opening: Any   # float32 [K, 3]; signed jaw/opening axis
    width: Any     # float32 [K]; distance between contacts
    quality: Any   # float32 [K]; higher is better


class GraspProvider(Protocol):
    key: str  # include the algorithm revision and all settings that change the result

    def candidates(self, asset: Asset, scale: float, gripper: GripperProfile, *,
                   entry: ObjectEntry | None = None) -> GraspSet:
        """Generate a deterministic, host-side set; never called from policy reset/step."""
        ...
