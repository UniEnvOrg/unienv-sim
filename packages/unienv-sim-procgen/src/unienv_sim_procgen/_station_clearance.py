"""Signed distances over sampled tracks. Broad phase only culls provably distant pairs."""

from dataclasses import dataclass

import mujoco as mj
import numpy as np
from scipy.spatial.distance import cdist


@dataclass(frozen=True)
class Gap:
    value: float
    sample: int
    a: int
    b: int


class Track:
    """One moving arm against a stationary scene. Store FK once per track."""

    def __init__(self, model, i, path, *, check_self=False):
        self.model = model
        self.group = model.arms[i] + model.tools[i]
        self.path = path
        self.pos = np.empty((len(path), len(self.group), 3))
        self.mat = np.empty((*self.pos.shape[:2], 9))
        self.contacts = []
        moving = set(self.group)
        for t, q in enumerate(path):
            model.put(i, q)
            self.pos[t] = model.d.geom_xpos[self.group]
            self.mat[t] = model.d.geom_xmat[self.group]
            if check_self:
                mj.mj_collision(model.m, model.d)
                for c in model.d.contact:
                    if c.geom1 in moving and c.geom2 in moving and not (
                        c.geom1 in model.tools[i] and c.geom2 in model.tools[i]
                    ):
                        self.contacts.append(Gap(c.dist, t, c.geom1, c.geom2))

    def closest(self, moving, fixed, cap=3., *, samples=None):
        """Return minimum signed gap; optionally accumulate minima at each sample."""
        model = self.model
        m, d = model.m, model.d
        if not moving or not fixed:
            return Gap(cap, -1, -1, -1)
        cols = [self.group.index(g) for g in moving]
        pos = self.pos[:, cols].reshape(-1, 3)
        # Lower bound: separated bounding spheres. The worktop, rail and free
        # volume are long; for boxes also use the exact point-to-OBB distance.
        lower = cdist(pos, d.geom_xpos[fixed]) - m.geom_rbound[fixed]
        for j, g in enumerate(fixed):
            if m.geom_type[g] == mj.mjtGeom.mjGEOM_BOX:
                delta = (pos - d.geom_xpos[g]) @ d.geom_xmat[g].reshape(3, 3)
                outside = np.maximum(np.abs(delta) - m.geom_size[g], 0.)
                lower[:, j] = np.linalg.norm(outside, axis=1)
        lower = lower.reshape(len(self.path), len(moving), -1)
        lower -= m.geom_rbound[moving, None]
        best = Gap(cap, -1, -1, -1)
        if samples is None and cap > .05:
            # An exact query for a promising pair usually tightens the bound
            # considerably before materializing any candidate indices.
            t, a, b = np.unravel_index(lower.argmin(), lower.shape)
            if lower[t, a, b] < cap:
                best = self._query(t, cols[a], fixed[b], best)
        for t, a, b in zip(*np.nonzero(lower < max(0., best.value))):
            bound = best if samples is None else Gap(samples[t], -1, -1, -1)
            if lower[t, a, b] < max(0., bound.value):
                gap = self._query(t, cols[a], fixed[b], bound)
                if samples is not None:
                    samples[t] = gap.value
                if gap.value < best.value:
                    best = gap
        return best

    def _query(self, t, col, b, best):
        # mj_geomDistance reads the two world transforms from MjData. The
        # other side is static; restore moving transforms from the FK trace.
        a = self.group[col]
        self.model.d.geom_xpos[a] = self.pos[t, col]
        self.model.d.geom_xmat[a] = self.mat[t, col]
        value = self.model.gap(a, b, max(best.value, .00001))
        return Gap(value, t, a, b) if value < best.value else best
