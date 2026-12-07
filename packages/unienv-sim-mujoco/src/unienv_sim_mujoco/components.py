"""MuJoCo component implementations, backed by the World's solver snapshots."""

import numpy as np

from unienv_interface.space import BoxSpace, DictSpace
from unienv_interface.space.space_utils.metadata_utils import metadata
from unienv_sim.components import BodyProperties as BodyPropertiesContract, Contact as ContactContract


class Contact(ContactContract):
    after_reload_priorities = {-50}

    def __init__(self, world, name, entity, bodies=None):
        self.world, self.name, self.entity = world, name, entity
        self.bodies = None if bodies is None else tuple(bodies)

    def after_reload(self, *, priority=0, mask=None):
        if self.entity in self.world.split_slots:
            raise ValueError("mujoco: use an explicit slot choice for Contact on a split slot")
        self.world._enable_contacts()
        names = self.world.index[self.entity].body_names
        if self.bodies is None:
            self.bodies = names
        self._indices = [names.index(b) for b in self.bodies]
        xp = self.world.backend
        self.observation_space = DictSpace(xp, {"net_force": BoxSpace(xp, low=-np.inf, high=np.inf,
            shape=(self.world.batch_size, len(self.bodies), 3), dtype=xp.float32,
            metadata=metadata("contact_force", frame="world", units=["N"] * 3, body_names=list(self.bodies)))})

    def get_observation(self, mask=None):
        world = self.world
        rows = world._ids(mask)
        result = np.empty((len(rows), len(self._indices), 3), np.float32)
        for i, row in enumerate(rows):
            part = world._part_at(self.entity, row)
            bids = [part.index.native_body_ids[j] for j in self._indices]
            forces = world._contact_forces(row) if part.present else None
            if forces is None:
                result[i] = np.nan
            else:
                result[i] = 0
                for j, bid in enumerate(bids):
                    if bid >= 0:
                        result[i, j] = forces[bid]
        return {"net_force": result}


class BodyProperties(BodyPropertiesContract):
    def __init__(self, world, name, **config):
        if config:
            raise ValueError(f"mujoco: unknown BodyProperties options {sorted(config)}")
        self.world, self.name = world, name

    def _parts(self, entity):
        if entity in self.world.split_slots:
            raise ValueError("mujoco: use an explicit slot choice for BodyProperties on a split slot")
        return self.world._entity_parts(entity)

    def _groups(self, entity, rows):
        parts = self._parts(entity)
        choices = self.world._choices[entity][rows] if len(parts) > 1 else None
        for i, part in enumerate(parts):
            take = np.flatnonzero(choices == i) if choices is not None else slice(None)
            selected = rows[take]
            if len(selected):
                if not part.present:
                    raise ValueError(f"mujoco: {part.key!r} is not built in the current reload")
                yield part.index.native_body_ids, take, selected

    def get(self, entity, prop, mask=None):
        parts = self._parts(entity)
        rows = self.world._ids(mask)
        values = np.empty((len(rows), len(parts[0].ir.links)), np.float64)
        for bids, take, selected in self._groups(entity, rows):
            for j, bid in enumerate(bids):
                values[take, j] = _get(self.world, selected, bid, prop)
        return values

    def set(self, entity, prop, values, mask=None):
        world = self.world
        parts, rows = self._parts(entity), world._ids(mask)
        values = np.asarray(values, dtype=float)
        if values.shape != (len(rows), len(parts[0].ir.links)):
            raise ValueError("mujoco: BodyProperties values must be packed (selected envs, bodies)")
        groups = ((selected, bids, values[take]) for bids, take, selected in self._groups(entity, rows))
        _edit(world, prop, groups)


def _geoms(m, bid, collision=None):
    # Parked variants remain property targets even when their native masks are zero.
    contype, affinity = (m.geom_contype, m.geom_conaffinity) if collision is None else (
        collision["geom_contype"], collision["geom_conaffinity"])
    return np.flatnonzero((m.geom_bodyid == bid) & ((contype != 0) | (affinity != 0) |
        np.isin(np.arange(m.ngeom), np.r_[m.pair_geom1, m.pair_geom2])))


