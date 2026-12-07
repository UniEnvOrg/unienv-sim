"""Portable rigid contact and body properties backed by the Genesis solver."""
import re

import torch

from unienv_interface.space import BoxSpace, DictSpace
from unienv_interface.space.space_utils.metadata_utils import proprio_metadata
from unienv_sim.components.contracts import Contact as ContactContract, BodyProperties as BodyPropertiesContract
from unienv_sim.state.layout import slot_asset_key


class Contact(ContactContract):
    after_reload_priorities = {0}

    def __init__(self, world, name, entity, bodies=None):
        self.world, self.name, self.entity, self.bodies = world, name, entity, bodies

    def after_reload(self, *, priority=0, mask=None):
        names = self.world.index[self.entity].body_names
        select = set()
        selectors = self.bodies if self.bodies is not None else names
        for pattern in (selectors,) if isinstance(selectors, str) else selectors:
            matches = [i for i, name in enumerate(names) if name == pattern or re.fullmatch(pattern, name)]
            if not matches:
                raise ValueError(f"Unknown Genesis contact body {pattern!r}")
            select.update(matches)
        self._ids = sorted(select)
        self.world._observe_contacts = True
        self.observation_space = DictSpace(self.backend, {"net_force": BoxSpace(self.backend, low=-float("inf"),
            high=float("inf"), shape=(self.world.batch_size, len(self._ids), 3),
            dtype=self.world.state_space[self.entity]["root_pose"].dtype, device=self.device,
            metadata=proprio_metadata(frame="world", body_names=[names[i] for i in self._ids], units=["N"] * 3))},
            device=self.device)

    def get_observation(self, mask=None):
        rows = self.world._rows(mask)
        forces = self.world._zeros((len(rows), len(self._ids), 3))
        for bind, selector in self.world._bindings(self.entity, rows):
            chosen = rows[selector]
            if len(chosen):
                local = bind.body_ids[self._ids]
                snapshot = self.world._contact_snapshot
                if snapshot is None:
                    force = bind.native.get_links_net_contact_force(envs_idx=chosen)[:, local]
                else:
                    force = snapshot[chosen[:, None], local[None, :] + bind.native.link_start]
                if bind.last_parked is not None:
                    force = torch.where(bind.last_parked[chosen, None, None], 0.0, force)
                forces[selector] = force
        forces[~self.world._valid_contacts[rows]] = float("nan")
        return {"net_force": forces}


_RIGID_RESTITUTION = ("Backend 'genesis' (Genesis 1.4.6) has no rigid-rigid restitution coefficient; "
                      "coup_restitution applies only to the legacy rigid/non-rigid coupler")


class BodyProperties(BodyPropertiesContract):
    def __init__(self, world, name="body_properties"):
        self.world, self.name = world, name

    @staticmethod
    def _check(prop):
        if prop == "restitution":
            raise ValueError(_RIGID_RESTITUTION)
        if prop not in {"mass", "friction"}:
            raise ValueError(f"genesis BodyProperties does not support {prop!r}")

    def get(self, entity, prop, mask=None):
        self._check(prop)
        rows = self.world._rows(mask)
        if entity in self.world.split_slots:
            raise ValueError("Genesis BodyProperties needs a qualified choice for a split slot")
        count = len(self.world.asset_ir(entity).links)
        result = self.world._zeros((len(rows), count))
        for bind, select in self.world._bindings(entity, rows):
            chosen = rows[select]
            if len(chosen):
                result[select] = _get(bind, prop, chosen)
        return result

    def set(self, entity, prop, values, mask=None):
        self._check(prop)
        rows = self.world._rows(mask)
        values = self.world._array(values)
        ir = self.world.asset_ir(entity)
        if values.shape != (len(rows), len(ir.links)):
            raise ValueError(f"Genesis BodyProperties expects ({len(rows)}, {len(ir.links)}) packed mass/friction values")
        if not torch.isfinite(values).all() or (values < 0).any() or (prop == "mass" and (values == 0).any()):
            raise ValueError(f"Invalid Genesis {prop} coefficients")
        for bind, select in self.world._bindings(entity, rows):
            chosen = rows[select]
            if len(chosen):
                _set(bind, prop, values[select], chosen)


def _get(bind, prop, rows):
    if prop == "mass":
        return bind.native.get_links_mass(bind.body_ids, rows)
    solver = bind.world.native.rigid_solver
    columns = []
    for link in bind.links:
        ids = bind.ids([geom.idx for geom in link.geoms])
        if len(ids):
            coeff = solver.get_geoms_friction(ids) * solver.get_geoms_friction_ratio(ids, rows)
            columns.append(coeff.mean(dim=-1))
        else:
            columns.append(torch.full((len(rows),), float("nan"), dtype=gs_dtype(bind), device=rows.device))
    return torch.stack(columns, dim=-1)


def gs_dtype(bind):
    return bind.world._zeros(()).dtype


def _set(bind, prop, values, rows):
    solver = bind.world.native.rigid_solver
    if prop == "mass":
        solver.set_links_mass(values, bind.ids([link.idx for link in bind.links]), rows, scale_inertia=True)
        return
    for i, link in enumerate(bind.links):
        ids = bind.ids([geom.idx for geom in link.geoms])
        if len(ids):
            baseline = solver.get_geoms_friction(ids)
            ratio = values[:, i:i+1] / baseline
            solver.set_geoms_friction_ratio(ratio.contiguous(), ids, rows)


def apply_sampled_properties(world, sample, rows):
    """Apply scene object shorthands, independently for every built variant."""
    values = sample.values
    assets = list((obj.name, values[obj.name]) for obj in world.scene.objects if obj.name in values)
    for slot in world.scene.slots:
        for name, data in values.get(slot.name, {}).get("choices", {}).items():
            assets.append((slot_asset_key(slot.name, name), data))
    for name, data in assets:
        bind = world._rigids.get(name)
        if bind is None:
            continue
        if "scale" in data and world._scale(name, data) != world._build_scales[name]:
            raise ValueError(f"Genesis object {name!r} needs a full reload to change scale")
        if "restitution" in data and (world._array(data["restitution"]) != 0).any():
            raise ValueError(f"{name!r}: {_RIGID_RESTITUTION}")
        if "mass" in data:
            bind.native.set_mass(world._array(data["mass"]), rows)
        if "friction" in data:
            _set(bind, "friction", world._array(data["friction"])[:, None].expand(-1, len(bind.links)), rows)
