"""Contact geometry lookup and shared MuJoCo solref conversions."""

from collections.abc import Sequence

import numpy as np
from unienv_sim.components import BodyProperties as BodyPropertiesContract
from unienv_sim.components import Contact as ContactContract
from unienv_sim.state.restitution import restitution_coefficient
from unienv_sim.assets.exporters.mjcf import DIRECT_RESTITUTION_STIFFNESS


def body_contact_geoms(model, bid: int, collision=None) -> np.ndarray:
    # Parked variants remain targets even when their current masks are zero.
    contype, affinity = (model.geom_contype, model.geom_conaffinity) if collision is None else (
        collision["geom_contype"], collision["geom_conaffinity"])
    paired = np.isin(np.arange(model.ngeom), np.r_[model.pair_geom1, model.pair_geom2])
    return np.flatnonzero((model.geom_bodyid == bid) & ((contype != 0) | (affinity != 0) | paired))


def contact_geoms(model, bid: int, prop: str, backend: str, *, collision=None, solref=None, solimp=None) -> np.ndarray:
    gids = body_contact_geoms(model, bid, collision)
    if not len(gids):
        raise ValueError(f"{backend}: {prop} requires contact geoms on body {bid}")
    if np.isin(gids, np.r_[model.pair_geom1, model.pair_geom2]).any():
        raise ValueError(f"{backend}: {prop} on explicitly paired contact geoms is unsupported")
    if prop == "restitution":
        values = model.geom_solref[gids] if solref is None else solref(gids)
        positive = (values[..., 0] > 0) & (values[..., 1] > 0)
        imp = model.geom_solimp[gids] if solimp is None else solimp(gids)
        mapped = direct_restitution_mask(values, imp)
        if np.any(~(positive | mapped)):
            raise ValueError(f"{backend}: restitution cannot overwrite an authored direct-format solref")
    return gids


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


def direct_restitution_mask(solref, solimp, xp=np):
    """Identify our direct format without treating arbitrary native damping as restitution."""
    imp = xp.isclose(solimp[..., 0], .995) & xp.isclose(solimp[..., 1], .995) & xp.isclose(solimp[..., 2], .001)
    return (solref[..., 0] == -DIRECT_RESTITUTION_STIFFNESS) & imp & (solref[..., 1] < 0)


def unstable_warp_restitution(model, coefficient):
    """The Warp 4.0.1 pyramidal solve can go nonfinite at high e and short dt."""
    from .model import mj

    return (model.opt.cone == mj.mjtCone.mjCONE_PYRAMIDAL and model.opt.timestep <= .001
            and np.any(np.asarray(coefficient) >= .9 - 1e-7))


def validate_warp_restitution(model, coefficient, backend):
    if unstable_warp_restitution(model, coefficient):
        from unienv_sim.errors import SelectionError

        raise SelectionError(f"{backend}: portable restitution >= 0.9 at substeps <= 1 ms is unsafe "
                             "with the pyramidal cone in Warp 4.0.1; select cone='elliptic'")


def validate_warp_solref(model, solref, solimp, backend):
    if model.opt.timestep <= .001:
        direct = direct_restitution_mask(solref, solimp)
        validate_warp_restitution(model, -solref[..., 1][direct] * model.opt.timestep - 1., backend)


def read_restitution(solref, timestep, xp, *, tiny=None):
    """Read canonical writes and retain legacy positive-format native reads."""
    direct = solref[..., 0] <= 0
    damping = solref[..., 1]
    old = ratio_to_restitution(xp.where(direct, 1., damping), xp, tiny=tiny)
    return xp.where(direct, xp.maximum(-damping * timestep - 1., xp.zeros_like(damping)), old)


PARKED_PAIR_MARGIN = -1e8


def parked_pair_groups(model, parts):
    """Group explicit pairs by their parkable endpoint(s), after native binding."""
    if not model.npair:
        return ()
    owner = {int(geom): part.key for part in parts for geom in part.gids}
    groups = {}
    for i, (g1, g2) in enumerate(zip(model.pair_geom1, model.pair_geom2)):
        owners = tuple(sorted({owner[g] for g in (g1, g2) if g in owner}))
        if owners:
            groups.setdefault(owners, []).append(i)
    return tuple((keys, np.asarray(ids, dtype=np.intp)) for keys, ids in groups.items())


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
