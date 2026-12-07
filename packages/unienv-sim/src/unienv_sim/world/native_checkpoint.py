"""Fixed-shape native state schema and validate-before-write codec for adapter plugins."""
from collections.abc import Mapping

import numpy as np
from unienv_interface.space import BinarySpace, BoxSpace, DictSpace

from ..state.fields import NATIVE


def native_layout_signature(layout):
    """Checkpoint schema excluding its leading environment axis."""
    return {k: native_layout_signature(v) if isinstance(v, Mapping) else (tuple(v.shape[1:]), str(v.dtype))
            for k, v in layout.items()}


class NativeCheckpoint:
    """Pack and validate native tensors without depending on the solver."""

    def __init__(self, world, digest, engine_versions, *, format_version, rung="exact"):
        self.world = world
        self.backend = world.backend_name
        self.engine_versions = engine_versions
        self.format_version = format_version
        self.rung = rung
        self.fingerprint = digest.hex()
        self._identity = world.backend.asarray(np.frombuffer(digest, dtype=np.uint8).copy(), device=world.device)
        self._version = world.backend.asarray([format_version], dtype=world.backend.uint8, device=world.device)

    def space(self, layout):
        xp, dev = self.world.backend, self.world.device
        fields = self._fields(layout, self.world.batch_size)
        metadata = {"backend": self.backend, "fingerprint": self.fingerprint,
                    "engine_versions": self.engine_versions, "rung": self.rung}

        def group(tree):
            children = {}
            for key, array in tree.items():
                if isinstance(array, Mapping):
                    children[key] = group(array)
                else:
                    kwargs = {"shape": array.shape, "dtype": array.dtype, "device": dev, "metadata": {"field": key}}
                    if xp.dtype_is_boolean(array.dtype):
                        children[key] = BinarySpace(xp, **kwargs)
                    else:
                        lo, hi = (-np.inf, np.inf) if xp.dtype_is_real_floating(array.dtype) else (
                            int(xp.iinfo(array.dtype).min), int(xp.iinfo(array.dtype).max))
                        children[key] = BoxSpace(xp, lo, hi, **kwargs)
            return DictSpace(xp, children, device=dev)

        return DictSpace(xp, {NATIVE: group({self.backend: fields})}, device=dev, metadata=metadata)

    def _fields(self, payload, n):
        xp = self.world.backend
        return {"version": xp.broadcast_to(self._version, (n,)),
                "model": xp.broadcast_to(self._identity, (n, len(self._identity))), **payload}

    def pack(self, payload, n):
        return {NATIVE: {self.backend: self._fields(payload, n)}}

    def validate(self, fields, n, layout, convert):
        """Validate recursively before any native buffer or controller is changed."""
        native = fields.get(NATIVE) if isinstance(fields, Mapping) else None
        if not isinstance(native, Mapping) or native.keys() != {self.backend}:
            raise ValueError(f"{self.backend}: expected a same-backend native checkpoint")

        def check(value, template, path):
            if isinstance(template, Mapping):
                if not isinstance(value, Mapping) or value.keys() != template.keys():
                    raise ValueError(f"{self.backend}: incompatible checkpoint keys at {path}")
                return {key: check(value[key], child, f"{path}.{key}") for key, child in template.items()}
            arr = convert(value)
            shape = (n, *template.shape[1:])
            if tuple(arr.shape) != shape or arr.dtype != template.dtype:
                raise ValueError(f"{self.backend}: incompatible checkpoint array {path}; expected {shape} of {template.dtype}")
            return arr

        xp = self.world.backend
        data = check(native[self.backend], self._fields(layout, n), self.backend)
        if not bool(xp.all(data.pop("model") == self._identity) & xp.all(data.pop("version") == self.format_version)):
            raise ValueError(f"{self.backend}: incompatible checkpoint version or compiled model")
        return data
