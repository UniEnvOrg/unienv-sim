"""Contact geometry lookup and shared MuJoCo solref conversions."""

import numpy as np


def body_contact_geoms(model, bid: int, collision=None) -> np.ndarray:
    # Parked variants remain targets even when their current masks are zero.
    contype, affinity = (model.geom_contype, model.geom_conaffinity) if collision is None else (
        collision["geom_contype"], collision["geom_conaffinity"])
    paired = np.isin(np.arange(model.ngeom), np.r_[model.pair_geom1, model.pair_geom2])
    return np.flatnonzero((model.geom_bodyid == bid) & ((contype != 0) | (affinity != 0) | paired))


def contact_geoms(model, bid: int, prop: str, backend: str, *, collision=None, solref=None) -> np.ndarray:
    gids = body_contact_geoms(model, bid, collision)
    if not len(gids):
        raise ValueError(f"{backend}: {prop} requires contact geoms on body {bid}")
    if np.isin(gids, np.r_[model.pair_geom1, model.pair_geom2]).any():
        raise ValueError(f"{backend}: {prop} on explicitly paired contact geoms is unsupported")
    if prop == "restitution":
        values = model.geom_solref[gids] if solref is None else solref(gids)
        if np.any(values <= 0):
            raise ValueError(f"{backend}: restitution requires positive (time constant, damping ratio) solref")
    return gids


def restitution_to_ratio(value, xp, *, tiny=None, tensor_pi=False):
    """Convert positive-format solref, retaining each caller's dtype and floor."""
    if tiny is None:
        safe = xp.where(value == 0, 1., value)
    else:
        safe = value.clamp(min=tiny) if tensor_pi else xp.maximum(value, tiny)
    log = -xp.log(safe)
    pi = xp.full_like(log, xp.pi) if tensor_pi else xp.pi
    return xp.where(value == 0, 1., log / xp.hypot(pi, log))


def ratio_to_restitution(ratio, xp, *, tiny=None):
    if xp is np:
        result = np.zeros_like(ratio)
        under = ratio < 1
        result[under] = np.exp(-np.pi * ratio[under] / np.sqrt(1 - ratio[under]**2))
        return result
    if tiny is None:
        ratio = ratio.clamp(max=1.)
        return xp.exp(-xp.pi * ratio / (1 - ratio.square()).sqrt())
    denom = xp.sqrt(xp.maximum(1 - ratio * ratio, tiny))
    return xp.where(ratio < 1, xp.exp(-xp.pi * ratio / denom), 0.)
