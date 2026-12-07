"""Scope the gs-madrona CUDA binary cache to compatible devices."""
from contextlib import contextmanager
from importlib.metadata import version
import os
from pathlib import Path
import threading

_CACHE_ENV = "MADRONA_ROOT_CACHE_DIR"
_BUILD_LOCK = threading.RLock()


def _cache_dir(props, madrona_version, cuda_version):
    root = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache")
    # Madrona compiles both the CUDA architecture and number of SMs into its
    # kernels. Its own cache checks source mtimes, not those compile flags.
    return (root / "unienv_sim" / "genesis-madrona" / f"{madrona_version}-cuda{cuda_version}"
            / f"sm_{props.major}{props.minor}-{props.multi_processor_count}sms")


@contextmanager
def madrona_kernel_cache(device):
    import fcntl

    import torch

    # Import the adapter first: gs-madrona 0.0.10 unconditionally sets
    # MADRONA_ROOT_CACHE_DIR at import. The two *_KERNEL_CACHE overrides also
    # do not work because MWCudaExecutor sets them from the root at build.
    from gs_madrona import renderer_gs  # noqa: F401

    path = _cache_dir(torch.cuda.get_device_properties(device), version("gs-madrona"), torch.version.cuda)
    path.mkdir(parents=True, exist_ok=True)
    # Serialize cold builds for the same compile target so concurrent jobs
    # reuse the first cubin rather than starting duplicate CUDA JIT work.
    with _BUILD_LOCK, (path / "build.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        prev = os.environ.get(_CACHE_ENV)
        os.environ[_CACHE_ENV] = str(path)
        try:
            yield
        finally:
            if prev is None:
                os.environ.pop(_CACHE_ENV, None)
            else:
                os.environ[_CACHE_ENV] = prev
