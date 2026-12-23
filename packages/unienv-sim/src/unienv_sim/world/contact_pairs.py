"""Owned (not live) readback arrays, in the physics backend's native tensor type."""
from dataclasses import dataclass
from typing import Any
import warnings


@dataclass(frozen=True)
class ContactPairs:
    """Sorted canonical pairs. Only the first ``count[row]`` columns are populated."""
    count: Any
    overflow: Any
    a: Any
    b: Any
    dist: Any
    normal: Any
    normal_force: Any
    points: Any
    skipped_flex: Any
    native_overflow: Any


@dataclass(frozen=True)
class ContactPairsReading(ContactPairs):
    """Last solved substep or current collision refresh, plus optional since-clear union.

    ``solved`` distinguishes the snapshot type. Check ``valid`` for each row.
    """
    valid: Any
    union: ContactPairs | None
    union_steps: Any | None
    solver_warnings: Any
    solver_warnings_cumulative: Any
    solved: bool = True


class PairReader:
    native_budget = "newton_contact_capacity"

    def __init__(self, world, names):
        self.spec = world.scene.contact_pairs
        self._debug = world.debug
        self._pending_overflow = {}
        self.names = names
        self._warned = set()

    def read(self, clear_union: bool) -> ContactPairsReading:
        raise NotImplementedError

    def collision(self, world) -> ContactPairsReading:
        raise NotImplementedError

    def invalidate(self, rows):
        raise NotImplementedError

    def checked(self, reading):
        for field in ('overflow', 'native_overflow'):
            if field in self._warned:
                continue
            # Own the flags: callers can mutate either table or clear the union.
            flags = getattr(reading, field) | self._pending_overflow.get(field, False)
            if reading.union is not None:
                flags |= getattr(reading.union, field)
            self._pending_overflow[field] = flags
        if self._debug:
            self.flush_overflow()
        return reading

    def flush_overflow(self, rows=None):
        # Masked episode boundaries can occur every tick. Keep all pending
        # flags on device until a full boundary unless debugging.
        if rows is None or self._debug:
            self._flush_overflow(rows)

    def _flush_overflow(self, rows):
        for field, knob in (('overflow', 'contact_pairs.capacity'), ('native_overflow', self.native_budget)):
            flags = self._pending_overflow.pop(field, None)
            if flags is None:
                continue
            if rows is not None:
                self._pending_overflow[field] = flags
                selected = flags[rows]
                flags[rows] = 0
                flags = selected
            if flags.any():
                if rows is None:
                    self._warned.add(field)
                warnings.warn(f'Contact pairs {field}: increase {knob} (overflow since the last report)',
                              RuntimeWarning, stacklevel=5)
