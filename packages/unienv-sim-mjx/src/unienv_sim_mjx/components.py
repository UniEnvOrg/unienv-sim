"""Component implementations shared by the functional and stateful paths."""
import jax
import jax.numpy as jnp
import numpy as np

from unienv_interface.space import BoxSpace, DictSpace
from unienv_interface.space.space_utils.metadata_utils import metadata
from unienv_interface.world import FuncWorldNode
from unienv_sim.components import BodyProperties as BodyPropertiesContract, Contact as ContactContract
from unienv_sim_mujoco.components import _geoms

from .functional import select_rows
from .world import _put_properties, _ratio


def _part(world, entity):
    if entity in world.aliases:
        raise ValueError("mjx: use a qualified slot choice for components on a split slot")
    return world.entities[entity]


def _contact_space(world, names, dtype):
    xp, device = world.backend, world.device
    return DictSpace(xp, {"net_force": BoxSpace(xp, low=-np.inf, high=np.inf,
        shape=(world.batch_size, len(names), 3), dtype=dtype, device=device,
        metadata=metadata("contact_force", frame="world", units=["N"] * 3, body_names=list(names)))}, device=device)


class FuncContact(FuncWorldNode):
    """Pure Contact node, exposing world-frame force on canonical bodies."""

    def __init__(self, world, name, entity, bodies=None):
        self.world, self.name = world, name
        p = _part(world, entity)
        names = p.index.body_names if bodies is None else tuple(bodies)
        self.ids = np.asarray([p.index.native_body_ids[p.index.body_names.index(b)] for b in names], dtype=int)
        self.observation_space = _contact_space(world, names, world.model.qpos0.dtype)

    def initial(self, world_state, **kwargs):
        return world_state, None

    def reset(self, world_state, node_state, **kwargs):
        return world_state, None

    def get_observation(self, world_state, node_state=None):
        force = self.world._contacts(world_state.data)[:, np.maximum(self.ids, 0)]
        valid = world_state.contact_valid[:, None, None] & (self.ids >= 0)[None, :, None]
        return {"net_force": jnp.where(valid, force, jnp.nan)}


class Contact(ContactContract):
    after_reload_priorities = {-50}

    def __init__(self, world, name, entity, bodies=None):
        self.world, self.name, self.entity = world, name, entity
        self.bodies = None if bodies is None else tuple(bodies)

    def after_reload(self, *, priority=-50, mask=None):
        self.functional = FuncContact(self.world.func_world, self.name, self.entity, self.bodies)
        self.observation_space = self.functional.observation_space

    def get_observation(self, mask=None):
        state = self.world._require_state()
        if self.world._contact_cache is None or self.world._contact_cache[0] is not state:
            self.world._contact_cache = state, self.world.func_world._contacts(state.data)
        force = self.world._contact_cache[1][:, np.maximum(self.functional.ids, 0)]
        valid = state.contact_valid[:, None, None] & (self.functional.ids >= 0)[None, :, None]
        result = jnp.where(valid, force, jnp.nan)
        return {"net_force": result if mask is None else result[self.world._ids(mask)]}


def _geoms_for_property(host, bid, prop):
    ids = _geoms(host, bid)
    if not len(ids):
        raise ValueError(f"mjx: {prop} requires contact geoms on body {bid}")
    if np.isin(ids, np.r_[host.pair_geom1, host.pair_geom2]).any():
        raise ValueError(f"mjx: {prop} on explicitly paired contact geoms is unsupported")
    if prop == "restitution" and np.any(host.geom_solref[ids] <= 0):
        raise ValueError("mjx: restitution requires positive (time constant, damping ratio) solref")
    return ids


def _columns(host, bids, prop):
    if prop == "mass":
        return [("body_mass", (int(bid),)) for bid in bids]
    if prop not in {"friction", "restitution"}:
        raise ValueError(f"mjx: unknown BodyProperties property {prop!r}")
    name, comp = ("geom_friction", 0) if prop == "friction" else ("geom_solref", 1)
    return [(name, (_geoms_for_property(host, bid, prop), comp)) for bid in bids]


