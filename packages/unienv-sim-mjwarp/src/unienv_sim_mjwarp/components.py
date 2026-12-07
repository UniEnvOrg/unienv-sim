"""On-device contact reduction and batched physical model parameters."""

import mujoco_warp as mjw
import numpy as np
import torch
import warp as wp
from unienv_interface.space import BoxSpace, DictSpace
from unienv_interface.space.space_utils.metadata_utils import metadata
from unienv_sim.components import BodyProperties as BodyPropertiesContract, Contact as ContactContract
from unienv_sim.state.layout import slot_asset_key

# Batched inputs and the dependent constants written by set_const(). Do not
# recompute one shared inverse weight for a batch with different inertias.
BATCHED_PROPERTIES = ("body_mass", "body_inertia", "geom_friction", "geom_solref",
    "body_subtreemass", "body_invweight0", "dof_invweight0", "tendon_invweight0", "actuator_acc0",
    "cam_pos0", "cam_poscom0", "cam_mat0", "light_pos0", "light_poscom0", "light_dir0")


class Contact(ContactContract):
    after_reload_priorities = {-50}

    def __init__(self, world, name, entity, bodies=None):
        self.world, self.name, self.entity = world, name, entity
        self.bodies = None if bodies is None else ((bodies,) if isinstance(bodies, str) else tuple(bodies))

    def after_reload(self, *, priority=-50, mask=None):
        w = self.world
        if self.entity in w.split_slots:
            raise ValueError("mjwarp: use a slot choice for Contact on a split slot")
        names = w.index[self.entity].body_names
        bodies = names if self.bodies is None else self.bodies
        indices = [names.index(name) for name in bodies]
        self._part_indices = []
        for p in w._entity_parts(self.entity):
            ids = np.asarray([p.index.native_body_ids[i] for i in indices], np.int64)
            self._part_indices.append((p, w._tensor(np.maximum(ids, 0)), w._tensor(ids >= 0)))
        self.observation_space = DictSpace(w.backend, {"net_force": BoxSpace(w.backend, low=-np.inf, high=np.inf,
            shape=(w.batch_size, len(bodies), 3), dtype=torch.float32, device=w.device,
            metadata=metadata("contact_force", frame="world", units=["N"] * 3, body_names=list(bodies)))}, device=w.device)

    def get_observation(self, mask=None):
        w = self.world
        rows = w._rows(mask)
        local = w._contact[rows]
        unknown = torch.isnan(local[:, :1, :1])
        out = local.new_zeros((len(local), len(self._part_indices[0][1]), 3))
        for p, ids, real in self._part_indices:
            if p.present:
                visible = real[None, :, None] & p.active[rows, None, None]
                out = torch.where(visible, local[:, ids], out)
        return {"net_force": torch.where(unknown, torch.nan, out)}


def _geoms(m, bid):
    paired = np.isin(np.arange(m.ngeom), np.r_[m.pair_geom1, m.pair_geom2])
    return np.flatnonzero((m.geom_bodyid == bid) & ((m.geom_contype != 0) | (m.geom_conaffinity != 0) | paired))


def _assert_geom(m, prop, bid):
    ids = _geoms(m, bid)
    if not len(ids):
        raise ValueError(f"mjwarp: {prop} requires contact geometry on body {bid}")
    if np.isin(ids, np.r_[m.pair_geom1, m.pair_geom2]).any():
        raise ValueError(f"mjwarp: explicit contact pairs override {prop} on body {bid}")
    if prop == "restitution" and np.any(m.geom_solref[ids] <= 0):
        raise ValueError("mjwarp: restitution requires positive time-constant/damping solref")
    return ids


class BodyProperties(BodyPropertiesContract):
    """Independent mass, sliding friction and solref restitution for every world."""

    per_env = frozenset({"mass", "friction", "restitution"})

    def __init__(self, world, name, **config):
        if config:
            raise ValueError(f"mjwarp: unknown BodyProperties options {sorted(config)}")
        self.world, self.name = world, name

    def _parts(self, entity, prop, mask):
        w = self.world
        if entity in w.split_slots:
            raise ValueError("mjwarp: use a slot choice for BodyProperties on a split slot")
        if prop not in self.per_env:
            raise ValueError(f"mjwarp: unknown BodyProperties property {prop!r}")
        rows = w._rows(mask)
        n = w.batch_size if mask is None else len(rows)
        parts = w._entity_parts(entity)
        for p in parts:
            match = w._choices[entity][rows] == p.choice if entity in w._slots else slice(None)
            if not p.present and entity not in w._slots and n:
                raise ValueError(f"mjwarp: {p.key!r} is not built in this reload")
            if p.present:
                ids = rows if isinstance(match, slice) else (w._all_rows if mask is None else rows)[match]
                if isinstance(ids, slice) or len(ids):
                    yield p, match, ids

    def get(self, entity, prop, mask=None):
        w = self.world
        n = w.batch_size if mask is None else len(w._rows(mask))
        width = len(w._entity_parts(entity)[0].ir.links)
        result = torch.empty((n, width), dtype=torch.float32, device=w.device)
        for p, match, ids in self._parts(entity, prop, mask):
            for i, bid in enumerate(p.index.native_body_ids):
                if prop == "mass":
                    result[match, i] = wp.to_torch(w._model.body_mass)[ids, bid] if bid >= 0 else 0.
                else:
                    gids = w._tensor(_assert_geom(w._host, prop, bid), torch.long)
                    data, channel = (w._model.geom_friction, 0) if prop == "friction" else (w._model.geom_solref, 1)
                    value = wp.to_torch(data)[ids][:, gids, channel]
                    if prop == "restitution":
                        ratio = value.clamp(max=1.)
                        value = torch.exp(-torch.pi * ratio / (1-ratio.square()).sqrt())
                    if not bool((value == value[:, :1]).all()):
                        raise ValueError(f"mjwarp: body {bid} has heterogeneous geom {prop}; no scalar body value")
                    result[match, i] = value[:, 0]
        return result

    def set(self, entity, prop, values, mask=None):
        w = self.world
        n = w.batch_size if mask is None else len(w._rows(mask))
        values = w._tensor(values, torch.float32)
        if values.shape != (n, len(w._entity_parts(entity)[0].ir.links)):
            raise ValueError("mjwarp: BodyProperties values must be packed (selected envs, bodies)")
        writes = []
        for p, match, rows in self._parts(entity, prop, mask):
            for i, bid in enumerate(p.index.native_body_ids):
                writes.append((rows, bid, prop, values[match, i]))
        _set(w, writes)


