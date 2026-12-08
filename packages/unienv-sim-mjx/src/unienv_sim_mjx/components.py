"""Component implementations shared by the functional and stateful paths."""
from ._jax import jax, jnp  # isort: skip
import numpy as np
from unienv_interface.space import BoxSpace, DictSpace
from unienv_interface.space.space_utils.metadata_utils import metadata
from unienv_interface.world import FuncWorldNode
from unienv_sim.errors import UnienvSimError
from unienv_sim.components.contracts import (
    contact_partner, refuse_contact_partner, select_contact_bodies, validate_contact_endpoints,
)
from unienv_sim.assets.exporters.mjcf import (
    DIRECT_RESTITUTION_IMPEDANCE, DIRECT_RESTITUTION_STIFFNESS, direct_restitution_damping,
)
from unienv_sim_mujoco.contacts import (
    FamilyBodyProperties,
    FamilyContact,
    body_contact_geoms,
    contact_geoms,
    read_restitution,
)

from .functional import put_properties


def _part(world, entity):
    if entity in world.aliases:
        raise ValueError("mjx: use a qualified slot choice for components on a split slot")
    try:
        return world.entities[entity]
    except KeyError:
        raise ValueError(f"mjx: unknown rigid entity {entity!r}") from None


def _contact_space(world, names, dtype):
    xp, device = world.backend, world.device
    return DictSpace(xp, {"net_force": BoxSpace(xp, low=-np.inf, high=np.inf,
        shape=(world.batch_size, len(names), 3), dtype=dtype, device=device,
        metadata=metadata("contact_force", frame="world", units=["N"] * 3, body_names=list(names)))}, device=device)


def declare_contact(world, entity, bodies=None, *, partner=None):
    """Reserve Warp contact sensors before a functional rollout is compiled."""
    bodies = None if bodies is None else tuple(bodies)
    partner = contact_partner(entity, partner)
    if not getattr(world, "scene_frozen", True):
        world.bind_on_freeze(lambda backend: backend.declare_contact(entity, bodies, partner=partner))
    else:
        world.declare_contact(entity, bodies, partner=partner)


class FuncContact(FuncWorldNode):
    """Pure Contact node, exposing world-frame force on canonical bodies."""

    def __init__(self, world, name, entity, bodies=None, *, partner=None):
        self.world, self.name = world, name
        self.partner = contact_partner(entity, partner)
        if self.partner is not None:
            validate_contact_endpoints("mjx", name, world.contact_entity_kinds, entity, self.partner)
            other, links = self.partner
            q = _part(world, other)
            partner_names = select_contact_bodies(other, q.index.body_names, links)
        p = _part(world, entity)
        names = select_contact_bodies(entity, p.index.body_names, bodies)
        self.ids = np.asarray([p.index.native_body_ids[p.index.body_names.index(b)] for b in names], dtype=int)
        self.observation_space = _contact_space(world, names, world.model.qpos0.dtype)
        if not world._warp:
            self._net_contact = world._contacts
            if self.partner is not None:
                bids = [q.index.native_body_ids[q.index.body_names.index(b)] for b in partner_names]
                geoms = jax.device_put(np.isin(world.host_template.geom_bodyid, bids), world.device)
                self._net_contact = jax.jit(jax.vmap(lambda data: world._net_contact(data, geoms)))
        elif self.partner is not None:
            key = (entity, None if bodies is None else tuple(bodies), self.partner)
            if key not in world.contact_partners:
                refuse_contact_partner("mjx", name, "declare_contact(..., partner=...) before compiling MJX-Warp")
            read = world.contact_partners[key]

            def sample(data, valid, rows):
                force = read(lambda: data.sensordata, rows)
                return world.backend.where(valid[rows, None, None], force, float("nan"))

            self._read = jax.jit(sample)
            self._rows = jax.device_put(np.arange(world.batch_size, dtype=np.int32), world.device)
        else:
            missing = [bid for bid in self.ids if bid >= 0 and world._contact_sensor_addresses[bid] < 0
                       and len(body_contact_geoms(world.host_template, bid))]
            if missing:
                raise UnienvSimError("mjx-warp: call declare_contact(world, entity, bodies) before compiling "
                                     "to use FuncContact on these bodies")
            self._read = world.contact_reader(self.ids)
            self._rows = jax.device_put(np.arange(world.batch_size, dtype=np.int32), world.device)

    def initial(self, world_state, **kwargs):
        return world_state, None

    def reset(self, world_state, node_state, **kwargs):
        return world_state, None

    def get_observation(self, world_state, node_state=None):
        if self.world._warp:
            return {"net_force": self.read_warp(world_state, self._rows)}
        force = self._net_contact(world_state.data)[:, np.maximum(self.ids, 0)]
        valid = world_state.contact_valid[:, None, None] & (self.ids >= 0)[None, :, None]
        return {"net_force": jnp.where(valid, force, jnp.nan)}


    def read_warp(self, state, rows):
        return self._read(state.data, state.contact_valid, rows)


