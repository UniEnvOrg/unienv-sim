"""Read-only snapshots of portable node layouts for functional adapters.

Take a fresh binding after a node's after_reload hook or when replacing a
functional world. A saved snapshot always describes the layout that created it;
it intentionally never follows a live node or a replacement simulator.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from functools import partial
from typing import Any, NamedTuple

from unienv_interface.space import BoxSpace

from ..errors import UnienvSimError
from ..state import fields as f
from ._target_rate import limit_target


class NotBoundError(UnienvSimError, RuntimeError):
    """The node's layout has not yet been initialized."""


class JointColumns(NamedTuple):
    observation: str
    state_field: str
    columns: tuple[int, ...]


@dataclass(frozen=True)
class JointStateBinding:
    fields: tuple[JointColumns, ...]


@dataclass(frozen=True)
class LinkPoseBinding:
    columns: tuple[int, ...]
    local_poses: tuple[tuple[float, ...], ...]
    frame: str


@dataclass(frozen=True)
class ActuatorTargetBinding:
    kind: str
    columns: tuple[int, ...]
    command_field: str
    reference_field: str
    _map: Any = field(repr=False, compare=False)
    rate_limited: bool = False

    def physical_target(self, action, read_state):
        """Map an action to physical targets using this snapshot and the caller's state."""
        return self._map(action, read_state)


@dataclass(frozen=True)
class _ActuatorTargetLayout:
    entity: str
    kind: str
    columns: tuple[int, ...]
    space: BoxSpace
    mapper: partial

    def snapshot(self) -> ActuatorTargetBinding:
        inputs = self.mapper.keywords.copy()
        backend, device = inputs["backend"], inputs["device"]

        def copy(value):
            return backend.asarray(value, copy=True, device=device)

        for field in ("scalar", "reference_ids", "command_ids", "act_low", "act_high", "low", "high"):
            inputs[field] = copy(inputs[field])
        space = self.space
        inputs["space"] = BoxSpace(backend, low=copy(space.low), high=copy(space.high), shape=space.shape,
                                   dtype=space.dtype, device=device)
        rate_limited = inputs.get("max_change") is not None
        if rate_limited:
            inputs["max_change"] = copy(inputs["max_change"])
        return ActuatorTargetBinding(self.kind, self.columns, inputs["command_field"], inputs["reference"],
                                     partial(self.mapper.func, **inputs), rate_limited)


def _map_action(action, read_state, *, backend, space, device, kind, mode, reference, command_field,
                normalized, scalar, reference_ids, command_ids, act_low, act_high, low, high):
    if action is None:
        if kind == "position":
            state = read_state()
            action = backend.where(scalar, state[f.JOINT_POS][:, reference_ids], state[command_field][:, command_ids])
        else:
            action = backend.zeros(space.shape, dtype=space.dtype, device=device)
    else:
        action = space.clip(action)
        if normalized:
            action = act_low + (action + 1) * 0.5 * (act_high - act_low)
        if mode == "delta":
            base = read_state().get(reference)
            if base is None:
                raise ValueError(f"Delta {kind} targets require {reference!r} in state")
            action = base[:, reference_ids] + action
    return backend.clip(action, low, high)


def _map_rate_limited_action(action, read_state, *, max_change, **inputs):
    state = read_state()
    target = _map_action(action, lambda: state, **inputs)
    previous = state[inputs["command_field"]][:, inputs["command_ids"]]
    return limit_target(inputs["backend"], target, previous, max_change)
