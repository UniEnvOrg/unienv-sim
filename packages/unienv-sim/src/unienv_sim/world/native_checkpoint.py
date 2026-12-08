"""Fixed-shape native state schema and validate-before-write codec for adapter plugins."""
from collections.abc import Mapping

import numpy as np
from unienv_interface.space import BinarySpace, BoxSpace, DictSpace

from ..state.fields import NATIVE


def _checkpoint_keys(tree):
    # Native model names can contain slashes (slot/choice, for example).
    # Checkpoint keys also serve as HDF5 path components; escape the escape
    # character first to keep external keys unambiguous and reversible.
    return {k.replace("%", "%25").replace("/", "%2F"): _checkpoint_keys(v) if isinstance(v, Mapping) else v
            for k, v in tree.items()}


def _decode_key(key):
    return key.replace("%2F", "/").replace("%25", "%")


def native_layout_signature(layout):
    """Checkpoint schema excluding its leading environment axis."""
    return {k: native_layout_signature(v) if isinstance(v, Mapping) else (tuple(v.shape[1:]), str(v.dtype))
            for k, v in layout.items()}


class NativeCheckpoint:
    """Pack and validate native tensors without depending on the solver."""

    def __init__(self, world, digest, engine_versions, *, format_version, rung="exact", immutable_arrays=False,
                 whole_batch=False):
        self.world = world
        self.backend = world.backend_name
        self.engine_versions = engine_versions
        self.format_version = format_version
        self.rung = rung
        self.fingerprint = digest.hex()
        self._identity = world.backend.asarray(np.frombuffer(digest, dtype=np.uint8).copy(), device=world.device)
        self._version = world.backend.asarray([format_version], dtype=world.backend.uint8, device=world.device)
        self._immutable_arrays = immutable_arrays
        self._whole_batch = whole_batch
        self._full_identity = self._broadcast_identity(world.batch_size) if immutable_arrays else None

    def space(self, layout):
        xp, dev = self.world.backend, self.world.device
        fields = self._fields(layout, 1 if self._whole_batch else self.world.batch_size)
        metadata = {"backend": self.backend, "fingerprint": self.fingerprint,
                    "engine_versions": self.engine_versions, "rung": self.rung}
        if self._whole_batch:
            metadata.update(whole_batch=True, batch_size=self.world.batch_size)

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

    def _broadcast_identity(self, n):
        xp = self.world.backend
        return {"version": xp.broadcast_to(self._version, (n,)),
                "model": xp.broadcast_to(self._identity, (n, len(self._identity)))}

    def _fields(self, payload, n):
        identity = self._full_identity if n == self.world.batch_size and self._full_identity is not None else (
            self._broadcast_identity(n))
        return {**identity, **_checkpoint_keys(payload)}

    def pack(self, payload, n):
        fields = self._fields(payload, n)
        # Broadcast views can alias the codec identity (e.g. on Torch).
        # A caller must not be able to change which model the codec accepts.
        if not self._immutable_arrays:
            for key in ("version", "model"):
                fields[key] = self.world.backend.asarray(fields[key], copy=True)
        return {NATIVE: {self.backend: fields}}

    def validate(self, fields, n, layout, convert):
        """Validate recursively before any native buffer or controller is changed."""
        native = fields.get(NATIVE) if isinstance(fields, Mapping) else None
        if not isinstance(native, Mapping) or native.keys() != {self.backend}:
            raise ValueError(f"{self.backend}: expected a same-backend native checkpoint")

        def check(value, template, path):
            if isinstance(template, Mapping):
                if not isinstance(value, Mapping) or value.keys() != template.keys():
                    raise ValueError(f"{self.backend}: incompatible checkpoint keys at {path}")
                return {_decode_key(key): check(value[key], child, f"{path}.{key}") for key, child in template.items()}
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