class Contact(FamilyContact):
    def __init__(self, world, name, entity, bodies=None, *, partner=None):
        super().__init__(world, name, entity, bodies, partner=partner)
        declare_contact(world, entity, self.bodies, partner=self.partner)

    def after_reload(self, *, priority=-50, mask=None):
        self.functional = FuncContact(self.world.func_world, self.name, self.entity, self.bodies, partner=self.partner)
        self.observation_space = self.functional.observation_space

    def get_observation(self, mask=None):
        state = self.world._require_state()
        if self.partner is not None:
            if self.world.func_world._warp and mask is not None:
                rows = jax.device_put(np.asarray(self.world.env_ids(mask), dtype=np.int32), self.world.device)
                return {"net_force": self.functional.read_warp(state, rows)}
            result = self.functional.get_observation(state)
            return result if mask is None else {"net_force": result["net_force"][self.world.env_ids(mask)]}
        if self.world.func_world._warp:
            if mask is not None:
                rows = jax.device_put(np.asarray(self.world.env_ids(mask), dtype=np.int32), self.world.device)
                return {"net_force": self.functional.read_warp(state, rows)}
            if self.world._contact_cache is None or self.world._contact_cache[0] is not state:
                self.world._contact_cache = state, {}
            cache = self.world._contact_cache[1]
            key = tuple(self.functional.ids)
            if key not in cache:
                cache[key] = self.functional.read_warp(state, self.functional._rows)
            return {"net_force": cache[key]}
        if self.world._contact_cache is None or self.world._contact_cache[0] is not state:
            self.world._contact_cache = state, self.world.func_world._contacts(state.data)
        force = self.world._contact_cache[1][:, np.maximum(self.functional.ids, 0)]
        valid = state.contact_valid[:, None, None] & (self.functional.ids >= 0)[None, :, None]
        result = jnp.where(valid, force, jnp.nan)
        return {"net_force": result if mask is None else result[self.world.env_ids(mask)]}


def _columns(host, bids, prop):
    if prop == "mass":
        return [("body_mass", (int(bid),)) for bid in bids]
    if prop not in {"friction", "restitution"}:
        raise ValueError(f"mjx: unknown BodyProperties property {prop!r}")
    geoms = [contact_geoms(host, bid, prop, "mjx") for bid in bids]
    if prop == "friction":
        return [("geom_friction", (gids, 0)) for gids in geoms]
    return [("geom_solref", (gids,)) for gids in geoms]


def _coefficient_writes(name, index, value, timestep, xp):
    value = xp.broadcast_to(value[:, None], (len(value), len(index[0])))
    if name == "geom_friction":
        return [(name, index, value)]
    solref = xp.stack((xp.full_like(value, -DIRECT_RESTITUTION_STIFFNESS),
                       direct_restitution_damping(value, timestep)), axis=-1)
    solimp = xp.broadcast_to(xp.asarray(DIRECT_RESTITUTION_IMPEDANCE, dtype=value.dtype), (*value.shape, 5))
    return [(name, index, solref), ("geom_solimp", index, solimp)]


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
            writes.append((name, index, v))
        else:
            writes.extend(_coefficient_writes(name, index, v, host.opt.timestep, np))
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
                    x = read_restitution(x, self.world.world_subtimestep, jnp, tiny=jnp.finfo(x.dtype).tiny)
                values.append(jnp.where(jnp.all(x == x[:, :1], axis=-1), x[:, 0], jnp.nan))
        return jnp.stack(values, axis=1)

    def _set(self, state, values, mask):
        writes = []
        for i, (bid, (name, idx)) in enumerate(zip(self.bids, self.columns)):
            if self.prop == "mass" and (bid < 0 or self.world.host_template.body_mass[bid] <= 0):
                continue
            value = values[:, i]
            if self.prop == "mass":
                writes.append((name, idx, value))
            else:
                writes.extend(_coefficient_writes(name, idx, value, self.world.world_subtimestep, jnp))
        result = put_properties(state, writes, mask)
        if self.prop == "mass" and writes:
            params = self.world._update_constants(result.parameters, mask)
            result = result._replace(parameters=params)
        return result

    def set(self, state, values, mask=None):
        values = jnp.asarray(values, dtype=state.data.qpos.dtype)
        expected = (self.world.batch_size, len(self.bids))
        if values.shape != expected:
            raise ValueError(f"mjx: expected body properties of shape {expected}, got {values.shape}")
        mask = self.world._mask(mask)
        return self._set(state, values, mask)


class BodyProperties(FamilyBodyProperties):
    backend_label = "mjx"

    def get(self, entity, prop, mask=None):
        w = self.world
        func = FuncBodyProperties(w.func_world, entity, prop)
        value = func.get(w._require_state())
        if mask is not None:
            value = value[w.env_ids(mask)]
        if bool(jnp.any(jnp.isnan(value))):
            raise ValueError(f"mjx: {entity!r} has heterogeneous geom {prop}; no scalar body value")
        return value

    def set(self, entity, prop, values, mask=None):
        w = self.world
        p = _part(w.func_world, entity)
        if not p.present:
            raise ValueError(f"mjx: {entity!r} is not built in the current reload")
        ids = w.env_ids(mask)
        values = np.asarray(values, dtype=float)
        if values.shape != (len(ids), len(p.index.body_names)):
            raise ValueError("mjx: BodyProperties values must be packed (selected envs, bodies)")
        writes = property_columns(w._host, p.index.native_body_ids, prop, values)
        w._edit_parameters(writes, ids, mask)
