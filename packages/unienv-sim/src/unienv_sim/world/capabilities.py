"""Compatibility exports for capability declarations; runtime slot-mode resolution."""
from ..errors import UnsupportedError
from ..plugins.capabilities import (
    _SLOT_PRIORITY,
    DeformableKind,
    Graphics,
    LightingCapabilities,
    LightKind,
    PhysicsCapabilities,
    RenderCapabilities,
)
from ..scene.spec import SlotMode

__all__ = ('DeformableKind', 'Graphics', 'LightingCapabilities', 'LightKind', 'PhysicsCapabilities', 'RenderCapabilities', 'resolve_slot_modes')


def resolve_slot_modes(scene, caps: PhysicsCapabilities, backend: str) -> dict[str, SlotMode]:
    """Resolve the effective mode without changing the authored (editable) slot specs."""
    from .build_report import SLOT_RULES

    result = {}
    refusals = []
    default = next((mode for mode in _SLOT_PRIORITY if mode in caps.slot_modes), None)
    for slot in scene.slots:
        if slot.mode is not None and slot.mode not in _SLOT_PRIORITY:
            raise ValueError(f"Unknown slot mode {slot.mode!r} on {slot.name!r}")
        mode = slot.mode if slot.mode is not None else default
        if mode is None or mode not in caps.slot_modes:
            requested = "object slots" if mode is None else f"slot mode {mode!r}"
            message = (f"Backend {backend!r}: {requested} unsupported for {slot.name!r}; "
                       f"declared slot_modes: {sorted(caps.slot_modes)}")
            refusals.append(SLOT_RULES.decide("slot.unsupported", f"slot/{slot.name}", detail=message,
                                             subject=slot.name, consumer=f"{backend}:physics", role="physics"))
        elif slot.allow_empty and mode == "reload":
            message = f"Backend {backend!r}: slot {slot.name!r} has allow_empty=True, which requires park or native mode, not reload"
            refusals.append(SLOT_RULES.decide("slot.unsupported", f"slot/{slot.name}", detail=message,
                                             subject=slot.name, consumer=f"{backend}:physics", role="physics"))
        else:
            result[slot.name] = mode
    if refusals:
        raise UnsupportedError(refusals[0].detail, items=refusals)
    return result
