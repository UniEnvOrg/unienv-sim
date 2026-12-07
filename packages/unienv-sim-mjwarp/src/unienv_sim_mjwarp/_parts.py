"""Compiled address and buffer bindings owned by the Warp backend."""

from dataclasses import dataclass, field

import numpy as np
import torch
import warp as wp
from unienv_sim_mujoco.flex import Flex
from unienv_sim_mujoco.model import Part


@dataclass
class WarpPart(Part):
    qidx: slice | torch.Tensor | None = None
    vidx: slice | torch.Tensor | None = None
    bidx: slice | torch.Tensor | None = None
    virtual: bool = False
    real_bodies: torch.Tensor | None = None
    active: torch.Tensor | None = None
    drives: dict = field(default_factory=dict)
    parking: torch.Tensor | None = None
    park_q: wp.array | None = None
    park_args: tuple = ()
    park_dim: int = 0
    margin_ids: slice | torch.Tensor | None = None
    active_margin: torch.Tensor | None = None
    draw_gids: np.ndarray | None = None
    draw_unmat: torch.Tensor | None = None
    draw_mat: torch.Tensor | None = None
    geom_alpha: torch.Tensor | None = None
    mat_alpha: torch.Tensor | None = None


@dataclass
class WarpFlex(Flex):
    q_flat: slice | torch.Tensor | None = None
    v_flat: slice | torch.Tensor | None = None
    origin_gpu: torch.Tensor | None = None
