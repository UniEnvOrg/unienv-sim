"""On-device contact reduction and batched physical model parameters."""

import numpy as np
import torch
import warp as wp
from unienv_interface.space import BoxSpace, DictSpace
from unienv_interface.space.space_utils.metadata_utils import metadata
from unienv_sim.assets.exporters.mjcf import (
    DIRECT_RESTITUTION_IMPEDANCE,
    DIRECT_RESTITUTION_STIFFNESS,
    direct_restitution_damping,
)
from unienv_sim.world._runtime_writes import bind_property_writers, body_property_writer
from unienv_sim_mujoco.assembly import iter_sampled_properties
from unienv_sim_mujoco.contacts import (
    FamilyBodyProperties,
    FamilyContact,
    body_contact_geoms,
    contact_geoms,
    declare_partner_sensor,
    read_restitution,
)
from unienv_sim_mujoco.overrides import CONSTANT_FIELDS, native_writes
from unienv_sim_mujoco.surface import FamilySurfaceVelocity

from ._upstream import mjw

# Batched inputs and the dependent constants written by set_const(). Do not
# recompute one shared inverse weight for a batch with different inertias.
BATCHED_CONSTANTS = {"body_subtreemass", "body_invweight0", "dof_invweight0", "tendon_invweight0", "actuator_acc0",
    "cam_pos0", "cam_poscom0", "cam_mat0", "light_pos0", "light_poscom0", "light_dir0"}
PROPERTY_FIELDS = {"mass": {"body_mass", "body_inertia"}, "friction": {"geom_friction"},
                   "restitution": {"geom_solref", "geom_solimp"}}


def _read_rows(w, field, rows):
    values = wp.to_torch(getattr(w._model, field))
    if field in w._property_fields:
        return values[rows]
    n = w.batch_size if isinstance(rows, slice) else len(rows)
    return values.expand(n, *values.shape[1:])


class Contact(FamilyContact):
    accepts_body_string = True

    def __init__(self, world, name, entity, bodies=None, *, partner=None):
        super().__init__(world, name, entity, bodies, partner=partner)
        self._channel = (None if self.partner is None else
                         declare_partner_sensor(world, name, entity, self.bodies, self.partner))

    def after_reload(self, *, priority=-50, mask=None):
        w = self.world
        self._read_partner = None if self._channel is None else w.native_element(self._channel)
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
        if self._read_partner is not None:
            xp = w.backend
            force = self._read_partner(lambda: w.sensor_field("sensordata"), rows)
            return {"net_force": xp.where(unknown, float("nan"), force)}
        out = local.new_zeros((len(local), len(self._part_indices[0][1]), 3))
        for p, ids, real in self._part_indices:
            if p.present:
                visible = real[None, :, None] & p.active[rows, None, None]
                out = torch.where(visible, local[:, ids], out)
        return {"net_force": torch.where(unknown, torch.nan, out)}


