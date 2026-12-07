"""Configure the MJX runtime before importing JAX, not during plugin discovery."""

import logging
import os
import sys


_log = logging.getLogger(__name__)
_preallocate = "XLA_PYTHON_CLIENT_PREALLOCATE"

if "jax" in sys.modules:
    # We can't know when the application initialized its client. Do not
    # mutate the environment after JAX is loaded (even if still CPU-only).
    if os.environ.get(_preallocate) not in {"false", "False", "0"} and os.environ.get(
        "XLA_PYTHON_CLIENT_ALLOCATOR", "default"
    ).lower() in {"default", "bfc"}:
        _log.warning("MJX found JAX already imported with GPU memory preallocation enabled or left at its default; "
                     "set XLA_PYTHON_CLIENT_PREALLOCATE=false before importing JAX to disable it.")
elif not (any(key.startswith("XLA_PYTHON_CLIENT_") for key in os.environ) or "XLA_CLIENT_MEM_FRACTION" in os.environ):
    os.environ[_preallocate] = "false"
    _log.debug("MJX defaulted XLA_PYTHON_CLIENT_PREALLOCATE=false before importing JAX.")

# Runtime modules import through here so the policy runs before the first JAX load.
import jax as jax  # noqa: E402
import jax.numpy as jnp  # noqa: E402
