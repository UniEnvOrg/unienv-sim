"""Public world factory and compatibility import for environment construction."""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, replace
from typing import Any, Literal

import numpy as np

from .._quality import Quality
from ..plugins._config import load_config
from ..remote.launch import HostConfig, by_backend
from ..scene.spec import SceneSpec
from ._compose import _compose
from ._composed import _ComposedWorld
from .env import make_env as make_env
from .sim_world import SimWorld


@dataclass(frozen=True)
class _HostPlacement:
    physics: HostConfig | None
    physics_render: HostConfig | None
    default_render: str | None
    requested_render: HostConfig | str | Mapping | None
    configured: Mapping

    def renderer(self, name, physics):
        if name == physics:
            return self.physics_render
        return by_backend(name, self.requested_render if name == (self.default_render or "").partition(".")[0] else None,
                          configured=self.configured)


def _resolve_host_placement(spec, render, physics_host, render_host):
    configured = load_config().get("hosting", {})
    if render is False:
        default = None
    else:
        default = render if render is not None else (spec.name if spec.render else None)
    physics = by_backend(spec.name, physics_host, configured=configured)
    fused = (by_backend(spec.name, render_host if (default or "").partition(".")[0] == spec.name else None, configured=configured)
             if spec.render else None)
    return _HostPlacement(physics, fused, default, render_host, configured)


def make_world(
    scene: SceneSpec,
    *,
    physics: str,
    render: str | Literal[False] | None = None,
    renderer: str | None = None,
    num_envs: int = 1,
    device: Any = None,
    seed: int | None = None,
    debug: bool | None = None,
    physics_host: HostConfig | str | Mapping[str, Any] | None = None,
    render_host: HostConfig | str | Mapping[str, Any] | None = None,
    render_mask: Any = None,
    options: Mapping[str, Any] | None = None,
    render_options: Mapping[str, Mapping[str, Any]] | None = None,
    fallback_policy: Mapping[str, Mapping[str, Any]] | None = None,
    visual_quality: Quality | None = None,
    collision_quality: Quality | None = None,
) -> SimWorld:
    """Open a scene for contributions without importing a simulator implementation.

    ``debug`` enables additional checks that can synchronize the device. If omitted,
    ``UNIENV_SIM_DEBUG`` enables them for ``1``, ``true`` or ``yes`` (case-insensitive).
    ``render`` is the default backend (omitted: use physics if it has a render role;
    ``False``: no default renderer).
    ``renderer`` selects a variant on that backend, e.g. ``renderer="warp"``.
    Camera outputs can select additional backends or renderer variants. The world
    freezes on ``freeze_scene()``, ``make_env`` or the first reload; validation runs then.
    ``render_options`` is keyed by backend; its ``graphics`` and ``device`` select drawing
    paths independently of the array ``device``. Use ``physics_host`` / ``render_host`` or
    ``[hosting.<backend>]`` in ``unienv_sim.toml`` to host a role remotely.
    ``visual_quality`` and ``collision_quality`` override the scene-level export presets.
    ``fallback_policy`` maps ``"*"``, a backend ID, or ``"<backend>:physics"`` to
    ordered non-native choices per capability. Native support is always preferred.
    """
    from ..plugins.registry import backends, get_backend

    if not isinstance(num_envs, (int, np.integer)) or num_envs < 1:
        raise ValueError("num_envs must be a positive integer")
    if debug is None:
        debug = SimWorld._debug_from_env()
    elif type(debug) is not bool:
        raise ValueError("debug must be a boolean or None")
    discovered = backends()
    spec = get_backend(physics, _installed=discovered)
    if not spec.physics:
        raise ValueError(f"Backend {physics!r} has no physics role")
    options = dict(options or {})
    # These are portable world options, not simulator-specific native knobs.
    for key, value in (('visual_quality', visual_quality), ('collision_quality', collision_quality)):
        if key in options:
            from_options = options.pop(key)
            if value is not None and from_options != value:
                raise ValueError(f'{key} was specified twice with different values')
            if key == 'visual_quality':
                visual_quality = from_options
            else:
                collision_quality = from_options
    if visual_quality is not None or collision_quality is not None:
        scene = replace(scene, visual_quality=scene.visual_quality if visual_quality is None else visual_quality,
                        collision_quality=scene.collision_quality if collision_quality is None else collision_quality)
    if fallback_policy is not None or scene.fallback_policy:
        scene = replace(scene, fallback_policy=scene.fallback_policy if fallback_policy is None else fallback_policy)

    # Snapshot placement before nodes pick their providers. New camera routes at
    # freeze resolve against the same configuration, even after cwd/file changes.
    if renderer is not None:
        if not isinstance(renderer, str) or not renderer or "." in renderer:
            raise ValueError("renderer must name one variant; use render to select its backend")
        if render is False:
            raise ValueError("renderer cannot select a variant with render=False")
        if render is not None and "." in render:
            raise ValueError("Select the default variant with either renderer or a qualified render, not both")
        render = f"{render or physics}.{renderer}"
    placement = _resolve_host_placement(spec, render, physics_host, render_host)

    def compose(snapshot, checks, sensor_choices, sensor_nodes, ledger):
        return _compose(snapshot, spec=spec, discovered=discovered, num_envs=num_envs, device=device, seed=seed,
                        placement=placement, render_mask=render_mask,
                        options=options, render_options=render_options, checks=checks, sensor_choices=sensor_choices,
                        sensor_nodes=sensor_nodes, ledger=ledger)

    return _ComposedWorld(scene, spec, num_envs, device, compose,
                          placement.physics is not None or placement.physics_render is not None,
                          placement.default_render, options=options, debug=debug)
