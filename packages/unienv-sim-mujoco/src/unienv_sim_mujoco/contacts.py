"""Contact geometry lookup and shared MuJoCo solref conversions."""

from collections.abc import Sequence

import numpy as np
from unienv_sim.components import BodyProperties as BodyPropertiesContract
from unienv_sim.components import Contact as ContactContract
from unienv_sim.state.restitution import restitution_coefficient
from unienv_sim.assets.exporters.mjcf import (
    DIRECT_RESTITUTION_IMPEDANCE, DIRECT_RESTITUTION_STIFFNESS, direct_restitution_damping,
)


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
        ratio = xp.clip(ratio, max=1.)
        return restitution_coefficient(ratio, xp.sqrt(1 - xp.square(ratio)), exp=xp.exp)
    denom = xp.sqrt(xp.maximum(1 - ratio * ratio, tiny))
    return xp.where(ratio < 1, restitution_coefficient(ratio, denom, exp=xp.exp), 0.)


def direct_restitution_mask(solref, solimp, xp=np):
    """Identify our direct format without treating arbitrary native damping as restitution."""
    portable = (solref[..., 0] == -DIRECT_RESTITUTION_STIFFNESS) | (solref[..., 0] == -100.)
    for i, value in enumerate(DIRECT_RESTITUTION_IMPEDANCE):
        portable = portable & xp.isclose(solimp[..., i], value)
    return portable & (solref[..., 1] < 0)


def _decode_direct(solref, timestep, xp):
    raw = -solref[..., 1] * timestep - 1.
    u = raw + .5 * DIRECT_RESTITUTION_STIFFNESS * timestep**2
    # Invert the 0.6 slope above e=.9. Legacy K=100 has neither correction.
    excess = u - .9
    return xp.where(solref[..., 0] == -100., raw, u + (2. / 3.) * excess * (excess > 0.))


def _write_portable_solref(solref, coefficient, timestep):
    damping = direct_restitution_damping(coefficient, timestep)
    solref[...] = (-DIRECT_RESTITUTION_STIFFNESS, damping)


def retime_portable_restitution(spec, timestep, *, export_timestep=None):
    """Upgrade portable contacts on an exported MjSpec or MjModel in place.

    Pass the actual physics substep in seconds. The source step defaults to
    the object's timestep option; supply export_timestep if already changed.
    Does not change options. Returns the number of changed geoms. Only use on
    known exports: identical native values cannot be distinguished from the
    reserved marker without the asset IR.
    """
    compiled = hasattr(spec, "geom_solref")
    source = (spec.opt if compiled else spec.option).timestep if export_timestep is None else export_timestep
    if not (np.isfinite(source) and source > 0 and np.isfinite(timestep) and timestep > 0):
        raise ValueError("source and target timesteps must be positive and finite")
    geoms = (spec.geom(i) for i in range(spec.ngeom)) if compiled else spec.geoms
    changed = 0
    for geom in geoms:
        ref = geom.solref
        if int(np.asarray(geom.priority).item()) or not direct_restitution_mask(ref, geom.solimp):
            continue
        coefficient = float(_decode_direct(ref, source, np))
        if not -1.e-5 <= coefficient <= 1.00001:  # allow MJCF text rounding
            continue
        if ref[0] == -DIRECT_RESTITUTION_STIFFNESS and source == timestep:
            continue
        _write_portable_solref(ref, np.clip(coefficient, 0., 1.), timestep)
        changed += 1
    return changed


WARP_CONDITIONING_REMEDIES = "select cone='elliptic', use solver='CG', or tune impratio (lowering it reduces these row weights)"


def uses_pyramidal_newton(model):
    from .model import mj

    return model.opt.cone == mj.mjtCone.mjCONE_PYRAMIDAL and model.opt.solver == mj.mjtSolver.mjSOL_NEWTON


