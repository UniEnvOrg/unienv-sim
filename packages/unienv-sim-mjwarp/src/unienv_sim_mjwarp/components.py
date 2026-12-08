"""On-device contact reduction and batched physical model parameters."""

import numpy as np
import torch
import warp as wp
from unienv_sim.assets.exporters.mjcf import (
    DIRECT_RESTITUTION_IMPEDANCE,
    DIRECT_RESTITUTION_STIFFNESS,
    direct_restitution_damping,
)
from unienv_interface.space import BoxSpace, DictSpace
from unienv_interface.space.space_utils.metadata_utils import metadata
from unienv_sim_mujoco.assembly import iter_sampled_properties
from unienv_sim_mujoco.contacts import (
    FamilyBodyProperties,
    FamilyContact,
    body_contact_geoms,
    contact_geoms,
    check_warp_restitution, read_restitution, unsafe_warp_restitution,
)
from unienv_sim_mujoco.overrides import CONSTANT_FIELDS, native_writes

from ._upstream import mjw

# Batched inputs and the dependent constants written by set_const(). Do not
# recompute one shared inverse weight for a batch with different inertias.
BATCHED_PROPERTIES = ("body_mass", "body_inertia", "geom_friction", "geom_solref", "geom_solimp",
    "body_subtreemass", "body_invweight0", "dof_invweight0", "tendon_invweight0", "actuator_acc0",
    "cam_pos0", "cam_poscom0", "cam_mat0", "light_pos0", "light_poscom0", "light_dir0")


class Contact(FamilyContact):
    accepts_body_string = True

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
        w._check_step_state()
        rows = w._rows(mask)
        local = w._contact[rows]
        unknown = torch.isnan(local[:, :1, :1])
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
                    gids = w._tensor(contact_geoms(w._host, bid, prop, "mjwarp"), torch.long)
                    if prop == "friction":
                        value = wp.to_torch(w._model.geom_friction)[ids][:, gids, 0]
                    else:
                        value = read_restitution(wp.to_torch(w._model.geom_solref)[ids][:, gids],
                                                w.world_subtimestep, torch)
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
    updates, condition_updates, checks = [], [], []
    mass, inertia = wp.to_torch(m.body_mass), wp.to_torch(m.body_inertia)
    changed_mass = changed_restitution = False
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
            gids = w._tensor(contact_geoms(w._host, bid, prop, "mjwarp"), torch.long)
            if prop == "friction":
                condition_updates.append(("geom_friction", rows, gids, value[:, None]))
            else:
                checks.append((value < 1).all())
                changed_restitution = True
                damping = direct_restitution_damping(value, w.world_subtimestep)
                solref = torch.stack((torch.full_like(damping, -DIRECT_RESTITUTION_STIFFNESS), damping), dim=-1)
                condition_updates.append(("geom_solref", rows, gids, solref[:, None, :]))
                condition_updates.append(("geom_solimp", rows, gids, w._tensor(DIRECT_RESTITUTION_IMPEDANCE)))
    if checks and not bool(torch.stack(checks).all()):
        raise ValueError("mjwarp: properties require finite nonnegative values, positive inertial masses, and restitution < 1")
    if condition_updates and w._restitution_friction_floor and (changed_restitution or w._uses_direct_restitution):
        candidates = {name: wp.to_torch(getattr(m, name)).clone() for name in _CONTACT_FIELDS}
        for name, rows, gids, value in condition_updates:
            target = candidates[name][..., 0] if name == "geom_friction" else candidates[name]
            w._put(target, rows, gids, value)
        _check_restitution(w, *(candidates[name] for name in _CONTACT_FIELDS))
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
    for p, prop, sampled in iter_sampled_properties(w, sample, "mjwarp", sampled_choices_only=True):
        bids = [bid for bid in p.index.native_body_ids if bid >= 0]
        value = w._tensor(sampled, torch.float32)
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


_CONTACT_FIELDS = ("geom_solref", "geom_solimp", "geom_friction")


def _check_restitution(world, solref, solimp, friction):
    floor = world._restitution_friction_floor
    check_warp_restitution(unsafe_warp_restitution(solref, solimp, friction, floor, torch).any(), floor, "mjwarp")


def apply_native_overrides(w, sample, mask):
    writes = native_writes(w, w._host, sample)
    rows = w._rows(mask)
    m = w._model
    uses_direct = any(name == "geom_solref" for name, _, _ in writes)
    if w._restitution_friction_floor and (uses_direct or (
            w._uses_direct_restitution and any(name == "geom_friction" for name, _, _ in writes))):
        candidates = {name: wp.to_torch(getattr(m, name)).clone() for name in _CONTACT_FIELDS}
        for name, index, values in writes:
            if name in candidates:
                buffer = candidates[name]
                buffer[(rows, *index)] = w._tensor(values, buffer.dtype)
        _check_restitution(w, *(candidates[name] for name in _CONTACT_FIELDS))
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
