"""Runtime exceptions: capability refusals carry typed build decisions."""
from __future__ import annotations

from typing import TYPE_CHECKING, Iterable

if TYPE_CHECKING:
    from .scene.parity import FallbackItem


class UnienvSimError(Exception):
    """Base for runtime-specific errors; input validation also uses built-in exceptions."""


class PhysicsFaultError(UnienvSimError):
    """Backend faults by global lane, independent of the human-readable diagnostic."""

    def __init__(self, message: str, *, faults: dict[int, tuple[str, ...]]):
        self.faults = {int(lane): tuple(labels) for lane, labels in faults.items()}
        self.lanes = tuple(sorted(self.faults))
        self.sources: tuple[tuple[str | None, PhysicsFaultError], ...] = ()
        super().__init__(message)


class IKUnavailableError(UnienvSimError, RuntimeError):
    """The requested IK solver cannot run in this installation or placement."""


class IKCPUWarning(UserWarning):
    """Batched IK is using JAX on CPU, not GPU."""


class IKJAXPreallocationWarning(UserWarning):
    """An existing JAX GPU client may already have reserved GPU memory."""


class AssetIntegrityError(UnienvSimError):
    """An asset resolver could not verify a package's identity or contents."""


class NativeStateMismatch(UnienvSimError, ValueError):
    """A native packet has an incompatible schema, replay contract, or host index."""

    def __init__(self, reason, message, *, path=None):
        super().__init__(message)
        self.reason = reason
        self.path = path


class SelectionError(UnienvSimError, ValueError):
    """No option can be used, with the refused decisions available for reporting."""

    def __init__(self, message, *, items: Iterable[FallbackItem] = ()):
        super().__init__(message)
        self.items = tuple(items)


class UnsupportedError(SelectionError):
    """A capability or placement refusal, with at least one decision explaining it."""

    def __init__(self, message, *, items: Iterable[FallbackItem]):
        super().__init__(message, items=items)
        if not self.items:
            raise ValueError("UnsupportedError requires at least one refusal decision")


def unsupported(rules, rule, subject_id, message, **scope):
    return UnsupportedError(message, items=(rules.decide(rule, subject_id, detail=message, **scope),))
