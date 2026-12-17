"""Configure the MJX runtime before importing JAX, not during plugin discovery."""

import logging
import os
import sys

from unienv_sim_mujoco.family_spec import default_gl, require_matching_minor

from ._upstream import has_initialized_gpu_client

__all__ = ("jax", "jnp")

# All MJX runtime entry points go through here before importing the engine.
require_matching_minor("mujoco-mjx")
default_gl()


_log = logging.getLogger(__name__)
_preallocate = "XLA_PYTHON_CLIENT_PREALLOCATE"


if not (any(key.startswith("XLA_PYTHON_CLIENT_") for key in os.environ) or "XLA_CLIENT_MEM_FRACTION" in os.environ):
    # XLA reads the environment when it creates a GPU client, not at import.
    os.environ[_preallocate] = "false"
    if "jax" in sys.modules and has_initialized_gpu_client():
        _log.warning("MJX defaulted XLA_PYTHON_CLIENT_PREALLOCATE=false, but JAX already initialized its GPU client; "
                     "set the variable before the first JAX GPU operation to affect that client.")
    else:
        _log.debug("MJX defaulted XLA_PYTHON_CLIENT_PREALLOCATE=false for the next JAX GPU client.")

# Runtime modules import through here so the policy runs before the first JAX load.
import jax as jax  # noqa: E402
import jax.numpy as jnp  # noqa: E402
