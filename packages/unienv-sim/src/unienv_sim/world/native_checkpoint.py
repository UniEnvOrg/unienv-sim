"""Fixed-shape native state schema and validate-before-write codec for adapter plugins."""
from collections.abc import Mapping

import numpy as np
from unienv_interface.space import BinarySpace, BoxSpace, DictSpace

from ..errors import NativeStateMismatch
from ..state.fields import NATIVE
from ..state.slots import slot_choice_out_of_range


def _checkpoint_keys(tree):
    # Native model names can contain slashes (slot/choice, for example).
    # Checkpoint keys also serve as HDF5 path components; escape the escape
    # character first to keep external keys unambiguous and reversible.
    return {k.replace("%", "%25").replace("/", "%2F"): _checkpoint_keys(v) if isinstance(v, Mapping) else v
            for k, v in tree.items()}


def _decode_key(key):
    return key.replace("%2F", "/").replace("%25", "%")


class NativeCheckpoint:
    """Pack native tensors and validate their schema and indices before writing."""

    def __init__(self, world, engine_versions, *, rung="exact", whole_batch=False):
        self.world = world
        self.backend = world.backend_name
        self.engine_versions = engine_versions
        self.rung = rung
        self._whole_batch = whole_batch

    def space(self, layout):
        xp, dev = self.world.backend, self.world.device
        fields = _checkpoint_keys(layout)
        metadata = {"backend": self.backend, "engine_versions": self.engine_versions, "rung": self.rung}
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

    def pack(self, payload):
        return {NATIVE: {self.backend: _checkpoint_keys(payload)}}

    def validate(self, fields, n, layout, convert):
        """Reject incompatible arrays or out-of-bound indices, not physics values."""
        xp = self.world.backend
        leaves = []

        def fail(reason, detail, path):
            name = ".".join(path)
            raise NativeStateMismatch(reason, f"{name}: {detail}", path=name)

        def check(value, template, path):
            if isinstance(template, Mapping):
                if not isinstance(value, Mapping) or value.keys() != template.keys():
                    fail("schema", "incompatible checkpoint keys", path)
                return {_decode_key(key): check(value[key], child, (*path, _decode_key(key)))
                        for key, child in template.items()}
            shape = (n, *template.shape[1:])
            # Check the source dtype too: device conversion may silently narrow
            # it (e.g. JAX with x64 disabled).
            if hasattr(value, "dtype") and _dtype_name(value.dtype) != _dtype_name(template.dtype):
                fail("schema", f"incompatible checkpoint dtype; expected {template.dtype}", path)
            try:
                arr = convert(value)
            except (TypeError, ValueError, RuntimeError, OverflowError) as exc:
                name = ".".join(path)
                raise NativeStateMismatch("schema", f"{name}: not a compatible native array", path=name) from exc
            if tuple(arr.shape) != shape or arr.dtype != template.dtype:
                fail("schema", f"incompatible checkpoint array; expected {shape} of {template.dtype}", path)
            if all(arr.shape):
                leaves.append((path, arr))
            return arr

        data = check(fields, {NATIVE: {self.backend: _checkpoint_keys(layout)}}, ())[NATIVE][self.backend]
        index_checks = [(path, xp.all(valid)) for path, arr in leaves
                        if (valid := self.valid_indices(path[2:], arr, data)) is not None]
        if index_checks and not bool(xp.all(xp.stack([ok for _, ok in index_checks]))):
            for path, ok in index_checks:
                if not bool(ok):
                    fail("index", "checkpoint index out of range", path)
        return data

    def valid_indices(self, path, array, packet):
        if path[0] == "choices":
            slot = self.world.slot_specs[path[-1]]
            return ~slot_choice_out_of_range(array, len(slot.choices), allow_empty=slot.allow_empty)
        if path == ("last_solve", "contact", "geom"):
            return (array >= -1) & (array < self.world.host_model.ngeom)
        return None


def _dtype_name(dtype):
    return str(dtype).removeprefix("torch.")
