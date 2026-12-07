"""Ranked source policy; conversion loss features are not diagnostic codes."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from ..scene.alternatives import FallbackItem, Selection
from .convert import Role
from .ir import Provenance

# Keep unknown features conservative, including plugin-defined losses. In
# particular, subdivision/omitted faces may also affect collision geometry.
_APPEARANCE = frozenset({
    "alpha_mode", "emissive_exposure", "material", "mdl_material", "mesh_colors", "texture",
    "texture_coordinates", "texture_orm_packing", "texture_resolution", "texture_transform",
    "usd_display_color", "usd_material_subsets", "usd_mesh_attributes", "usd_shader", "usd_texture",
    "visual_proxy",
})
_PHYSICS_ONLY = frozenset({
    "actuator", "actuator_control_scale", "actuator_force_range", "actuator_gains", "actuator_limits",
    "actuator_transmission", "actuator_velocity_limit", "collision", "collision_filter", "collision_geometry",
    "contact_parameter", "contact_parameters", "inertia", "joint_armature", "joint_damping", "joint_dynamics",
    "joint_effort_limit", "joint_friction", "joint_velocity_limit", "mesh_collision", "restitution",
    "tendon_actuator", "tendon_passive_force", "usd_collision_approximation", "usd_collision_group",
    "usd_drive", "usd_filtered_pair", "usd_inertia",
})


def loss_fallbacks(report, role, *, proxy=False):
    """Project losses to the consuming role, retaining unknowns as blockers."""
    for loss in report.entries:
        appearance = loss.feature in _APPEARANCE
        if (appearance and role == "physics") or (role == "render" and loss.feature in _PHYSICS_ONLY):
            continue
        if proxy and loss.feature == "visual_proxy":
            continue  # explicitly requested; not a fallback introduced by ranking
        yield FallbackItem(f"asset.{loss.feature}", loss.item, loss.action, loss.detail, not appearance)


def consumer_keys(backend, role, families, variant=None):
    families = tuple(f for f in families if f not in (backend, "*"))
    return (*((f"{backend}.{variant}",) if variant else ()),
            *((f"{backend}:{role}",) if role else ()), backend,
            *(f"{f}:{role}" for f in families if role), *families,
            *((f"*:{role}",) if role else ()), "*")


def installed_keys(backends):
    known = {"*", "*:physics", "*:render"}
    for spec in backends.values():
        if spec.render:
            known.update(f"{spec.name}.{variant}" for variant in spec.render.capabilities.renderers)
        for role in ("physics", "render"):
            if getattr(spec, role):
                for name in (spec.name, *spec.families):
                    known.update((name, f"{name}:{role}"))
    return known


@dataclass(frozen=True)
class AssetSelection:
    """A ranked asset choice, including source provenance and rejected higher options."""
    source_key: str
    role: Optional[Role]
    target: Optional[str]
    selection: Selection[Path]
    canonical: Optional[Provenance]
    source: Optional[Provenance]
    native: bool
    considered: tuple[dict, ...] = ()

    def to_metadata(self):
        from dataclasses import asdict

        return {**self.selection.to_metadata(), "consumer": self.selection.consumer, "role": self.role,
                "source_key": self.source_key, "target": self.target, "path": str(self.selection.value),
                "native": self.native, "canonical": asdict(self.canonical) if self.canonical else None,
                "source": asdict(self.source) if self.source else None,
                "fallback_items": [asdict(item) for item in self.selection.fallbacks],
                "considered": list(self.considered)}
