"""Fixed-shape native state schema and validate-before-write codec for adapter plugins."""
from collections.abc import Mapping

import numpy as np
from unienv_interface.space import BinarySpace, BoxSpace, DictSpace

from ..errors import NativeStateMismatch
from ..state.fields import NATIVE


def _checkpoint_keys(tree):
    # Native model names can contain slashes (slot/choice, for example).
    # Checkpoint keys also serve as HDF5 path components; escape the escape
    # character first to keep external keys unambiguous and reversible.
    return {k.replace("%", "%25").replace("/", "%2F"): _checkpoint_keys(v) if isinstance(v, Mapping) else v
            for k, v in tree.items()}


def _decode_key(key):
    return key.replace("%2F", "/").replace("%25", "%")


class NativeCheckpoint:
    """Pack native tensors and validate their schema before writing."""

    def __init__(self, world, engine_versions, *, rung="exact", whole_batch=False):
        self.world = world
        self.backend = world.backend_name
        self.engine_versions = engine_versions
        self.rung = rung
        self._whole_batch = whole_batch

    def space(self, layout):
        xp = self.world.backend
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
                    kwargs = {"shape": array.shape, "dtype": array.dtype, "device": xp.device(array), "metadata": {"field": key}}
                    if xp.dtype_is_boolean(array.dtype):
                        children[key] = BinarySpace(xp, **kwargs)
                    else:
                        lo, hi = (-np.inf, np.inf) if xp.dtype_is_real_floating(array.dtype) else (
                            int(xp.iinfo(array.dtype).min), int(xp.iinfo(array.dtype).max))
                        children[key] = BoxSpace(xp, lo, hi, **kwargs)
            return DictSpace(xp, children)

        return DictSpace(xp, {NATIVE: group({self.backend: fields})}, metadata=metadata)

    def pack(self, payload):
        return {NATIVE: {self.backend: _checkpoint_keys(payload)}}

    def validate(self, fields, n, layout, convert, *, check_host_leaf=None):
        """Check packet metadata and optionally validate host leaves before conversion."""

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
            if hasattr(value, "shape") and tuple(value.shape) != shape:
                fail("schema", f"incompatible checkpoint shape; expected {shape}", path)
            if hasattr(value, "dtype") and _dtype_name(value.dtype) != _dtype_name(template.dtype):
                fail("schema", f"incompatible checkpoint dtype; expected {template.dtype}", path)
            if check_host_leaf is not None:
                check_host_leaf(path, value)
            try:
                arr = convert(value, template)
            except (TypeError, ValueError, RuntimeError, OverflowError) as exc:
                name = ".".join(path)
                raise NativeStateMismatch("schema", f"{name}: not a compatible native array", path=name) from exc
            if tuple(arr.shape) != shape or arr.dtype != template.dtype:
                fail("schema", f"incompatible checkpoint array; expected {shape} of {template.dtype}", path)
            return arr

        return check(fields, {NATIVE: {self.backend: _checkpoint_keys(layout)}}, ())[NATIVE][self.backend]


def _dtype_name(dtype):
    return str(dtype).removeprefix("torch.")
