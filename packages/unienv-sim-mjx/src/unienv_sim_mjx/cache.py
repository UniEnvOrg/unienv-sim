"""Opt-in configuration for JAX's cross-process compilation cache."""
import os
from pathlib import Path


def configure_compilation_cache(directory=None, *, min_compile_seconds=1.0):
    """Configure JAX before the first compilation; returns the resolved directory.

    A caller's JAX_COMPILATION_CACHE_DIR takes precedence over the default path.
    Use a private directory: cached executables must be trusted like local code.
    """
    from ._jax import jax  # isort: skip

    if directory is None:
        directory = os.environ.get("JAX_COMPILATION_CACHE_DIR") or (
            Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache")) / "unienv_sim" / "mjx-xla")
    path = Path(directory).expanduser().resolve()
    jax.config.update("jax_compilation_cache_dir", str(path))
    jax.config.update("jax_persistent_cache_min_compile_time_secs", min_compile_seconds)
    return path
