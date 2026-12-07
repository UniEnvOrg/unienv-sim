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
