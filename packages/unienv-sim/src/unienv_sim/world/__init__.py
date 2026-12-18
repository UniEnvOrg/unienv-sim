"""World contracts; discovery need not load the UniEnv runtime."""
from typing import TYPE_CHECKING as _TYPE_CHECKING

from .._lazy import install as _install

if _TYPE_CHECKING:
    from .capabilities import (
        DeformableKind,
        Graphics,
        LightingCapabilities,
        LightKind,
        ParticleKind,
        PhysicsCapabilities,
        RenderCapabilities,
    )
    from .contact_pairs import ContactPairs, ContactPairsReading
    from .env import make_env
    from .index import EntityIndex, IndexMaps
    from .make import make_world
    from .pipeline import RenderPipeline
    from .renderer import Renderer, RenderOutputs, RenderRequests
    from .sim_world import ActuatorTargetKind, Role, SimWorld

_exports = {
    name: f"{module}:{name}"
    for module, names in {
        ".capabilities": "PhysicsCapabilities RenderCapabilities Graphics LightingCapabilities LightKind DeformableKind ParticleKind",
        ".contact_pairs": "ContactPairs ContactPairsReading",
        ".index": "EntityIndex IndexMaps",
        ".sim_world": "SimWorld Role ActuatorTargetKind",
        ".renderer": "Renderer RenderRequests RenderOutputs",
        ".pipeline": "RenderPipeline",
        ".make": "make_world",
        ".env": "make_env",
    }.items()
    for name in names.split()
}
__all__ = tuple(_exports)


_install(globals(), _exports)
