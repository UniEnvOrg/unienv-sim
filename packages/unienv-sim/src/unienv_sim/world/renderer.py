"""The render role: turns states into camera images.

A renderer takes the same ``build`` call as a physics world (a backend that plays both roles is one
object, built once), receives states through ``sync`` and renders cameras on request. A backend may
offer several renderers (``RenderCapabilities.renderers``), addressed as ``"<backend>.<renderer>"``.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any, FrozenSet, Mapping, Optional, Sequence

from ..assets.asset import Assets
from ..scene.sample import SceneSample
from ..scene.spec import SceneSpec
from ..state.fields import StateDict
from ..viz.api import DebugPrimitive
from .capabilities import RenderCapabilities
from .lighting import ResolvedLighting
from .segmentation import SegmentationTable
from .sim_world import Role

#: camera name -> output ("rgb", "depth", ...) -> which of this backend's renderers produces it
RenderRequests = Mapping[str, Mapping[str, str]]
#: camera name -> output -> array (n_selected, H, W, C) on the world's backend / device
RenderOutputs = Mapping[str, Mapping[str, Any]]


class Renderer(ABC):
    # Internal opt-in: outputs from different draws are disjoint; the
    # renderer never mutates a returned array. Lets the dense cache adopt
    # full-batch results instead of copying them just for ownership.
    _independent_render_outputs = False

    capabilities: RenderCapabilities
    roles: FrozenSet[Role]
    #: Routed variant -> (drawing API, graphics device family), selected by the composer.
    graphics_paths: Mapping[str, tuple[str, str]]
    #: Backend-local renderer configuration (never passed to the physics constructor).
    render_options: Mapping[str, Any]
    #: Core IDs for the canonical assets, available before build.
    segmentation: Optional[SegmentationTable]

    def __init__(self, *, num_envs: int, device: Any = None):
        """Construction of a separate (render-only) instance; fused instances use SimWorld's constructor."""
        self.batch_size = num_envs
        self.device = device
        self.roles = frozenset({"render"})

    def native_element(self, name):
        """Return a built local renderer contribution, not the raw scene handle."""
        try:
            return self._native_objects[name]
        except (AttributeError, KeyError):
            raise KeyError(f"No built render native element {name!r}") from None

    # Keep in sync with SimWorld.lighting until the render-role API is shared.
    def lighting(self, variant: str) -> ResolvedLighting:
        """The build-time lighting plan for a routed variant (no native API involved)."""
        return self._lighting_plans[variant]

    def update_scene(self, sample: SceneSample, mask: Any = None) -> None:
        """Apply resampled scene settings (e.g. camera poses) without rebuilding a separate renderer."""

    def update_render_lighting(self, sample: SceneSample) -> None:
        """Apply the current authored lighting draws for all rows before rendering.

        Use the variant's existing lighting plan to resolve substitutes. This
        message carries only portable arrays, not a simulator or GPU handle.
        """
        raise NotImplementedError(f"{type(self).__name__} does not support runtime lighting updates")

    @abstractmethod
    def build(self, scene: SceneSpec, sample: SceneSample, physics_assets: Assets,
              visual_assets: Assets, roles: FrozenSet[Role]) -> None:
        """Same contract as ``SimWorld.build``. Render-only: place links from the poses ``sync`` gives;
        visuals are keyed by canonical link name."""

    @abstractmethod
    def sync(self, state: StateDict, mask: Any = None) -> None:
        """Take poses (``body_pose``, computed by the core if the physics side doesn't fill it), joint
        states, deformable vertices and particle surfaces for the selected envs. A fused backend
        (also the physics world) ignores it."""

    @abstractmethod
    def render(self, requests: RenderRequests, mask: Any = None) -> RenderOutputs:
        """Render every requested camera output once, for the selected envs. Depth in metres along the
        optical axis. The pipeline requests at most one segmentation level (``seg_entity``,
        ``seg_link`` or ``seg_visual``) per camera and variant. Return int32 core IDs for
        that output, including 0 for background. The pipeline handles coarser levels/classes."""

    def render_synced(self, state: StateDict, requests: RenderRequests, *, mask: Any,
                      lighting: SceneSample | None = None, cameras: SceneSample | None = None) -> RenderOutputs:
        """Apply split-render edits and sync physics state before drawing."""
        if lighting is not None:
            self.update_render_lighting(lighting)
        if cameras is not None:
            self.update_scene(cameras)
        self.sync(state, mask=mask)
        return self.render(requests, mask=mask)

    def _parity_render_decisions(self, sample, variants):
        """Applied adapter decisions; resolved on the rendering process."""
        return [item.to_metadata() for variant in variants for item in self._lighting_plans[variant].applied(sample)]

    def output_metadata(self, camera: str, output: str, renderer: str) -> Mapping[str, Any]:
        """Optional per-output provenance, e.g. the actual graphics device."""
        return {}

    def draw_debug(self, primitives: Sequence[DebugPrimitive], mask: Any = None) -> None:
        """Replace the debug pass for the next render (an empty sequence clears it).

        Only called with ``debug_draw_separate_pass`` and a request for ``rgb_debug``.
        The call mask and the primitive masks refer to global env IDs, even on a
        split renderer; apply both. Never include these drawings in ``rgb``.
        """
        raise NotImplementedError

    def close(self) -> None:
        pass
