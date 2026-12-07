"""Capability declarations, one per role. The composer checks a scene and its nodes against them
before importing the simulator, and the generated support matrix is built from them."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import FrozenSet, Literal, Mapping, Tuple

from ..assets.runtime_overrides import OVERRIDE_PATHS
from ..scene.spec import SlotMode

_SLOT_PRIORITY = ("native", "park", "reload")

DeformableKind = Literal["rod", "cloth", "volume"]
ParticleKind = Literal["liquid", "granular", "snow", "elastoplastic"]


@dataclass(frozen=True)
class PhysicsCapabilities:
    #: How environments run in parallel: one only, one process each, or batched in one call.
    parallel_envs: Literal["single", "processes", "batched"] = "batched"
    devices: Tuple[str, ...] = ("cuda",)
    #: The seeding the simulator itself supports for its internal randomness: "none", "global" (one seed for
    #: the whole batch) or "per_env". The core seeds it at that granularity and never emulates a finer one
    #: (no splitting batches, no one-by-one resets), so reproducibility is best effort at no performance cost.
    seeding: Literal["none", "global", "per_env"] = "global"
    #: Best-effort determinism the backend offers (tests never rely on more):
    #: "none", "per_process" (same results in one process for the same seed), "bitwise".
    deterministic: Literal["none", "per_process", "bitwise"] = "none"
    #: Supported object-slot implementations. Empty means no object slots.
    slot_modes: FrozenSet[SlotMode] = frozenset()
    #: Whether reload(mask=...) can rebuild only some environments.
    masked_reload: bool = False
    #: Whether state() fills the optional body_pose field (otherwise the core uses forward kinematics).
    body_pose_in_state: bool = False
    #: Whether collisions can be switched per environment (parking slot choices needs it or spacing).
    per_env_collision_toggle: bool = False
    loop_closures: bool = False
    tendons: bool = False
    deformables: FrozenSet[DeformableKind] = frozenset()
    particles: FrozenSet[ParticleKind] = frozenset()
    #: Runtime body-property edits may differ per environment.
    body_properties_per_env: bool = False


    #: Sampled asset fields that can differ by row and be rewritten on a mask without rebuilding.
    per_env_overrides: FrozenSet[str] = frozenset()

    def __post_init__(self):
        if unknown := self.per_env_overrides - OVERRIDE_PATHS:
            raise ValueError(f"Unknown per_env_overrides: {sorted(unknown)}")
        unknown = self.slot_modes - set(_SLOT_PRIORITY)
        if unknown:
            raise ValueError(f"Unknown slot_modes: {sorted(unknown)}")


def resolve_slot_modes(scene, caps: PhysicsCapabilities, backend: str) -> dict[str, SlotMode]:
    """Resolve the effective mode without changing the authored (editable) slot specs."""
    result = {}
    default = next((mode for mode in _SLOT_PRIORITY if mode in caps.slot_modes), None)
    for slot in scene.slots:
        if slot.mode is not None and slot.mode not in _SLOT_PRIORITY:
            raise ValueError(f"Unknown slot mode {slot.mode!r} on {slot.name!r}")
        mode = slot.mode if slot.mode is not None else default
        if mode is None or mode not in caps.slot_modes:
            requested = "object slots" if mode is None else f"slot mode {mode!r}"
            raise ValueError(f"Backend {backend!r}: {requested} unsupported for {slot.name!r}; "
                             f"declared slot_modes: {sorted(caps.slot_modes)}")
        result[slot.name] = mode
    return result


@dataclass(frozen=True)
class RenderCapabilities:
    #: Renderers this backend offers, addressed as "<backend>.<renderer>" in CameraSpec.outputs
    #: (the first is the default), e.g. ("raster", "nyx", "batch") for Genesis.
    renderers: Tuple[str, ...] = ("default",)
    outputs: FrozenSet[str] = frozenset({"rgb", "depth", "seg"})
    batched: bool = True
    pbr: Literal["none", "base_color", "scalar", "full"] = "base_color"
    env_map_lighting: bool = False
    splats: bool = False
    deformable_surfaces: bool = False
    #: Can draw debug primitives into a separate pass that never reaches "rgb".
    debug_draw_separate_pass: bool = False
    devices: Tuple[str, ...] = ("cuda",)
    #: Optional per-variant capability tables. Omitted variants inherit the backend table.
    variants: Mapping[str, RenderCapabilities] = field(default_factory=dict)
