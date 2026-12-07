"""Composer inputs shared by local adapters and the host endpoint.

Plans are frozen, but their payloads keep their existing identities. In
particular, native report rows are updated in place when the handles bind.
"""
from __future__ import annotations

from collections.abc import Mapping
from contextlib import nullcontext
from dataclasses import dataclass, field, replace
from typing import TYPE_CHECKING, Any, Literal

from ..assets.asset import Assets

if TYPE_CHECKING:
    from ..assets.overrides import AssetOverrides
    from ..assets.runtime_overrides import OverrideBinding
    from ..scene.spec import SlotMode
    from .capabilities import PhysicsCapabilities
    from .lighting import ResolvedLighting
    from .segmentation import SegmentationTable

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


@dataclass(frozen=True)
class RenderPlan:
    backend_name: str = ""
    roles: frozenset[Role] = frozenset({"render"})
    graphics_paths: Mapping[str, tuple[str, str]] = field(default_factory=dict)
    options: Mapping[str, Any] = field(default_factory=dict)
    requested_options: Mapping[str, Mapping] = field(default_factory=dict)
    backdrop_geometry: Mapping[str, Any] = field(default_factory=dict)
    lighting: Mapping[str, ResolvedLighting] = field(default_factory=dict)
    routes: Mapping[str, frozenset[tuple[str, str]]] | None = field(default_factory=dict)
    segmentation: SegmentationTable | None = None
    native: NativePlan | None = None


class _LegacyRenderField:
    """A view of the plan, with constructor defaults for unmigrated adapters."""

    def __init__(self, field):
        self.field = field

    def __set_name__(self, cls, name):
        self.name = name

    def __get__(self, obj, cls=None):
        if obj is None:
            return self
        if obj._render_plan is None:
            return getattr(obj._render_defaults, self.field)
        return getattr(obj._render_plan, self.field)

    def __set__(self, obj, value):
        if obj._render_plan is not None:
            raise AttributeError(f"{self.name} is read-only; configure a RenderPlan instead")
        # Blender and MuJoCo-family constructors still write these fields to
        # establish their direct-construction defaults. Remove on migration.
        defaults = obj._render_defaults
        if defaults is None:
            defaults = RenderPlan()
        obj._render_defaults = replace(defaults, **{self.field: value})


class RenderInputs:
    """Composer-facing render inputs for both stand-alone and fused adapters."""

    _render_plan: RenderPlan | None = None
    _render_defaults: RenderPlan | None = None
    _render_routes = _LegacyRenderField("routes")
    _lighting_plans = _LegacyRenderField("lighting")
    _requested_render_options = _LegacyRenderField("requested_options")
    _backdrop_geometry = _LegacyRenderField("backdrop_geometry")

    def _init_render_plan(self):
        self._render_plan = None
        if self._render_defaults is None:
            self._render_defaults = RenderPlan()
        self._native_bindings = ()
        self._native_status = {}

    @property
    def render_plan(self) -> RenderPlan:
        return self._render_plan if self._render_plan is not None else self._render_defaults

    @property
    def _native_plan(self):
        return self._native_bindings

    @_native_plan.setter
    def _native_plan(self, bindings):
        if self._render_plan is not None:
            raise AttributeError("_native_plan is read-only; configure a plan instead")
        self._native_bindings = bindings

    @property
    def _native_report(self):
        return self._native_status

    @_native_report.setter
    def _native_report(self, report):
        if self._render_plan is not None:
            raise AttributeError("_native_report is read-only; configure a plan instead")
        self._native_status = report

    def _set_native(self, native: NativePlan):
        self._native_bindings, self._native_status = native.bindings, native.report

    def configure(self, plan: RenderPlan) -> None:
        """Accept the resolved render inputs without building native resources."""
        self._render_plan = plan
        self.backend_name = plan.backend_name
        self.roles = plan.roles
        self.graphics_paths = plan.graphics_paths
        self.render_options = plan.options
        self.segmentation = plan.segmentation
        if plan.native is not None:
            self._set_native(plan.native)

    def native_changes(self):
        """Scope native edits made by hosted renderer nodes (default: no extra ownership)."""
        return nullcontext()

    def lighting(self, variant: str) -> ResolvedLighting:
        """The resolved lighting plan for a routed variant, before native application."""
        return self._lighting_plans[variant]

    def render_adapter_decisions(self, sample, variants):
        return [item.to_metadata() for variant in variants for item in self._lighting_plans[variant].applied(sample)]


def configure_render(renderer, **updates):
    """Complete a render plan in stages; keep the existing local duck contract."""
    if isinstance(renderer, RenderInputs):
        plan = renderer.render_plan
        if renderer._render_plan is None:
            plan = replace(plan, backend_name=getattr(renderer, "backend_name", ""),
                           roles=getattr(renderer, "roles", plan.roles),
                           graphics_paths=getattr(renderer, "graphics_paths", plan.graphics_paths))
        renderer.configure(replace(plan, **updates))
        return
    # Local subclasses are not required: only supply the fields for the stage
    # being configured, just as before the declared render plan existed.
    names = {"options": "render_options", "requested_options": "_requested_render_options",
             "backdrop_geometry": "_backdrop_geometry", "lighting": "_lighting_plans", "routes": "_render_routes"}
    for key, value in updates.items():
        if key == "native":
            renderer._native_plan, renderer._native_report = value.bindings, value.report
        else:
            setattr(renderer, names.get(key, key), value)
