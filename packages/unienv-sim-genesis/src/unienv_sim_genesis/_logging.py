"""Initialize native logging and seed scene construction separately from Quadrants."""

import random

import genesis as gs
import numpy as np
import torch

from ._kernel_cache import remove_stale_kernel_cache_lock
from ._upstream import initialize_native


def physics_backend(device):
    if device.type != "cuda":
        return gs.cpu
    return gs.amdgpu if torch.version.hip else gs.cuda


AMD_PHYSICS_DETAIL = "AMD: experimental upstream, unverified here; rigid physics only"


def validate_physics_device(device, scene):
    if physics_backend(device) == gs.amdgpu and scene.deformables:
        from unienv_sim.errors import unsupported

        from ._asset_parity import PHYSICS_ADAPTER_RULES

        raise unsupported(PHYSICS_ADAPTER_RULES, "physics.genesis.amdgpu.nonrigid", "physics/amdgpu",
                          f"Genesis {AMD_PHYSICS_DETAIL}. Use CPU or NVIDIA CUDA for deformables or particles.",
                          consumer="genesis:physics", role="physics")


def initialize(*, backend, seed=None, **options):
    initialize_native(gs, remove_stale_kernel_cache_lock, backend=backend, **options)
    _seed_scene(seed, cuda=backend in (gs.cuda, gs.amdgpu))


def _seed_scene(seed, *, cuda):
    if seed is not None:
        # The supported rigid/contact paths do not use qd.random(); native
        # force fields and noisy probe sensors are outside this contract.
        # gs.init(seed=...) would also set Quadrants CompileConfig.random_seed,
        # splitting the kernel cache by world seed.
        if cuda:
            gs.set_random_seed(seed)
        else:
            # torch.manual_seed (also called by Genesis) queues a CUDA seed
            # even before CUDA initialization. A CPU world must not do that.
            random.seed(seed)
            np.random.seed(seed)
            torch.default_generator.manual_seed(seed)
