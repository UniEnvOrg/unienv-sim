"""Use the application's logging configuration, not Genesis's stdout console."""

import genesis as gs

from ._kernel_cache import remove_stale_kernel_cache_lock
from ._upstream import initialize_native


def initialize(*, seed=None, **options):
    initialize_native(gs, remove_stale_kernel_cache_lock, **options)
    _seed_scene(seed)


def _seed_scene(seed):
    if seed is not None:
        # The supported rigid/contact paths do not use qd.random(); native
        # force fields and noisy probe sensors are outside this contract.
        # gs.init(seed=...) would also set Quadrants CompileConfig.random_seed,
        # splitting the kernel cache by world seed.
        gs.set_random_seed(seed)
