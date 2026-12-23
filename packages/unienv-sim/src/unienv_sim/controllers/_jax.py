"""JAX runtime policy for portable IK, without importing JAX during discovery."""

from functools import cache
import os
import sys
import warnings

from ..errors import IKCPUWarning, IKJAXPreallocationWarning

_PREALLOCATE = "XLA_PYTHON_CLIENT_PREALLOCATE"


def _initialized_gpu():
    if "jax" not in sys.modules:
        return False
    try:
        from jax._src.xla_bridge import backends_are_initialized
        from jax.extend.backend import backends

        # Avoid starting a client to diagnose an earlier initialization.
        return backends_are_initialized() and any(
            client.platform in {"gpu", "cuda", "rocm"} for client in backends().values())
    except (ImportError, AttributeError, RuntimeError):
        # Best effort when JAX does not expose the initialization probe.
        return False


@cache
def _warn_preallocated_gpu():
    warnings.warn(
        "Portable IK found an already-initialized JAX GPU client with preallocation enabled. "
        "Set XLA_PYTHON_CLIENT_PREALLOCATE=false before the first JAX GPU operation "
        "and restart the process to change that client's allocation policy.",
        IKJAXPreallocationWarning, stacklevel=3,
    )


def configure_jax_memory():
    # XLA reads this setting when creating a client. Never overwrite an explicit
    # user value; the old setting is the only indication of its allocation policy.
    previous = os.environ.get(_PREALLOCATE)
    os.environ.setdefault(_PREALLOCATE, "false")
    if (previous not in {"false", "False", "0"}
            and os.environ.get("XLA_PYTHON_CLIENT_ALLOCATOR", "default").lower() in {"default", "bfc"}
            and _initialized_gpu()):
        _warn_preallocated_gpu()


@cache
def warn_cpu_jax():
    warnings.warn(
        "PyRoki is solving batched IK on CPU JAX. For NVIDIA GPU acceleration, install "
        "'jax[cuda12]<0.12.2' (or the extra matching your CUDA version) and make a GPU visible to JAX.",
        IKCPUWarning, stacklevel=3,
    )