class BodyProperties(FamilyBodyProperties):
    """Independent mass, sliding friction and solref restitution for every world."""

    per_env = frozenset({"mass", "friction", "restitution"})

    backend_label = "mjwarp"

    def _parts(self, entity, prop, rows, n):
        w = self.world
        if entity in w.split_slots:
            raise ValueError("mjwarp: use a slot choice for BodyProperties on a split slot")
        if prop not in self.per_env:
            raise ValueError(f"mjwarp: unknown BodyProperties property {prop!r}")
        parts = w._entity_parts(entity)
        for p in parts:
            match = w._choices[entity][rows] == p.choice if entity in w._slots else slice(None)
            if not p.present and entity not in w._slots and n:
                raise ValueError(f"mjwarp: {p.key!r} is not built in this reload")
            if p.present:
                ids = rows if isinstance(match, slice) else (w._all_rows if isinstance(rows, slice) else rows)[match]
                if isinstance(ids, slice) or len(ids):
                    yield p, match, ids

    def get(self, entity, prop, mask=None):
        w = self.world
        rows = w._rows(mask)
        n = w.batch_size if mask is None else len(rows)
        width = len(w._entity_parts(entity)[0].ir.links)
        slot = w.slot_specs.get(entity)
        allocate = torch.zeros if slot and slot.allow_empty else torch.empty
        result = allocate((n, width), dtype=torch.float32, device=w.device)
        for p, match, ids in self._parts(entity, prop, rows, n):
            for i, bid in enumerate(p.index.native_body_ids):
                if prop == "mass":
                    result[match, i] = _read_rows(w, "body_mass", ids)[:, bid] if bid >= 0 else 0.
                else:
                    geoms = contact_geoms(w._host, bid, prop, "mjwarp")
                    if slot := w._variants.get(p.slot):
                        geoms = np.intersect1d(geoms, slot.gids[slot.present[p.choice]])
                    gids = w._tensor(geoms, torch.long)
                    if prop == "friction":
                        value = _read_rows(w, "geom_friction", ids)[:, gids, 0]
                    else:
                        value = read_restitution(_read_rows(w, "geom_solref", ids)[:, gids],
                                                w.world_subtimestep, w.backend)
                    # A scalar coefficient is undefined for heterogeneous geoms.
                    result[match, i] = torch.where((value == value[:, :1]).all(dim=1), value[:, 0], torch.nan)
        return result

    @staticmethod
    def bind_writers(world):
        return bind_property_writers(world, BodyProperties(world, "__writer")._write_enabled, paid=PROPERTY_FIELDS)

    def set(self, entity, prop, values, mask=None):
        return body_property_writer(self.world, prop)(entity, values, mask)

    def _write_enabled(self, prop, entity, values, mask=None):
        w = self.world
        rows = w._rows(mask)
        n = w.batch_size if mask is None else len(rows)
        values = w._tensor(values, torch.float32)
        if values.shape != (n, len(w._entity_parts(entity)[0].ir.links)):
            raise ValueError("mjwarp: BodyProperties values must be packed (selected envs, bodies)")
        writes = []
        for p, match, selected in self._parts(entity, prop, rows, n):
            for i, bid in enumerate(p.index.native_body_ids):
                writes.append((selected, bid, prop, values[match, i]))
        _set(w, writes)


def _set(w, writes):
    m = w._model
    updates, condition_updates = [], []
    mass, inertia = wp.to_torch(m.body_mass), wp.to_torch(m.body_inertia)
    changed_mass = changed_restitution = False
    for rows, bid, prop, value in writes:
        if not len(value):
            continue
        if prop == "mass":
            if bid >= 0 and w._host.body_mass[bid] > 0:
                scale = value / mass[rows, bid]
                updates.append((inertia, rows, bid, inertia[rows, bid] * scale[:, None]))
                updates.append((mass, rows, bid, value))
                changed_mass = True
        else:
            gids = w._tensor(contact_geoms(w._host, bid, prop, "mjwarp"), torch.long)
            if prop == "friction":
                condition_updates.append(("geom_friction", rows, gids, value[:, None]))
            else:
                changed_restitution = True
                damping = direct_restitution_damping(value, w.world_subtimestep)
                solref = torch.stack((torch.full_like(damping, -DIRECT_RESTITUTION_STIFFNESS), damping), dim=-1)
                condition_updates.append(("geom_solref", rows, gids, solref[:, None, :]))
                condition_updates.append(("geom_solimp", rows, gids, w._tensor(DIRECT_RESTITUTION_IMPEDANCE)))
    for array, rows, col, value in updates:
        w._put(array, rows, col, value)
    for name, rows, gids, value in condition_updates:
        target = wp.to_torch(getattr(m, name))
        w._put(target[..., 0] if name == "geom_friction" else target, rows, gids, value)
    if changed_restitution:
        w._uses_direct_restitution = True
    if changed_mass:
        with w._cuda():
            # Use the documented full constant update; the current qpos and mocap
            # state are restored by MJWarp. Batched dependent fields stay per-row.
            mjw.set_const(m, w._data)


