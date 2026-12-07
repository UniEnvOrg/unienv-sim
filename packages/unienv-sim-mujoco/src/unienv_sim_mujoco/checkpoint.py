"""Packed, opt-in native checkpoints tied to a live compiled world."""

from collections.abc import Mapping
from uuid import uuid4

import numpy as np
from unienv_sim.state.fields import NATIVE
from unienv_sim.state.arrays import to_numpy


class Checkpoint:
    def __init__(self, backend):
        self.backend = backend
        # Unlike a test of array widths, this also rejects reordered joints, recreated
        # layouts, different compiler flags and independently configured solver graphs.
        self._identity = np.frombuffer(uuid4().bytes, dtype=np.uint8)

    def pack(self, state, payload, n):
        return {**state, NATIVE: {self.backend: {
            "version": np.ones(n, np.uint8),
            "model": np.broadcast_to(self._identity, (n, len(self._identity))).copy(),
            **payload,
        }}}

    def validate(self, fields, n, layout, convert):
        """Validate recursively before any native buffer or controller is changed."""
        native = fields[NATIVE]
        if not isinstance(native, Mapping) or native.keys() != {self.backend}:
            raise ValueError(f"{self.backend}: expected a same-backend native checkpoint")
        data = native[self.backend]
        if (not isinstance(data, Mapping) or data.keys() != layout.keys() | {"model", "version"}
                or to_numpy(data["model"]).shape != (n, len(self._identity))
                or not np.all(to_numpy(data["model"]) == self._identity)
                or to_numpy(data["version"]).shape != (n,)
                or not np.all(to_numpy(data["version"]) == 1)):
            raise ValueError(f"{self.backend}: incompatible checkpoint version or compiled model")

        def check(value, template, path):
            if isinstance(template, Mapping):
                if not isinstance(value, Mapping) or value.keys() != template.keys():
                    raise ValueError(f"{self.backend}: incompatible checkpoint keys at {path}")
                return {key: check(value[key], child, f"{path}.{key}") for key, child in template.items()}
            arr = convert(value)
            shape = (n, *template.shape[1:])
            if tuple(arr.shape) != shape or arr.dtype != template.dtype:
                raise ValueError(f"{self.backend}: incompatible checkpoint array {path}; "
                                 f"expected {shape} of {template.dtype}")
            return arr

        return check({k: data[k] for k in layout}, layout, self.backend)
