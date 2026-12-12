"""Resource budget for SimReady articulated-source intake (not runtime parity)."""

MAX_SOURCE_RIGID_BODIES = 128


def body_budget_issue(count: int) -> str | None:
    """Report an oversized source before inspecting joints or fitting colliders."""
    if count > MAX_SOURCE_RIGID_BODIES:
        return f"{count} bodies exceeds intake limit of {MAX_SOURCE_RIGID_BODIES}"
    return None
