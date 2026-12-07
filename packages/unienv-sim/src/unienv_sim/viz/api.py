"""Opt-in, world-frame debug drawing shared by cameras, viewers and backend windows."""

from __future__ import annotations

from dataclasses import dataclass
from types import MappingProxyType
from typing import Any, Mapping, Optional, Tuple

import numpy as np
from unienv_interface.backends import get_backend_from_tensor

from ..scene.sample import _mask_ids
from ..scene.spec import Pose

Color = Tuple[float, float, float, float]


def _numpy(value):
    if isinstance(value, Pose):
        return np.asarray((*value.position, *value.quat))
    if hasattr(value, "__dlpack__") and not isinstance(value, np.ndarray):
        return get_backend_from_tensor(value).to_numpy(value)
    return np.asarray(value)


@dataclass(frozen=True, eq=False)
class DebugPrimitive:
    """A drawing snapshot. ``env_rows`` maps global env IDs to packed geometry rows."""

    kind: str
    name: Optional[str]
    persistent: bool
    color: Color
    env_rows: Mapping[int, int]
    data: Mapping[str, Any]
    batched: frozenset[str]

    def for_env(self, env_id: int) -> Optional[dict[str, Any]]:
        """Geometry and style parameters, or None when this drawing excludes the env."""
        row = self.env_rows.get(env_id)
        if row is None:
            return None
        return {key: value[row] if key in self.batched else value for key, value in self.data.items()}


class Viz:
    """Drawings are stored only while a consumer is enabled.

    Geometry can be shared by all selected envs or have a leading batch dimension
    (full batch or packed in mask order). Masks are boolean with shape ``(num_envs,)``.
    Poses are xyz+wxyz, sizes/widths are in metres, and colors are RGBA in [0, 1].
    Drawings are visible to all consumers until ``end_frame`` (transient) or ``clear``
    (including persistent drawings). ``make_env`` ends the previous frame before
    each control step; loops using a world directly end frames explicitly.
    """

    def __init__(self, num_envs: int = 1, *, camera_debug: bool = False):
        self._num_envs = num_envs
        self._camera_debug = camera_debug
        self._consumers = set()
        self._enabled = camera_debug
        self._transient = []
        self._persistent = []

    @property
    def enabled(self) -> bool:
        return self._enabled

    def subscribe(self):
        """Enable a consumer (e.g. a viewer or backend window); return its unsubscribe callback."""
        token = object()
        self._consumers.add(token)
        self._enabled = True

        def unsubscribe():
            self._consumers.discard(token)
            if not self._camera_debug and not self._consumers:
                self.clear()
                self._enabled = False

        return unsubscribe

    def primitives(self) -> tuple[DebugPrimitive, ...]:
        """Read a snapshot without consuming it; masks use global env IDs."""
        return (*self._persistent, *self._transient)

    def end_frame(self) -> None:
        """Expire transient drawings after every consumer has had a chance to read them."""
        self._transient.clear()

    def clear(self, name: Optional[str] = None) -> None:
        if not self._enabled:
            return
        if name is None:
            self._transient.clear()
            self._persistent.clear()
        else:
            self._transient[:] = [p for p in self._transient if p.name != name]
            self._persistent[:] = [p for p in self._persistent if p.name != name]

    def _add(self, kind, geometry, options, color, mask, persistent, name):
        ids = _mask_ids(None if mask is None else _numpy(mask), self._num_envs)
        if not len(ids):
            return
        color = tuple(float(c) for c in color)
        if len(color) != 4 or not all(0 <= c <= 1 for c in color):
            raise ValueError("Debug color must be RGBA in [0, 1]")
        data, batched = dict(options), set()
        for key, (value, shape) in geometry.items():
            array = _numpy(value)
            if array.ndim == len(shape) + 1:
                if len(array) == self._num_envs:
                    array = array[ids]
                elif len(array) != len(ids):
                    raise ValueError(f"Debug {key} must have one row per env or per selected env")
                batched.add(key)
            if array.ndim != len(shape) + (key in batched) or any(
                size is not None and actual != size for size, actual in zip(shape, array.shape[-len(shape):])
            ):
                raise ValueError(f"Unexpected shape {array.shape} for debug {key}; expected {shape} (optionally batched)")
            if key == "faces" and array.size and (array.dtype.kind not in "iu" or np.any(array < 0)
                                                   or np.any(array >= data["vertices"].shape[-2])):
                raise ValueError("Debug faces must contain valid integer vertex indices")
            array = np.array(array, dtype=np.int32 if key == "faces" else np.float32, copy=True)
            array.flags.writeable = False
            data[key] = array
        primitive = DebugPrimitive(kind, name, persistent, color, MappingProxyType(dict(zip(ids.tolist(), range(len(ids))))),
                                   MappingProxyType(data), frozenset(batched))
        (self._persistent if persistent else self._transient).append(primitive)

    def arrow(self, start: Any, end: Any, *, color: Color = (1, 0, 0, 1), width: float = 0.005,
              mask: Any = None, persistent: bool = False, name: Optional[str] = None) -> None:
        if self._enabled:
            self._add("arrow", {"start": (start, (3,)), "end": (end, (3,))}, {"width": float(width)},
                      color, mask, persistent, name)

    def frame(self, pose: Any, *, scale: float = 0.1, mask: Any = None, persistent: bool = False,
              name: Optional[str] = None) -> None:
        if self._enabled:
            self._add("frame", {"pose": (pose, (7,))}, {"scale": float(scale)}, (1, 1, 1, 1), mask, persistent, name)

    def points(self, positions: Any, *, color: Color = (0, 1, 0, 1), size: float = 0.005,
               mask: Any = None, persistent: bool = False, name: Optional[str] = None) -> None:
        if self._enabled:
            self._add("points", {"positions": (positions, (None, 3))}, {"size": float(size)},
                      color, mask, persistent, name)

    def lines(self, segments: Any, *, color: Color = (1, 1, 0, 1), width: float = 0.003,
              mask: Any = None, persistent: bool = False, name: Optional[str] = None) -> None:
        if self._enabled:
            self._add("lines", {"segments": (segments, (None, 2, 3))}, {"width": float(width)},
                      color, mask, persistent, name)

    def sphere(self, center: Any, radius: float, *, color: Color = (0, 0, 1, 0.5),
               mask: Any = None, persistent: bool = False, name: Optional[str] = None) -> None:
        if self._enabled:
            self._add("sphere", {"center": (center, (3,))}, {"radius": float(radius)}, color, mask, persistent, name)

    def mesh(self, vertices: Any, faces: Any, *, color: Color = (0.7, 0.7, 0.7, 1),
             mask: Any = None, persistent: bool = False, name: Optional[str] = None) -> None:
        if self._enabled:
            self._add("mesh", {"vertices": (vertices, (None, 3)), "faces": (faces, (None, 3))}, {},
                      color, mask, persistent, name)

    def text(self, position: Any, text: str, *, color: Color = (1, 1, 1, 1),
             mask: Any = None, persistent: bool = False, name: Optional[str] = None) -> None:
        if self._enabled:
            self._add("text", {"position": (position, (3,))}, {"text": str(text)}, color, mask, persistent, name)
