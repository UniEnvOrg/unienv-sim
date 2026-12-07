"""World contracts; discovery need not load the UniEnv runtime."""
from typing import TYPE_CHECKING as _TYPE_CHECKING

from .._lazy import resolve as _resolve

if _TYPE_CHECKING:
    from .capabilities import PhysicsCapabilities, RenderCapabilities, Graphics, LightingCapabilities, LightKind, DeformableKind, ParticleKind
    from .index import EntityIndex, IndexMaps
    from .sim_world import SimWorld, Role, ActuatorTargetKind
    from .renderer import Renderer, RenderRequests, RenderOutputs
    from .pipeline import RenderPipeline
    from .make import make_world, make_env

_exports = {
    name: f"{module}:{name}"
    for module, names in {
        ".capabilities": "PhysicsCapabilities RenderCapabilities Graphics LightingCapabilities LightKind DeformableKind ParticleKind",
        ".index": "EntityIndex IndexMaps",
        ".sim_world": "SimWorld Role ActuatorTargetKind",
        ".renderer": "Renderer RenderRequests RenderOutputs",
        ".pipeline": "RenderPipeline",
        ".make": "make_world make_env",
    }.items()
    for name in names.split()
}
__all__ = tuple(_exports)


def __getattr__(name):
    return _resolve(globals(), _exports, name)


def __dir__():
    return sorted(set(globals()) | _exports.keys())