def apply_scene_properties(w, sample, mask):
    rows = w._rows(mask)
    writes = []
    for p, prop, sampled in iter_sampled_properties(w, sample, sampled_choices_only=True, fields=w._sampled_property_fields):
        bids = [bid for bid in p.index.native_body_ids if bid >= 0]
        value = w._tensor(sampled, torch.float32)
        if p.slot in w._variants:
            w._variants[p.slot].sample(w, p, prop, value, rows)
            continue
        if prop == "mass":
            masses = w._host.body_mass[bids]
            if masses.sum() <= 0:
                raise ValueError(f"mjwarp: source asset {p.key!r} has no inertial body")
            writes.extend((rows, bid, prop, value*float(frac)) for bid, frac in zip(bids, masses/masses.sum()) if frac > 0)
        else:
            geoms = [(bid, body_contact_geoms(w._host, bid)) for bid in bids]
            if not any(len(ids) for _, ids in geoms):
                raise ValueError(f"mjwarp: no contact geometry for {p.key!r}.{prop}")
            writes.extend((rows, bid, prop, value) for bid, ids in geoms if len(ids))
    _set(w, writes)


def apply_native_overrides(w, sample, mask):
    writes = native_writes(w, w._host, sample)
    rows = w._rows(mask)
    m = w._model
    for slot in w._variants.values():
        slot.apply_overrides(w, sample, rows)
    uses_direct = any(name == "geom_solref" for name, _, _ in writes)
    w._uses_direct_restitution |= uses_direct
    for name, index, values in writes:
        buffer = wp.to_torch(getattr(m, "body_mass" if name == "mass_only" else name))
        value = w._tensor(values, buffer.dtype)
        i = (rows, *index)
        if name == "body_mass":
            wp.to_torch(m.body_inertia)[i] *= (value / buffer[i])[:, None]
        buffer[i] = value
    if any(name in CONSTANT_FIELDS or name == "mass_only" for name, _, _ in writes):
        with w._cuda():
            mjw.set_const(m, w._data)


class SurfaceVelocity(FamilySurfaceVelocity):
    def _array(self, value):
        return self.world._tensor(value, torch.float32)

    def _bind_model(self, world, model):
        super()._bind_model(world, model, skip_bodies={s.bid for s in world._variants.values()})
        self._ids = world._tensor(self._ids)

    @property
    def _field(self):
        return wp.to_torch(self.world._model.geom_surfacevel)

    def _reset(self, rows):
        rows = self.world._upload_rows(rows)
        self._write(rows, self._initial[rows])

    def _write(self, rows, values):
        native = (self._to_geom * values[..., None, :]).sum(-1)
        self._field[rows[:, None], self._ids] = native

    def set(self, velocity, mask=None):
        values = self._array(velocity)
        if isinstance(mask, torch.Tensor) and mask.is_cuda:
            # Pack by rank instead of nonzero(), which synchronizes the stream.
            flag = self.world._mask(mask)
            n = len(values) if values.ndim == 3 else 1
            packed = torch.broadcast_to(values, (n, len(self._ids), 6))
            if not len(packed):
                return
            values = packed[(flag.cumsum(0) - 1).clamp(0, len(packed) - 1)]
            native = (self._to_geom * values[..., None, :]).sum(-1)
            field = self._field
            field[:, self._ids] = torch.where(flag[:, None, None], native, field[:, self._ids])
        elif mask is None:
            values = torch.broadcast_to(values, self._initial.shape)
            self._field[:, self._ids] = (self._to_geom * values[..., None, :]).sum(-1)
        else:
            rows = self.world._rows(mask)
            self._write(rows, torch.broadcast_to(values, (len(rows), len(self._ids), 6)))

    def get(self, mask=None):
        rows = self.world._rows(mask)
        native = self._field[rows if mask is None else rows[:, None], self._ids]
        return (self._to_link * native[..., None, :]).sum(-1)
