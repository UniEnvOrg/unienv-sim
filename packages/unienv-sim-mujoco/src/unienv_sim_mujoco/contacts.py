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
    # Equivalent to default isclose tolerances, including Torch, whose
    # isclose does not accept Python scalars as its reference argument.
    imp = ((xp.abs(solimp[..., 0] - .995) <= 9.96e-6) & (xp.abs(solimp[..., 1] - .995) <= 9.96e-6)
           & (xp.abs(solimp[..., 2] - .001) <= 2e-8))
    return (solref[..., 0] == -DIRECT_RESTITUTION_STIFFNESS) & imp & (solref[..., 1] < 0)


def warp_restitution_friction_floor(model):
    """Conservative friction floor for Warp 4.0.1's float32 Newton factorization.

    The pyramidal contact rows have diagonal weight proportional to
    ``impratio / (mu**2 * (1 + mu**2))``. At the default impratio this
    keeps some margin below the poorly conditioned region near mu=.02.
    This heuristic is not a bound on Hessian conditioning for every scene.
    """
    from .model import mj

    if model.opt.cone == mj.mjtCone.mjCONE_PYRAMIDAL and model.opt.solver == mj.mjtSolver.mjSOL_NEWTON:
        return .025 * np.sqrt(max(float(model.opt.impratio), mj.mjMINVAL))
    return 0.


WARP_CONDITIONING_REMEDIES = "select cone='elliptic', use solver='CG', or tune impratio (lowering it reduces these row weights)"


def unsafe_warp_restitution(solref, solimp, friction, floor, xp=np):
    return direct_restitution_mask(solref, solimp, xp) & (friction[..., 0] < floor)

def check_warp_restitution(unsafe, floor, backend):
    if unsafe:
        from unienv_sim.errors import SelectionError

        raise SelectionError(f"{backend}: float32 Newton conditioning with the pyramidal cone in Warp 4.0.1: "
                             f"a restitution-bearing geom has sliding friction below {floor:.4g}; "
                             f"{WARP_CONDITIONING_REMEDIES}")


def validate_warp_solref(model, backend):
    floor = warp_restitution_friction_floor(model)
    if floor:
        unsafe = unsafe_warp_restitution(model.geom_solref, model.geom_solimp, model.geom_friction, floor)
        check_warp_restitution(unsafe.any(), floor, backend)


def check_warp_state(finite, backend):
    if not finite:
        from unienv_sim.errors import UnienvSimError

        raise UnienvSimError(f"{backend}: observed non-finite physics state after a step; reset or reload the world. "
                             f"For poorly conditioned pyramidal Newton contacts, {WARP_CONDITIONING_REMEDIES}.")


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