def property_columns(host, bids, prop, values):
    """Validate host-side component/SceneSpec writes, then expand by native column."""
    if np.any(~np.isfinite(values) | (values < 0)):
        raise ValueError(f"mjx: invalid {prop}; expected finite nonnegative values")
    if prop == "restitution" and np.any(values >= 1):
        raise ValueError("mjx: restitution must be less than 1")
    writes = []
    for i, (bid, (name, index)) in enumerate(zip(bids, _columns(host, bids, prop))):
        v = values[:, i]
        if prop == "mass":
            inertial = bid >= 0 and host.body_mass[bid] > 0
            if np.any((v > 0) != inertial):
                raise ValueError("mjx: cannot add or remove an inertial body")
            if not inertial:
                continue
        else:
            if prop == "restitution":
                log = -np.log(np.maximum(v, np.finfo(float).tiny))
                v = np.where(v == 0, 1., log / np.hypot(np.pi, log))
            v = np.broadcast_to(v[:, None], (len(v), len(index[0])))
        writes.append((name, index, v))
    return writes


class FuncBodyProperties(FuncWorldNode):
    """Pure property operations with full-batch values and masks, for one topology.

    Bind via ``FuncBodyProperties(func_world, entity, prop)``. Like other functional
    inputs, callers must respect the property domain; use BodyProperties for checked
    writes. A body with mixed geom coefficients reads as NaN for that property.
    """

    def __init__(self, world, entity, prop, *, name="body_properties"):
        self.world, self.prop, self.name = world, prop, name
        p = _part(world, entity)
        if not p.present:
            raise ValueError(f"mjx: {entity!r} is not built in the current reload")
        self.bids = p.index.native_body_ids
        self.columns = _columns(world.host_template, self.bids, prop)
        self._set = jax.jit(self._set)

    def initial(self, world_state, **kwargs):
        return world_state, None

    def reset(self, world_state, node_state, **kwargs):
        return world_state, None

    def get(self, state):
        values = []
        for bid, (name, idx) in zip(self.bids, self.columns):
            x = state.parameters[name][(slice(None), *idx)]
            if self.prop == "mass":
                values.append(x if bid >= 0 else jnp.zeros_like(x))
            else:
                if self.prop == "restitution":
                    denom = jnp.sqrt(jnp.maximum(1 - x * x, jnp.finfo(x.dtype).tiny))
                    x = jnp.where(x < 1, jnp.exp(-jnp.pi * x / denom), 0.)
                values.append(jnp.where(jnp.all(x == x[:, :1], axis=-1), x[:, 0], jnp.nan))
        return jnp.stack(values, axis=1)

    def _set(self, state, values, mask):
        writes = []
        for i, (bid, (name, idx)) in enumerate(zip(self.bids, self.columns)):
            if self.prop == "mass" and (bid < 0 or self.world.host_template.body_mass[bid] <= 0):
                continue
            value = values[:, i]
            if self.prop != "mass":
                if self.prop == "restitution":
                    value = _ratio(value)
                value = jnp.broadcast_to(value[:, None], (len(value), len(idx[0])))
            writes.append((name, idx, value))
        result = _put_properties(state, writes, mask)
        if self.prop == "mass" and writes:
            params = self.world._update_constants(result.parameters)
            if mask is not None:
                params = jax.tree.map(lambda a, b: select_rows(a, b, mask), result.parameters, params)
            result = result._replace(parameters=params)
        return result

    def set(self, state, values, mask=None):
        values = jnp.asarray(values, dtype=state.data.qpos.dtype)
        expected = (self.world.batch_size, len(self.bids))
        if values.shape != expected:
            raise ValueError(f"mjx: expected body properties of shape {expected}, got {values.shape}")
        return self._set(state, values, self.world._mask(mask))


class BodyProperties(BodyPropertiesContract):
    def __init__(self, world, name, **config):
        if config:
            raise ValueError(f"mjx: unknown BodyProperties options {sorted(config)}")
        self.world, self.name = world, name

    def get(self, entity, prop, mask=None):
        w = self.world
        func = FuncBodyProperties(w.func_world, entity, prop)
        value = func.get(w._require_state())
        if mask is not None:
            value = value[w._ids(mask)]
        if bool(jnp.any(jnp.isnan(value))):
            raise ValueError(f"mjx: {entity!r} has heterogeneous geom {prop}; no scalar body value")
        return value

    def set(self, entity, prop, values, mask=None):
        w = self.world
        p = _part(w.func_world, entity)
        if not p.present:
            raise ValueError(f"mjx: {entity!r} is not built in the current reload")
        ids = w._ids(mask)
        values = np.asarray(values, dtype=float)
        if values.shape != (len(ids), len(p.index.body_names)):
            raise ValueError("mjx: BodyProperties values must be packed (selected envs, bodies)")
        writes = property_columns(w._host, p.index.native_body_ids, prop, values)
        w._edit_parameters(writes, ids, mask)
