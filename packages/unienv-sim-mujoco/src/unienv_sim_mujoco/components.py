"""MuJoCo component implementations, backed by the World's solver snapshots."""

import numpy as np

from unienv_interface.space import BoxSpace, DictSpace
from unienv_interface.space.space_utils.metadata_utils import metadata
from unienv_sim.components import BodyProperties as BodyPropertiesContract, Contact as ContactContract

from .model import mj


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

    def get(self, entity, prop, mask=None):
        parts = self._parts(entity)
        rows = self.world._ids(mask)
        values = np.empty((len(rows), len(parts[0].ir.links)), np.float64)
        for i, row in enumerate(rows):
            part = self.world._part_at(entity, row)
            if not part.present:
                raise ValueError(f"mujoco: {part.key!r} is not built in the current reload")
            m = self.world.native_model(row)
            values[i] = [_get(m, self.world._model, bid, prop) for bid in part.index.native_body_ids]
        return values

    def set(self, entity, prop, values, mask=None):
        world = self.world
        parts, rows = self._parts(entity), world._ids(mask)
        values = np.asarray(values, dtype=float)
        if values.shape != (len(rows), len(parts[0].ir.links)):
            raise ValueError("mujoco: BodyProperties values must be packed (selected envs, bodies)")
        changes = []
        for i, row in enumerate(rows):
            part = world._part_at(entity, row)
            if not part.present:
                raise ValueError(f"mujoco: {part.key!r} is not built in the current reload")
            changes.append(tuple(zip(part.index.native_body_ids, values[i])))
        _edit(world, prop, rows, changes)


def _geoms(m, bid):
    return np.flatnonzero((m.geom_bodyid == bid) & ((m.geom_contype != 0) | (m.geom_conaffinity != 0) |
        np.isin(np.arange(m.ngeom), np.r_[m.pair_geom1, m.pair_geom2])))


def _assert_geom_property(m, base, bid, prop):
    gids = _geoms(base, bid)
    if not len(gids):
        raise ValueError(f"mujoco: {prop} requires contact geoms on body {bid}")
    if np.isin(np.r_[m.pair_geom1, m.pair_geom2], gids).any():
        raise ValueError(f"mujoco: {prop} on explicitly paired contact geoms is unsupported")
    if prop == "restitution" and np.any(m.geom_solref[gids] <= 0):
        raise ValueError("mujoco: restitution requires positive (time constant, damping ratio) solref")
    return gids


def _get(m, base, bid, prop):
    if prop == "mass":
        return m.body_mass[bid] if bid >= 0 else 0.
    if prop not in ("friction", "restitution"):
        raise ValueError(f"mujoco: unknown BodyProperties property {prop!r}")
    gids = _assert_geom_property(m, base, bid, prop)
    if prop == "friction":
        values = m.geom_friction[gids, 0]
    else:
        ratio = m.geom_solref[gids, 1]
        values = np.zeros_like(ratio)
        under = ratio < 1
        values[under] = np.exp(-np.pi * ratio[under] / np.sqrt(1 - ratio[under]**2))
    if np.any(values != values[0]):
        raise ValueError(f"mujoco: body {bid} has heterogeneous geom {prop}; no scalar body value")
    return values[0]


def _plan(m, base, pairs, prop):
    writes = []
    for bid, value in pairs:
        if not np.isfinite(value) or value < 0:
            raise ValueError(f"mujoco: invalid {prop}: {value}")
        if prop == "mass":
            old = m.body_mass[bid] if bid >= 0 else 0.
            if value != old:
                if old <= 0 or value <= 0:
                    raise ValueError("mujoco: cannot add or remove inertial bodies with BodyProperties")
                writes.append((bid, value))
        elif prop in ("friction", "restitution"):
            gids = _assert_geom_property(m, base, bid, prop)
            if prop == "restitution":
                if value >= 1:
                    raise ValueError("mujoco: restitution must be less than 1 (positive solref damping)")
                if value == 0:
                    value = 1.
                else:
                    log = -np.log(value)
                    value = log / np.hypot(np.pi, log)
            current = m.geom_friction[gids, 0] if prop == "friction" else m.geom_solref[gids, 1]
            if np.any(current != value):
                writes.append((gids, value))
        else:
            raise ValueError(f"mujoco: unknown BodyProperties property {prop!r}")
    return writes


def _apply(m, prop, writes):
    if prop == "mass":
        for bid, value in writes:
            m.body_inertia[bid] *= value / m.body_mass[bid]
            m.body_mass[bid] = value
        if writes:
            mj.mj_setConst(m, mj.MjData(m))
    elif prop == "friction":
        for gids, value in writes:
            m.geom_friction[gids, 0] = value
    else:
        for gids, value in writes:
            m.geom_solref[gids, 1] = value


def _edit(world, prop, rows, changes):
    if not len(rows):
        return
    base = world._model
    # Validate the whole mask before copying or mutating any model.
    uniform = len(rows) == world.batch_size and all(c == changes[0] for c in changes)
    if uniform:
        models = {id(m): m for m in (base, *world._park_models.values(), *world._private_models.values())}
        plans = [(m, _plan(m, base, changes[0], prop)) for m in models.values()]
        changed = set()
        for m, writes in plans:
            if writes:
                _apply(m, prop, writes)
                changed.add(id(m))
        rows = np.asarray([i for i, m in enumerate(world._sim.models) if id(m) in changed], dtype=np.intp)
    else:
        plans = [(row, _plan(world.native_model(row), base, pairs, prop)) for row, pairs in zip(rows, changes)]
        selected = []
        for row, writes in plans:
            if writes:
                _apply(world._private_model(row), prop, writes)
                selected.append(row)
        rows = np.asarray(selected, dtype=np.intp)
    if len(rows):
        world._sim.rebind_models()
        world._contact_valid[rows] = False


def object_property(world, part, prop, values, rows):
    base = world._model
    bids = tuple(bid for bid in part.index.native_body_ids if bid >= 0)
    changes = []
    if prop == "mass":
        for row, value in zip(rows, values):
            masses = world.native_model(row).body_mass[list(bids)]
            total = masses.sum()
            if total <= 0 or not np.isfinite(value) or value <= 0:
                raise ValueError(f"mujoco: positive mass and existing inertia required for {part.key!r}")
            changes.append(tuple(zip(bids, masses * (value / total))))
    else:
        bids = tuple(bid for bid in bids if len(_geoms(base, bid)))
        if not bids:
            raise ValueError(f"mujoco: no contact geoms on {part.key!r} for {prop}")
        changes = [tuple((bid, value) for bid in bids) for value in values]
    _edit(world, prop, rows, changes)
