"""Configure the MJX runtime before importing JAX, not during plugin discovery."""

import logging
import os
import sys
from unienv_sim_mujoco._gl_default import default_gl

# All MJX runtime entry points go through here before importing the engine.
default_gl()


_log = logging.getLogger(__name__)
_preallocate = "XLA_PYTHON_CLIENT_PREALLOCATE"


def _has_initialized_gpu_client() -> bool:
    # JAX provides no public non-initializing query. Guard the public
    # `backends()` call with JAX's own read-only initialization predicate:
    # calling `backends()` unconditionally could start CUDA just to log a warning.
    try:
        from jax._src.xla_bridge import backends_are_initialized
        from jax.extend.backend import backends

        return backends_are_initialized() and any(
            client.platform in {"gpu", "cuda", "rocm"} for client in backends().values()
        )
    except Exception:
        # This warning is best-effort; changes to JAX's diagnostic API must not
        # prevent the runtime from loading or cause GPU initialization here.
        return False


if not (any(key.startswith("XLA_PYTHON_CLIENT_") for key in os.environ) or "XLA_CLIENT_MEM_FRACTION" in os.environ):
    # XLA reads the environment when it creates a GPU client, not at import.
    os.environ[_preallocate] = "false"
    if "jax" in sys.modules and _has_initialized_gpu_client():
        _log.warning("MJX defaulted XLA_PYTHON_CLIENT_PREALLOCATE=false, but JAX already initialized its GPU client; "
                     "set the variable before the first JAX GPU operation to affect that client.")
    else:
        _log.debug("MJX defaulted XLA_PYTHON_CLIENT_PREALLOCATE=false for the next JAX GPU client.")

# Runtime modules import through here so the policy runs before the first JAX load.
import jax as jax  # noqa: E402
import jax.numpy as jnp  # noqa: E402
