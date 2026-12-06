"""Building worlds and environments from a SceneSpec."""

from __future__ import annotations

from typing import Any, Iterable, Mapping, Optional, Union

from unienv_interface.world import WorldEnv, WorldNode

from ..scene.spec import SceneSpec
from .sim_world import SimWorld


def make_world(
    scene: SceneSpec,
    *,
    physics: str,
    render: Optional[str] = None,
    num_envs: int = 1,
    device: Any = None,
    seed: Optional[int] = None,
    physics_host: Optional[str] = None,
    render_host: Optional[str] = None,
    render_mask: Any = None,
    options: Optional[Mapping[str, Any]] = None,
) -> SimWorld:
    """Build the physics world for ``scene`` on backend ``physics`` and its render pipeline.

    ``render``: the default renderer backend (``None``: the physics backend if it has a render role,
    fused). Cameras can still take outputs from other renderers through ``CameraSpec.outputs``.
    ``*_host``: a UniEnv remote address hosting that backend in another environment / machine.
    ``render_mask``: the environments separate renderers are synced and rendered for.
    Checks the scene against the backends' declared capabilities before importing any simulator.
    The world is built on the first reset (UniEnv's reload).
    """
    raise NotImplementedError


def make_env(world: SimWorld, nodes: Iterable[WorldNode], *, render_mode: Optional[str] = "auto") -> WorldEnv:
    """A UniEnv ``WorldEnv`` over ``world`` and ``nodes``, composed with ``promote_keys={"info": ["success"]}``
    so the task node's success is ``info["success"]``."""
    raise NotImplementedError
