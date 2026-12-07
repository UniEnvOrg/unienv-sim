"""Use the application's logging configuration, not Genesis's stdout console."""

import logging

import genesis as gs

from ._kernel_cache import remove_stale_kernel_cache_lock


def _route(logger):
    # Remove only Genesis's own console handler. Leave application handlers alone.
    logger.removeHandler(logger.handler)
    logging.getLogger("genesis").propagate = True


def initialize(*, seed=None, **options):
    if gs._initialized:
        _route(gs.logger)
        _seed_scene(seed)
        return
    remove_stale_kernel_cache_lock()
    original = gs.Logger

    class PythonLogger(original):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            _route(self)

        def raw(self, message):
            # Terminal cursor/progress output is not a log record.
            pass

    # Genesis constructs its logger inside init(), before emitting its first records.
    gs.Logger = PythonLogger
    try:
        gs.init(theme="raw", **options)
    finally:
        gs.Logger = original
    _seed_scene(seed)


def _seed_scene(seed):
    if seed is not None:
        # The supported rigid/contact paths do not use qd.random(); native
        # force fields and noisy probe sensors are outside this contract.
        # gs.init(seed=...) would also set Quadrants CompileConfig.random_seed,
        # splitting the kernel cache by world seed.
        gs.set_random_seed(seed)
