"""Contact geometry lookup and shared MuJoCo solref conversions."""

from collections.abc import Sequence

import numpy as np
from unienv_sim.components import BodyProperties as BodyPropertiesContract
from unienv_sim.components import Contact as ContactContract
from unienv_sim.state.restitution import damping_ratio, restitution_coefficient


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
    """Map restitution to a positive-format solref damping ratio.

    Only the device adapters floor small values. Warp's Torch path also
    needs a same-device tensor for the other operand to hypot.
    """
    if tiny is None:
        safe = xp.where(value == 0, 1., value)
    else:
        safe = value.clamp(min=tiny) if tensor_pi else xp.maximum(value, tiny)
    log = -xp.log(safe)
    pi = xp.full_like(log, xp.pi) if tensor_pi else xp.pi
    return xp.where(value == 0, 1., damping_ratio(log, hypot=xp.hypot, half_period_angle=pi))


def ratio_to_restitution(ratio, xp, *, tiny=None):
    """Invert the damping ratio without changing an adapter's arithmetic.

    NumPy masks the division; Torch clamps and lets exp underflow to zero.
    JAX supplies ``tiny`` for a safe denominator with static shape under JIT.
    """
    if xp is np:
        result = np.zeros_like(ratio)
        under = ratio < 1
        result[under] = restitution_coefficient(ratio[under], np.sqrt(1 - ratio[under]**2), exp=np.exp)
        return result
    if tiny is None:
        ratio = ratio.clamp(max=1.)
        return restitution_coefficient(ratio, (1 - ratio.square()).sqrt(), exp=xp.exp)
    denom = xp.sqrt(xp.maximum(1 - ratio * ratio, tiny))
    return xp.where(ratio < 1, restitution_coefficient(ratio, denom, exp=xp.exp), 0.)


class FamilyContact(ContactContract):
    """Store selectors and schedule rebinding for native contact components."""

    after_reload_priorities = {-50}
    accepts_body_string = False

    def __init__(self, world, name: str, entity: str, bodies: Sequence[str] | None = None):
        self.world, self.name, self.entity = world, name, entity
        if self.accepts_body_string and isinstance(bodies, str):
            bodies = (bodies,)
        self.bodies = None if bodies is None else tuple(bodies)


class FamilyBodyProperties(BodyPropertiesContract):
    """Common constructor for adapters with different body property storage."""

    backend_label: str

    def __init__(self, world, name: str, **config):
        if config:
            raise ValueError(f"{self.backend_label}: unknown BodyProperties options {sorted(config)}")
        self.world, self.name = world, name
