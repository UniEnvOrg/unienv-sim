"""Shared host-array conversion."""

import numpy as np
from unienv_interface.backends import get_backend_from_tensor

from ..scene.spec import Pose


def to_numpy(value, *, backend=None):
    if backend is not None:
        return np.asarray(backend.to_numpy(value))
    if isinstance(value, Pose):
        return np.asarray((*value.position, *value.quat))
    if hasattr(value, "__dlpack__") and not isinstance(value, np.ndarray):
        return get_backend_from_tensor(value).to_numpy(value)
    return np.asarray(value)


def host_array(value):
    """View inputs already on the host, never download a device array."""
    device = getattr(value, "__dlpack_device__", None)
    if device is not None and device()[0] != 1:  # kDLCPU
        return None
    if device is not None or isinstance(value, (np.ndarray, np.generic, list, tuple, float, int, bool)):
        return to_numpy(value)
    return None
