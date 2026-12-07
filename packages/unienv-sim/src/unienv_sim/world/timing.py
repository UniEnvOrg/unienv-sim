"""Control period subdivision shared by physics adapters."""
from math import ceil, isfinite
from typing import Literal


def physics_substep(control_period: float, target_period: float, *, rounding: Literal["nearest", "ceil"]) -> float:
    """Return an exact subdivision near (nearest, ties to even) or at most (ceil) the target period."""
    if not isfinite(control_period) or control_period <= 0:
        raise ValueError("control_period must be finite and positive")
    if not isfinite(target_period) or target_period <= 0:
        raise ValueError("target_period must be finite and positive")
    if rounding == "ceil":
        count = ceil(control_period / target_period)
    elif rounding == "nearest":
        count = round(control_period / target_period)
    else:
        raise ValueError(f"Unknown substep rounding policy: {rounding!r}")
    return control_period / max(1, count)
