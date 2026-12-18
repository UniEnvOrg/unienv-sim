"""State selection and compatibility between backends."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Tuple

from unienv_interface.backends import serialize_dtype
from unienv_interface.space import DictSpace

from .fields import (
    CONTROLLER,
    COUPLING_ACTIVE,
    L0_FIELDS,
    L1_FIELDS,
    NATIVE,
    OPTIONAL_FIELDS,
    Level,
    StateDict,
)
from .kinematics import body_poses_from_joints as body_poses_from_joints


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
    the target with the same shape, dtype and semantic metadata (names, units,
    frame, rotation, link and slot-choice labels, deformable rest geometry). Descriptive provenance may
    differ. If only the source carries coupling flags, the target can accept
    all-engaged packets; the writer checks the values at transfer time.
    """
    mismatches = []
    semantics = ("names", "units", "frame", "rotation", "body_names", "choices", "joint_names",
                 "joint_slices", "joint_rotation", "joint_frames", "actuator_names", "actuator_joints",
                 "actuator_kinds", "rest_geometry", "representation", "particle_kind")

    def compare(src, dst, path=()):
        for name in semantics:
            a, b = src.metadata.get(name), dst.metadata.get(name)
            if a != b:
                mismatches.append(Mismatch(".".join(path), "metadata", f"{name}: {a!r} != {b!r}"))
        if isinstance(src, DictSpace) and isinstance(dst, DictSpace):
            for key in src.keys():
                if len(path) == 1 and key == COUPLING_ACTIVE and key not in dst.keys():
                    # A fixed-coupling backend represents the default all-True state implicitly.
                    continue
                if len(path) == 1 and key == CONTROLLER and key in dst.keys():
                    # A backend can omit warm starts; when both sides have the same named
                    # controller, do not let its coordinates be silently reinterpreted.
                    a, b = src[key], dst[key]
                    if isinstance(a, DictSpace) and isinstance(b, DictSpace):
                        for node in a.keys() & b.keys():
                            compare(a[node], b[node], (*path, key, node))
                    continue
                if (not path and key == NATIVE) or (len(path) == 1 and key in OPTIONAL_FIELDS):
                    continue
                if src[key].metadata.get("optional") is True:
                    continue
                child = (*path, key)
                if key in dst.keys():
                    compare(src[key], dst[key], child)
                else:
                    mismatches.append(Mismatch(".".join(child), "missing", "not present in target"))
        else:
            key = ".".join(path)
            if src.shape != dst.shape:
                mismatches.append(Mismatch(key, "shape", f"{src.shape} != {dst.shape}"))
            # numpy, PyTorch and JAX spell equivalent dtypes differently.
            def dtype_name(space):
                return serialize_dtype(space.backend, space.dtype) or str(space.dtype)

            if dtype_name(src) != dtype_name(dst):
                mismatches.append(Mismatch(key, "dtype", f"{src.dtype} != {dst.dtype}"))

    compare(source, target)
    return CompatibilityReport(not mismatches, tuple(mismatches))


_LEVEL_FIELDS = {"L0": frozenset(L0_FIELDS), "L1": frozenset(L1_FIELDS)}


def select(state: StateDict, level: Level = "L1", *, include_native: bool = False) -> StateDict:
    """The part of ``state`` at ``level`` (L0 or L1), optionally with ``_native``.

    Returns a new mapping, sharing the selected arrays with the input.
    """
    try:
        names = _LEVEL_FIELDS[level]
    except KeyError:
        raise ValueError(f"Unknown state level {level!r}") from None
    result = {}
    for entity, fields in state.items():
        if entity == NATIVE:
            if include_native:
                result[entity] = fields
            continue
        subset = {key: value for key, value in fields.items() if key in names}
        if subset:
            result[entity] = subset
    return result