def _set(w, writes):
    m = w._model
    updates, checks = [], []
    mass, inertia = wp.to_torch(m.body_mass), wp.to_torch(m.body_inertia)
    changed_mass = False
    for rows, bid, prop, value in writes:
        if not len(value):
            continue
        checks.append((torch.isfinite(value) & (value >= 0)).all())
        if prop == "mass":
            if bid < 0 or w._host.body_mass[bid] <= 0:
                checks.append((value == 0).all())
            else:
                checks.append((value > 0).all())
                scale = value / mass[rows, bid]
                updates.append((inertia, rows, bid, inertia[rows, bid] * scale[:, None]))
                updates.append((mass, rows, bid, value))
                changed_mass = True
        else:
            gids = w._tensor(_assert_geom(w._host, prop, bid), torch.long)
            if prop == "friction":
                target = wp.to_torch(m.geom_friction)[..., 0]
            else:
                checks.append((value < 1).all())
                target = wp.to_torch(m.geom_solref)[..., 1]
                log = -torch.log(value.clamp(min=torch.finfo(value.dtype).tiny))
                value = torch.where(value == 0, 1., log / torch.hypot(torch.full_like(log, torch.pi), log))
            updates.append((target, rows, gids, value[:, None]))
    if checks and not bool(torch.stack(checks).all()):
        raise ValueError("mjwarp: properties require finite nonnegative values, positive inertial masses, and restitution < 1")
    for array, rows, col, value in updates:
        w._put(array, rows, col, value)
    if changed_mass:
        with w._cuda():
            # Use the documented full constant update; the current qpos and mocap
            # state are restored by MJWarp. Batched dependent fields stay per-row.
            mjw.set_const(m, w._data)


def apply_scene_properties(w, sample, mask):
    rows = w._rows(mask)
    writes = []
    for name, values in sample.values.items():
        if name in w._ordinary:
            entities = ((w._ordinary[name], values),)
        elif name in w._slots:
            entities = ((w._parts[slot_asset_key(name, choice)], v) for choice, v in values.get("choices", {}).items())
        else:
            continue
        for p, fields in entities:
            validate = fields.get("scale")
            if validate is not None and np.any(np.asarray(validate.tolist()) != 1):
                raise ValueError(f"mjwarp: non-unit scale is unsupported for {p.key!r}")
            if not p.present:
                continue
            bids = [bid for bid in p.index.native_body_ids if bid >= 0]
            for prop in BodyProperties.per_env:
                if prop not in fields or fields[prop][0] is None:
                    continue
                value = w._tensor(fields[prop], torch.float32)
                if prop == "mass":
                    masses = w._host.body_mass[bids]
                    if masses.sum() <= 0:
                        raise ValueError(f"mjwarp: source asset {p.key!r} has no inertial body")
                    writes.extend((rows, bid, prop, value*float(frac)) for bid, frac in zip(bids, masses/masses.sum()) if frac > 0)
                else:
                    geoms = [(bid, _geoms(w._host, bid)) for bid in bids]
                    if not any(len(ids) for _, ids in geoms):
                        raise ValueError(f"mjwarp: no contact geometry for {p.key!r}.{prop}")
                    writes.extend((rows, bid, prop, value) for bid, ids in geoms if len(ids))
    _set(w, writes)


def apply_native_overrides(w, sample, mask):
    from unienv_sim_mujoco._overrides import _CONSTANTS, native_writes

    writes = native_writes(w, w._host, sample)
    rows = w._rows(mask)
    m = w._model
    for name, index, values in writes:
        buffer = wp.to_torch(getattr(m, "body_mass" if name == "mass_only" else name))
        value = w._tensor(values, buffer.dtype)
        i = (rows, *index)
        if name == "body_mass":
            wp.to_torch(m.body_inertia)[i] *= (value / buffer[i])[:, None]
        buffer[i] = value
    if any(name in _CONSTANTS or name == "mass_only" for name, _, _ in writes):
        with w._cuda():
            mjw.set_const(m, w._data)
