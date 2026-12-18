"""Dense per-camera buffers and sparse NumPy publication leases."""
from weakref import ref

import numpy as np

from .segmentation import SEG_OUTPUTS


class _PublishedImage:
    """Anchor a public NumPy view without holding a strong reference to it.

    NumPy may collapse a chain of views. A distinct array-interface owner
    ensures all normal views of the public array keep this lease alive, not
    just the underlying cache allocation. Unowned raw addresses are not views.
    """

    def __init__(self, array):
        self._array = array

    @property
    def __array_interface__(self):
        return self._array.__array_interface__


_UNRENDERED = {"rgb": 0, "rgb_debug": 0, "depth": np.nan, "range": np.nan, "normals": np.nan, "position": np.nan, **dict.fromkeys(SEG_OUTPUTS, -1)}


def _owns_render_buffer(value):
    """Do not retain a view that pins other planes of a wire reply."""
    if not isinstance(value, np.ndarray) or not value.flags.c_contiguous:
        return False
    if value.flags.owndata:
        return True
    base = value.base
    # Stream framing allocates one owning uint8 array per attachment; WS
    # framing instead returns slices of one shared byte buffer.
    return isinstance(base, np.ndarray) and base.flags.owndata and base.nbytes == value.nbytes


class _DenseImageCache:
    def __init__(self):
        self._images = {}
        self._published = {}

    def clear(self):
        self._images.clear()
        self._published.clear()

    def store(self, item, rows, value, *, batch_size, xp, device, independent):
        _, key = item
        previous = cache = self._images.get(item)
        if len(rows) == batch_size:
            # Published NumPy images may later be reused in place.
            adopt = independent and _owns_render_buffer(value) and value.flags.writeable
            cache = value if adopt else xp.asarray(value, copy=True)
        elif type(value) is np.ndarray:
            if cache is None:
                cache = np.full((batch_size, *value.shape[1:]), _UNRENDERED[key], dtype=value.dtype)
            if len(rows):
                lease = self._published.get(item)
                if lease is not None and lease() is not None:
                    cache = cache.copy()
                cache[rows] = value
        else:
            if cache is None:
                fill = xp.asarray(_UNRENDERED[key], dtype=value.dtype, device=device)
                shape = (batch_size, *value.shape[1:])
                cache = xp.zeros(shape, dtype=value.dtype, device=device) + fill
            elif len(rows):
                cache = xp.asarray(cache, copy=True)
            if len(rows):
                dest = xp.asarray(rows, dtype=xp.default_index_dtype, device=device)
                cache = xp.at(cache)[dest].set(value)
        if cache is not previous:
            self._published.pop(item, None)
        self._images[item] = cache

    def publish(self, item):
        value = self._images[item]
        if type(value) is not np.ndarray:
            return value
        lease = self._published.get(item)
        owner = lease() if lease is not None else None
        if owner is None:
            owner = _PublishedImage(value)
            self._published[item] = ref(owner)
        return np.asarray(owner)
