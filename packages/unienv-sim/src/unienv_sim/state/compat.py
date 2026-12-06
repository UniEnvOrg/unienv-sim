"""State spaces and the compatibility rule between backends."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping, Optional, Sequence, Tuple

from unienv_interface.space import DictSpace

from .fields import Level, StateDict


@dataclass(frozen=True)
class Mismatch:
    """One reason a state can't be written to another backend, e.g.
    ``Mismatch("arm.joint_pos", "shape", "22 joints on A, 20 on B")``."""
    key: str
    kind: str       # "missing", "shape", "dtype", "metadata"
    detail: str


@dataclass(frozen=True)
class CompatibilityReport:
    ok: bool
    mismatches: Tuple[Mismatch, ...] = ()


def check_compatible(source: DictSpace, target: DictSpace) -> CompatibilityReport:
    """Whether a state described by ``source`` can be written to a world whose state space is ``target``.

    The rule: ignoring ``_native`` and optional fields, every key the source carries must exist in
    the target with the same shape, dtype and metadata (names, units, frame, rotation). Checked
    before anything is written; mismatches are reported key by key, never guessed.
    """
    raise NotImplementedError


def select(state: StateDict, level: Level = "L1", *, include_native: bool = False) -> StateDict:
    """The part of ``state`` at ``level`` (L0 or L1), optionally with ``_native``."""
    raise NotImplementedError


def body_poses_from_joints(ir: Any, root_pose: Any, joint_pos: Any) -> Any:
    """Forward kinematics on the asset IR: (N, B, 7) link poses in canonical body order from the root
    pose and joint positions. Used when a physics backend doesn't fill ``body_pose`` (e.g. to feed a
    separate renderer or the viewer)."""
    raise NotImplementedError
