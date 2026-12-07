"""Isolate the host RNGs Genesis uses to seed native scene construction."""

from contextlib import contextmanager
import random

import numpy as np
import torch


def snapshot_rng(*, initialize_cuda=False):
    # A CPU scene must not initialize CUDA just to capture an unused generator.
    capture_cuda = torch.cuda.is_initialized() or initialize_cuda
    return (random.getstate(), np.random.get_state(), torch.get_rng_state(),
            torch.cuda.get_rng_state_all() if capture_cuda else ())


def _restore_rng(state):
    py_state, numpy_state, torch_state, cuda_states = state
    random.setstate(py_state)
    np.random.set_state(numpy_state)
    torch.set_rng_state(torch_state)
    if cuda_states:
        torch.cuda.set_rng_state_all(cuda_states)


@contextmanager
def preserve_rng(resume=None, *, initialize_cuda=False):
    caller = snapshot_rng(initialize_cuda=initialize_cuda)
    try:
        if resume is not None:
            _restore_rng(resume)
        yield
    finally:
        _restore_rng(caller)
