"""The render pipeline: per camera tick, sync each renderer in use, render each once for all the
cameras and outputs that need it, composite the debug overlay (depth-tested against the scene depth),
post-process, and return the camera outputs with per-output metadata naming the renderer used."""

from __future__ import annotations

from typing import Any, Mapping, Optional, Sequence

from .renderer import Renderer, RenderOutputs
from .sim_world import SimWorld


class RenderPipeline:
    def __init__(self, world: SimWorld, renderers: Mapping[str, Renderer], *, render_mask: Any = None):
        """``renderers``: backend name -> renderer instance (the physics world itself when fused)."""
        raise NotImplementedError

    def check(self) -> None:
        """At build time: every camera output names a renderer that offers it; renderers mixed on one
        camera share its camera model and geometry (geometry only one of them has, e.g. splats, is
        flagged); "rgb_debug" uses a renderer with debug_draw_separate_pass or the overlay."""
        raise NotImplementedError

    def render(self, cameras: Sequence[str], mask: Any = None) -> RenderOutputs:
        raise NotImplementedError
