"""Components: features only a backend can provide, implemented per backend (or by a third party)
against a versioned contract and tied to a declared capability. A backend without a feature has no
component for it, which shows at composition, not as a run-time NotImplementedError."""

from __future__ import annotations

from typing import Any, ClassVar, Literal

from unienv_interface.world import WorldNode

from ..world.sim_world import SimWorld


class Component(WorldNode):
    """Base of every component. ``kind`` names the contract (e.g. "Contact"), ``contract_version``
    the version it implements, ``role`` whether it belongs to the physics or the render side."""
    kind: ClassVar[str]
    contract_version: ClassVar[str]
    role: ClassVar[Literal["physics", "render"]]

    def __init__(self, world: SimWorld, name: str, **config: Any):
        raise NotImplementedError