def low_friction_pairs(model, floor):
    """Screen potential rigid contacts using the compiled model's public fields.

    At least one geom must be below the floor, even with geometric or minimum
    mixing. Priority still takes precedence over the scene-wide mixing rule.
    Broad phase, parked rows and subsequently edited friction are not modeled.
    """
    from .model import mj

    if model.opt.disableflags & (mj.mjtDisableBit.mjDSBL_CONTACT | mj.mjtDisableBit.mjDSBL_CONSTRAINT):
        return
    sliding = model.geom_friction[:, 0]
    priority = model.geom_priority
    excluded = set(model.exclude_signature)
    explicit = {tuple(sorted((int(a), int(b)))) for a, b in zip(model.pair_geom1, model.pair_geom2)}
    for i, (a, b) in enumerate(zip(model.pair_geom1, model.pair_geom2)):
        if model.pair_dim[i] > 1 and model.pair_friction[i, 0] < floor:
            yield int(a), int(b), float(model.pair_friction[i, 0])
    body = model.geom_bodyid
    weld = model.body_weldid[body]
    parent = model.body_weldid[model.body_parentid[weld]]
    dofs = model.body_dofnum[weld]
    group, accepts = model.geom_contype, model.geom_conaffinity
    dim = model.geom_condim
    filter_parent = not model.opt.disableflags & mj.mjtDisableBit.mjDSBL_FILTERPARENT
    low = (sliding < floor) & ((group != 0) | (accepts != 0))
    indices = np.arange(model.ngeom) if low.any() else None
    for a in np.flatnonzero(low):
        lower = (priority < priority[a]) & (dim[a] > 1)
        if model.opt.fricmix == mj.mjtFricMix.mjFRICMIX_MIN:
            mixed = np.minimum(sliding[a], sliding)
        elif model.opt.fricmix == mj.mjtFricMix.mjFRICMIX_GEOMETRIC:
            mixed = np.sqrt(max(sliding[a], 0.) * np.maximum(sliding, 0.))
        else:
            mixed = np.maximum(sliding[a], sliding)
        equal = (priority == priority[a]) & (mixed < floor) & (~low | (indices > a))
        equal &= (dim > 1) | (dim[a] > 1)
        eligible = (lower | equal) & (((group[a] & accepts) | (accepts[a] & group)) != 0)
        eligible &= (weld[a] != weld) & ((dofs[a] != 0) | (dofs != 0))
        if filter_parent and weld[a] != 0:
            eligible &= (weld == 0) | ((parent != weld[a]) & (parent[a] != weld))
        if model.geom_type[a] == mj.mjtGeom.mjGEOM_PLANE:
            eligible &= model.geom_type != mj.mjtGeom.mjGEOM_PLANE
        for b in np.flatnonzero(eligible):
            if tuple(sorted((a, b))) in explicit or (min(body[a], body[b]) << 16) + max(body[a], body[b]) in excluded:
                continue
            yield int(a), int(b), float(sliding[a] if lower[b] else mixed[b])


def warn_warp_contact_conditioning(model, backend):
    """Warn once per build; the single-box calibration is a heuristic, not a stability bound."""
    if not uses_pyramidal_newton(model):
        return
    from warnings import warn

    floor = .025 * np.sqrt(float(model.opt.impratio))
    pair = next(low_friction_pairs(model, floor), None)
    if pair is not None:
        a, b, mu = pair
        warn(f"{backend}: float32 Newton conditioning with the pyramidal cone: geoms "
             f"{model.geom(a).name or a!r} and {model.geom(b).name or b!r} mix to sliding friction {mu:g}, "
             f"below the heuristic {floor:.4g}. The solve may become non-finite; {WARP_CONDITIONING_REMEDIES}. "
             "Enable adapter debug_checks to diagnose non-finite state at observation.", RuntimeWarning, stacklevel=3)


def check_warp_state(finite, backend, *, pyramidal_newton):
    if not finite:
        from unienv_sim.errors import UnienvSimError

        message = f"{backend}: observed non-finite physics state; reset or reload the world."
        if pyramidal_newton:
            message += f" For poorly conditioned pyramidal Newton contacts, {WARP_CONDITIONING_REMEDIES}."
        raise UnienvSimError(message)


def read_restitution(solref, timestep, xp, *, tiny=None):
    """Read canonical writes and retain legacy positive-format native reads."""
    direct = solref[..., 0] <= 0
    damping = solref[..., 1]
    old = ratio_to_restitution(xp.where(direct, 1., damping), xp, tiny=tiny)
    return xp.where(direct, xp.clip(_decode_direct(solref, timestep, xp), 0., 1.), old)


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


def declare_partner_sensor(world, name, entity, bodies, partner):
    from unienv_sim.components.contracts import refuse_contact_partner
    from unienv_sim.scene import NativeElement

    channel = f"_contact_partner_{name.encode().hex()}"
    element = NativeElement(channel, f"{world.backend_name}:physics", "sensor", {
        "type": "partner_net_contact", "entity": entity, "bodies": bodies, "partner": partner,
    })
    if element not in world.scene.native_elements:
        if world.scene_frozen:
            refuse_contact_partner(world.backend_name, name, "declare Contact partner before freezing the scene")
        world.scene.add_native_element(element, owner=name)
    return channel


class FamilyContact(ContactContract):
    """Store selectors and schedule rebinding for native contact components."""

    after_reload_priorities = {-50}
    accepts_body_string = False

    def __init__(self, world, name: str, entity: str, bodies: Sequence[str] | None = None, *, partner=None):
        super().__init__(world, name, entity, bodies, partner=partner)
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
