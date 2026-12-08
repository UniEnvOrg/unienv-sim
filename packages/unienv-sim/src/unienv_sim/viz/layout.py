"""Portable XY layouts for displaying a subset of a batched world."""

from collections.abc import Mapping
from math import ceil, sqrt
from operator import index

import numpy as np


def env_layout(mask, layout="grid", spacing=2., max_envs=None):
    """Map selected global environment IDs to XYZ offsets in selection order.

    ``mask`` is a one-dimensional boolean mask. Grid and row layouts are
    compact (unselected IDs take no space). An explicit layout maps global
    IDs to finite XYZ offsets in metres. ``max_envs`` caps selected rows
    before laying them out; ``None`` leaves the selection uncapped.
    """
    mask = np.asarray(mask)
    if mask.ndim != 1 or mask.dtype.kind != "b":
        raise ValueError("env_layout requires a one-dimensional boolean mask")
    if not np.isfinite(spacing) or spacing <= 0:
        raise ValueError("env_layout spacing must be finite and positive")
    if max_envs is not None:
        max_envs = index(max_envs)
        if max_envs < 1:
            raise ValueError("env_layout max_envs must be positive")
    ids = np.flatnonzero(mask)[:max_envs]
    if isinstance(layout, str):
        if layout not in {"grid", "row"}:
            raise ValueError("env_layout must be 'grid', 'row', or a mapping of env IDs to XYZ offsets")
        cols = max(1, ceil(sqrt(len(ids))) if layout == "grid" else len(ids))
        return {int(env): (spacing * (i % cols), spacing * (i // cols), 0.) for i, env in enumerate(ids)}
    if not isinstance(layout, Mapping):
        raise ValueError("Explicit env_layout requires a mapping of env IDs to XYZ offsets")
    offsets = {}
    for env in map(int, ids):
        if env not in layout:
            raise ValueError(f"Explicit env_layout has no offset for env {env}")
        xyz = np.asarray(layout[env], dtype=float)
        if xyz.shape != (3,) or not np.isfinite(xyz).all():
            raise ValueError(f"Explicit env_layout expects a finite XYZ offset for env {env}")
        offsets[env] = tuple(map(float, xyz))
    return offsets
