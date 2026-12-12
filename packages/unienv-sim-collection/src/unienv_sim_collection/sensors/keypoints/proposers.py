"""Pixel proposal for initial seeding and mid-episode replacements."""
from dataclasses import dataclass
from inspect import signature
from typing import Any

import numpy as np
from unienv_sim.scene import Intrinsics
from unienv_sim.state.links import LinkCatalog


@dataclass(frozen=True)
class ProposalContext:
    """Read-only proposal inputs. Lookup and point masks are on the image device."""
    catalog: LinkCatalog
    seg_lookup: Any
    intrinsics: Intrinsics
    env_ids: np.ndarray
    points: Any


def call_proposer(proposer, depth, seg, eligible, scores, *, max_points, backend, context):
    # Detect support before calling: never retry a stateful proposer on TypeError.
    args = (depth, seg, eligible, scores)
    kwargs = {"max_points": max_points, "backend": backend}
    try:
        signature(proposer).bind(*args, **kwargs, context=context)
    except (TypeError, ValueError):
        pass  # old signature or opaque callable
    else:
        kwargs["context"] = context
    return proposer(*args, **kwargs)


class UniformPixelProposer:
    """Choose up to ``max_points`` eligible pixels per row without replacement."""

    def __call__(self, depth, seg_link, eligible, uniform, *, max_points, backend, context=None):
        n = depth.shape[0]
        scores = backend.where(eligible, uniform, -1).reshape(n, -1)
        picks = backend.argsort(scores, axis=-1, descending=True)[:, :max_points]
        device = getattr(depth, "device", None)
        rows = backend.arange(n, dtype=backend.default_index_dtype, device=device)[:, None]
        picks = backend.where(scores[rows, picks] >= 0, picks, -1)
        if picks.shape[1] < max_points:
            pad = backend.full((n, max_points - picks.shape[1]), -1, dtype=picks.dtype, device=device)
            picks = backend.concat((picks, pad), axis=1)
        return picks
