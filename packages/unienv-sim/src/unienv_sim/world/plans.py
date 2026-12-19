"""Composer inputs shared by local adapters and the host endpoint.

Plans are frozen, but their payloads keep their existing identities. In
particular, native report rows are updated in place when the handles bind.
"""
from __future__ import annotations

from collections.abc import Mapping
from contextlib import nullcontext
from dataclasses import dataclass, field, replace
from types import MappingProxyType
from typing import TYPE_CHECKING, Any, Literal

from ..assets.asset import Assets

if TYPE_CHECKING:
    from ..assets.ir import Joint
    from ..assets.overrides import AssetOverrides
    from ..assets.runtime_overrides import OverrideBinding
    from ..scene.spec import SlotMode
    from .capabilities import PhysicsCapabilities
    from .lighting import ResolvedLighting
    from .segmentation import SegmentationTable

__all__ = ("Role", "NativePlan", "PhysicsPlan", "RenderPlan", "RenderInputs")

Role = Literal["physics", "render"]


@dataclass(frozen=True)
class NativePlan:
    bindings: tuple | list = ()
    report: dict[str, dict] = field(default_factory=dict)


@dataclass(frozen=True)
class PhysicsPlan:
    backend_name: str
    roles: frozenset[Role]
    capabilities: PhysicsCapabilities
    slot_modes: Mapping[str, SlotMode]
    physics_assets: Assets = field(default_factory=lambda: Assets({}, "physics"))
    visual_assets: Assets = field(default_factory=lambda: Assets({}, "render"))
    split_slots: frozenset[str] = frozenset()
    asset_overrides: Mapping[str, AssetOverrides] = field(default_factory=dict)
    override_bindings: Mapping[str, tuple[OverrideBinding, ...]] = field(default_factory=dict)
    native: NativePlan = field(default_factory=NativePlan)
    recorded_options: Mapping[str, Any] = field(default_factory=dict)
    physics_sections: Mapping = field(default_factory=dict)
    render_sections: Mapping = field(default_factory=dict)
    eef_solver_ir: str | None = None
    root_attachments: Mapping[str, Joint] = field(default_factory=dict)


@dataclass(frozen=True)
class RenderPlan:
    backend_name: str = ""
    roles: frozenset[Role] = frozenset({"render"})
    graphics_paths: Mapping[str, tuple[str, str]] = field(default_factory=dict)
    options: Mapping[str, Any] = field(default_factory=dict)
    requested_options: Mapping[str, Mapping] = field(default_factory=dict)
    backdrop_geometry: Mapping[str, Any] = field(default_factory=dict)
    lighting: Mapping[str, ResolvedLighting] = field(default_factory=dict)
    #: The composer always supplies a mapping ({} routes none). Blender direct draws accept None.
    routes: Mapping[str, frozenset[tuple[str, str]]] | None = field(default_factory=dict)
    segmentation: SegmentationTable | None = None
    native: NativePlan | None = None
    #: Logical camera -> active cubemap sides; specs/samples expand only at the renderer boundary.
    camera_faces: Mapping[str, tuple[int, ...]] = field(default_factory=dict)


def hidden_camera_assets(scene) -> frozenset[str]:
    """Visual asset keys, also available to hosted renderers from the scene alone."""
    from ..state.layout import slot_asset_key

    hidden = {obj.name for obj in scene.objects if obj.render_visibility == "hidden_from_camera"}
    hidden.update(slot_asset_key(slot.name, obj.name) for slot in scene.slots for obj in slot.choices
                  if obj.render_visibility == "hidden_from_camera")
    return frozenset(hidden)


class RenderInputs:
    """Composer-facing render inputs for both stand-alone and fused adapters."""

    #: Portable state leaves needed by a hosted split-render sync (None sends all).
    render_sync_fields: tuple[str, ...] | None = None

    def _init_render_plan(self, backend_name: str, roles: frozenset[Role]):
        self._render_plan = RenderPlan(backend_name=backend_name, roles=roles)
        self._empty_native = NativePlan()
        self._native_objects: dict[str, Any] = {}

    @property
    def render_plan(self) -> RenderPlan:
        """Current inputs. Reconfigure rather than assigning an individual field."""
        return self._render_plan

    @property
    def backend_name(self) -> str:
        return self.render_plan.backend_name

    @property
    def roles(self) -> frozenset[Role]:
        return self.render_plan.roles

    @property
    def graphics_paths(self) -> Mapping[str, tuple[str, str]]:
        return self.render_plan.graphics_paths

    @property
    def render_options(self) -> Mapping[str, Any]:
        return self.render_plan.options

    @property
    def segmentation(self) -> SegmentationTable | None:
        return self.render_plan.segmentation

    @property
    def native_inputs(self) -> NativePlan:
        """Native declarations and their report; fused adapters use the physics plan."""
        native = self.render_plan.native
        return native if native is not None else self._empty_native

    def configure(self, plan: RenderPlan) -> None:
        """Accept the resolved render inputs without building native resources."""
        self._render_plan = plan

    @property
    def native_objects(self) -> Mapping[str, Any]:
        """Read-only view of the objects bound by the current local build."""
        return MappingProxyType(self._native_objects)

    def publish_native_objects(self, objects: dict[str, Any]) -> None:
        """Replace the local build's handle table after binding native elements."""
        self._native_objects = objects

    def native_changes(self):
        """Scope native edits made by hosted renderer nodes (default: no extra ownership)."""
        return nullcontext()

    def render_cameras(self, scene):
        from ._cubemap import render_cameras

        return {c.name: c for c in render_cameras(scene.cameras, self.render_plan.camera_faces)}

    def render_sample(self, sample):
        from ._cubemap import render_sample

        return render_sample(sample, self.render_plan.camera_faces)

    def lighting(self, variant: str) -> ResolvedLighting:
        """The resolved lighting plan for a routed variant, before native application."""
        return self.render_plan.lighting[variant]

    def render_adapter_decisions(self, sample, variants):
        """Return parity rows scoped to logical ``outputs`` or to ``native_outputs``.

        Both scopes take report output IDs. The composer expands native scopes
        to the logical outputs that consume those passes on the row's renderer.
        """
        return _lighting_decisions(self, sample, variants)


def _configure_render(renderer, **updates):
    """Complete a render plan in stages; keep the existing local duck contract."""
    configure = getattr(renderer, "configure", None)
    plan = getattr(renderer, "render_plan", None)
    if callable(configure) and isinstance(plan, RenderPlan):
        configure(replace(plan, **updates))
        return
    # Non-subclassed local adapters still receive the duck-typed input fields
    # they accepted before plans were introduced. Built-in adapters use the plan.
    names = {"options": "render_options", "requested_options": "_requested_render_options",
             "backdrop_geometry": "_backdrop_geometry", "lighting": "_lighting_plans", "routes": "_render_routes"}
    for key, value in updates.items():
        if key == "native":
            renderer._native_plan, renderer._native_report = value.bindings, value.report
        else:
            setattr(renderer, names.get(key, key), value)


def _renderer_lighting(renderer):
    plan = getattr(renderer, "render_plan", None)
    return plan.lighting if isinstance(plan, RenderPlan) else renderer._lighting_plans


def _lighting_decisions(renderer, sample, variants):
    plans = _renderer_lighting(renderer)
    return [item.to_metadata() for variant in variants for item in plans[variant].applied(sample)]


def _renderer_native_report(renderer):
    native = getattr(renderer, "native_inputs", None)
    return native.report if isinstance(native, NativePlan) else getattr(renderer, "_native_report", {})
