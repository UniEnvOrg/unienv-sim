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

    def __init__(self, spec, names):
        self.spec = spec
        self.names = names
        self._warned = set()

    def read(self, clear_union: bool) -> ContactPairsReading:
        raise NotImplementedError

    def collision(self, world) -> ContactPairsReading:
        raise NotImplementedError

    def invalidate(self, rows):
        raise NotImplementedError

    def checked(self, reading):
        # Synchronizing a device flag is permitted here, never on the stepping path.
        for field, knob in (('overflow', 'contact_pairs.capacity'), ('native_overflow', self.native_budget)):
            if field not in self._warned and any(getattr(group, field).any() for group in
                                                 (reading, reading.union) if group is not None):
                self._warned.add(field)
                warnings.warn(f'Contact pairs {field}: increase {knob}', RuntimeWarning, stacklevel=4)
        return reading