def _surface(world, rows, bid, prop):
    if prop not in ("friction", "restitution"):
        raise ValueError(f"mujoco: unknown BodyProperties property {prop!r}")
    base, sim = world._model, world._sim
    pairs = np.r_[base.pair_geom1, base.pair_geom2]
    gids = _geoms(base, bid, world._base_collision)
    if not len(gids):
        raise ValueError(f"mujoco: {prop} requires contact geoms on body {bid}")
    if np.isin(pairs, gids).any():
        raise ValueError(f"mujoco: {prop} on explicitly paired contact geoms is unsupported")
    if prop == "restitution":
        if np.any(sim.model_values("geom_solref", rows, gids) <= 0):
            raise ValueError("mujoco: restitution requires positive (time constant, damping ratio) solref")
        return "geom_solref", (gids, 1)
    return "geom_friction", (gids, 0)


def _get(world, rows, bid, prop):
    if prop == "mass":
        return world._sim.model_values("body_mass", rows, bid) if bid >= 0 else 0.
    name, index = _surface(world, rows, bid, prop)
    values = world._sim.model_values(name, rows, *index)
    if prop == "restitution":
        ratio = values
        values = np.zeros_like(ratio)
        under = ratio < 1
        values[under] = np.exp(-np.pi * ratio[under] / np.sqrt(1 - ratio[under]**2))
    if np.any(values != values[:, :1]):
        raise ValueError(f"mujoco: body {bid} has heterogeneous geom {prop}; no scalar body value")
    return values[:, 0]


def _edit(world, prop, groups):
    sim, writes = world._sim, []
    changed = np.zeros(world.batch_size, dtype=bool)
    # Validate every body and every selected row before the first write.
    for rows, bids, values in groups:
        if not np.isfinite(values).all() or np.any(values < 0):
            raise ValueError(f"mujoco: invalid {prop}: expected finite nonnegative values")
        for bid, value in zip(bids, values.T):
            if prop == "mass":
                old = _get(world, rows, bid, prop)
                keep = value != old
                if np.any(keep & ((old <= 0) | (value <= 0))):
                    raise ValueError("mujoco: cannot add or remove inertial bodies with BodyProperties")
                selected = rows[keep]
                if len(selected):
                    inertia = sim.model_values("body_inertia", selected, bid)
                    writes.append(("body_inertia", selected, (bid,), inertia * (value[keep] / old[keep])[:, None]))
                    writes.append(("body_mass", selected, (bid,), value[keep]))
            else:
                name, index = _surface(world, rows, bid, prop)
                if prop == "restitution":
                    if np.any(value >= 1):
                        raise ValueError("mujoco: restitution must be less than 1 (positive solref damping)")
                    log = -np.log(np.where(value == 0, 1., value))
                    value = np.where(value == 0, 1., log / np.hypot(np.pi, log))
                keep = (sim.model_values(name, rows, *index) != value[:, None]).any(axis=1)
                selected = rows[keep]
                if len(selected):
                    writes.append((name, selected, index, value[keep, None]))
            changed[selected] = True
    for name, rows, index, values in writes:
        sim.set_model_field(name, rows, index, values)
    if prop == "mass":
        sim.set_const(np.flatnonzero(changed))
    world._contact_valid[changed] = False


def object_property(world, part, prop, values, rows):
    if not len(rows):
        return
    bids = np.asarray([bid for bid in part.index.native_body_ids if bid >= 0], dtype=np.intp)
    if prop == "mass":
        masses = world._sim.model_values("body_mass", rows, bids)
        total = masses.sum(axis=1)
        if np.any(total <= 0) or not np.isfinite(values).all() or np.any(values <= 0):
            raise ValueError(f"mujoco: positive mass and existing inertia required for {part.key!r}")
        values = masses * (values / total)[:, None]
    else:
        bids = tuple(bid for bid in bids if len(_geoms(world._model, bid, world._base_collision)))
        if not bids:
            raise ValueError(f"mujoco: no contact geoms on {part.key!r} for {prop}")
        values = np.broadcast_to(values[:, None], (len(rows), len(bids)))
    _edit(world, prop, ((rows, bids, values),))
