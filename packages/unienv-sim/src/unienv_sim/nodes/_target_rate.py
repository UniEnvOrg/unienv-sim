"""Build-time joint-speed binding and array-only command slew limiting."""
from collections.abc import Mapping
from numbers import Real

import numpy as np
from unienv_interface.backends import serialize_dtype


def bind_max_joint_speed(spec, names, dt, *, backend, dtype, device):
    """Resolve scalar or per-joint speeds to a packed per-control-step bound."""
    if spec is None:
        return None, None

    def speed(value):
        if isinstance(value, (bool, np.bool_)) or not isinstance(value, Real) or not np.isfinite(value) or value < 0:
            raise ValueError(f"max_joint_speed must be finite and nonnegative, got {value!r}")
        return float(value)

    if isinstance(spec, Mapping):
        unknown = set(spec) - set(names)
        if unknown:
            raise ValueError(f"max_joint_speed names are not controlled joints: {sorted(map(str, unknown))}")
        authored = {name: speed(value) for name, value in spec.items()}
        speeds = [authored.get(name, np.inf) for name in names]
    else:
        authored = speed(spec)
        speeds = [authored] * len(names)
    # Conversion to the command dtype must not enlarge the authored bound.
    exact = np.asarray(speeds, dtype=np.longdouble) * np.longdouble(dt)
    host_dtype = np.dtype(serialize_dtype(backend, dtype))
    with np.errstate(over="ignore", under="ignore"):
        limit = exact.astype(host_dtype)
        limit = np.where(limit > exact, np.nextafter(limit, np.zeros_like(limit)), limit)
    return backend.asarray(limit, dtype=dtype, device=device), authored


def limit_target(backend, target, previous, max_change):
    """Clip a command about the previous L1 command; no host reads or checks."""
    # Floating-point addition rounds to nearest. The adjacent representable
    # value towards the previous target is inside the bound, even if the sum
    # rounded outwards. If no representable move fits, hold the previous target.
    low = backend.nextafter(previous - max_change, previous)
    high = backend.nextafter(previous + max_change, previous)
    clipped = backend.clip(target, low, high)
    return backend.where(max_change == np.inf, target, clipped)
