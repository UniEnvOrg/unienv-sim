"""Resource budget for SimReady articulated-source intake (not runtime parity)."""

MAX_SOURCE_RIGID_BODIES = 128


def body_budget_issue(count: int) -> str | None:
    """Report an oversized source before inspecting joints or fitting colliders."""
    if count > MAX_SOURCE_RIGID_BODIES:
        return f"{count} bodies exceeds intake limit of {MAX_SOURCE_RIGID_BODIES}"
    return None


def collider_piece_budget(moving_body_count: int, *, fixed_frame_allowance: int) -> int:
    """Budget one additional hull per post-contraction moving body.

    The old single-frame allowance remains available for the frame and for
    parts that need decomposition. Callers still reserve a piece per exposed
    mesh before distributing spare slots; no piece may span moving bodies.
    """
    if not 0 <= moving_body_count <= MAX_SOURCE_RIGID_BODIES:
        raise ValueError(f"moving body count must be between 0 and {MAX_SOURCE_RIGID_BODIES}")
    return fixed_frame_allowance + moving_body_count
