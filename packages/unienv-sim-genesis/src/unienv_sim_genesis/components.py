"""Portable rigid contact and body properties backed by the Genesis solver."""
import re

import torch

from unienv_interface.space import BoxSpace, DictSpace
from unienv_interface.space.space_utils.metadata_utils import proprio_metadata
from unienv_sim.components.contracts import Contact as ContactContract, BodyProperties as BodyPropertiesContract
from unienv_sim.state.layout import slot_asset_key


class Contact(ContactContract):
    after_reload_priorities = {0}

    def __init__(self, world, name, entity, bodies=None, *, points=0):
        self.world, self.name, self.entity, self.bodies = world, name, entity, bodies
        if type(points) is not int or points < 0:
            raise ValueError("Genesis Contact points must be a nonnegative per-body capacity")
        self.max_points = points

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
        dtype = self.world.state_space[self.entity]["root_pose"].dtype
        body_names = [names[i] for i in self._ids]
        shape = (self.world.batch_size, len(self._ids))
        spaces = {"net_force": BoxSpace(self.backend, low=-float("inf"), high=float("inf"), shape=(*shape, 3),
            dtype=dtype, device=self.device, metadata=proprio_metadata(frame="world", body_names=body_names, units=["N"] * 3))}
        if self.max_points:
            self.world._observe_contact_points = True
            spaces["points"] = BoxSpace(self.backend, low=-float("inf"), high=float("inf"),
                shape=(*shape, self.max_points, 6), dtype=dtype, device=self.device,
                metadata=proprio_metadata(frame="link", body_names=body_names, units=["m"] * 3 + ["1"] * 3,
                    order=["x", "y", "z", "nx", "ny", "nz"], normal="towards body", padding="nan"))
        self.observation_space = DictSpace(self.backend, spaces, device=self.device)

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
        output = {"net_force": forces}
        if self.max_points:
            output["points"] = self._points(rows)
        return output

    def _points(self, rows):
        from ._rigid import rotate

        world, cap = self.world, self.max_points
        data = world._contact_points_snapshot
        out = world._zeros((len(rows), len(self._ids), cap, 6)).fill_(float("nan"))
        if data is None or data["link_a"].shape[1] == 0:
            return out
        for bind, select in world._bindings(self.entity, rows):
            chosen = rows[select]
            if not len(chosen):
                continue
            local = bind.body_ids[self._ids]
            ids = local + bind.native.link_start
            a, b = (data[f"link_{k}"][chosen, None] == ids[None, :, None] for k in ("a", "b"))
            hits = (a | b) & world._valid_contacts[chosen, None, None]
            if bind.last_parked is not None:
                hits &= ~bind.last_parked[chosen, None, None]
            # Preserve deterministic collider order up to the declared cap.
            count = min(cap, hits.shape[-1])
            indices = torch.arange(hits.shape[-1], device=hits.device)
            idx = torch.where(hits, indices, hits.shape[-1]).topk(count, largest=False).values
            valid = idx < hits.shape[-1]
            idx = idx.clamp(max=hits.shape[-1] - 1)
            normals = data["normal"][chosen[:, None, None], idx]
            normals = torch.where(a.gather(-1, idx)[..., None], normals, -normals)
            pos = data["position"][chosen[:, None, None], idx]
            parent = world._contact_points_poses[bind][chosen][:, self._ids]
            q = torch.cat((parent[..., 3:4], -parent[..., 4:]), -1)[:, :, None].expand(-1, -1, count, -1)
            packed = torch.cat((rotate(q, pos - parent[..., None, :3]), rotate(q, normals)), -1)
            out[select, :, :count] = packed.masked_fill(~valid[..., None], float("nan"))
        return out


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
        if "scale" in data and world._scale(name, data) != world._built_asset_scales[name]:
            raise ValueError(f"Genesis object {name!r} needs a full reload to change scale")
        if "restitution" in data and (world._array(data["restitution"]) != 0).any():
            raise ValueError(f"{name!r}: {_RIGID_RESTITUTION}")
        if "mass" in data:
            bind.native.set_mass(world._array(data["mass"]), rows)
        if "friction" in data:
            _set(bind, "friction", world._array(data["friction"])[:, None].expand(-1, len(bind.links)), rows)


def apply_sampled_overrides(world, sample, rows):
    import numpy as np
    from scipy.spatial.transform import Rotation
    from unienv_sim.assets.runtime_overrides import checked_draw, inertia_tensor

    solver = world.native.rigid_solver
    writes = []
    for key, bind in world._rigids.items():
        contacts = {}
        for binding, draws in world.sampled_overrides(sample, key):
            if binding.field == "default_position":
                continue
            value = checked_draw(binding, draws, key)
            if binding.scope == "geom":
                name = binding.target.rsplit("/", 1)[0]
                contacts.setdefault(name, []).append((binding, value))
            else:
                writes.append((key, bind, binding, value))
        for name, entries in contacts.items():
            # Native convexification is allowed to merge pieces. Only a link-wide
            # value stays well-defined without stable per-source geom IDs.
            authored = next(link for link in bind.ir.links if link.name == name)
            if len(entries) != len(authored.collisions) or len({b.source for b, _ in entries}) != 1:
                raise ValueError(f"Genesis cannot combine sampled link.friction with partial geom patches on {key!r}/{name}")
            binding, value = entries[0]
            writes.append((key, bind, binding, value))
    for key, bind, binding, value in sorted(writes, key=lambda item: item[2].field != "mass"):
        scope, target, field = binding.scope, binding.target, binding.field
        if scope == "link":
            link = bind.native.get_link(target)
            ids = (link.idx,)
            if link.desc.mass <= 0:
                raise ValueError(f"Genesis sampled link.{field} on {key!r}/{target} requires an inertial link")
            scale = world._built_asset_scales[key]
            if field == "mass":
                solver.set_links_mass(world._array(value[:, None] * scale**3), bind.ids(ids), rows,
                                      scale_inertia=binding.scale_inertia)
            elif field == "com":
                solver.set_links_COM(world._array(value[:, None] * scale), ids, rows)
            else:
                frame = Rotation.from_quat(np.asarray(link.desc.inertial_quat)[[1, 2, 3, 0]]).as_matrix()
                tensor = frame.T @ inertia_tensor(value) @ frame
                solver.set_links_inertia(world._array(tensor[:, None] * scale**5), ids, rows)
        elif scope == "geom":
            link = bind.native.get_link(target.rsplit("/", 1)[0])
            ids = bind.ids([g.idx for g in link.geoms])
            if not len(ids):
                raise ValueError(f"Genesis sampled link.friction on {key!r}/{link.name} has no native collider")
            baseline = solver.get_geoms_friction(ids).clamp(min=torch.finfo(torch.float32).tiny)
            ratio = world._array(value[:, None]) / baseline
            solver.set_geoms_friction_ratio(ratio.contiguous(), ids, rows)
        elif scope == "joint":
            ids = bind.joint_dofs[target]
            native = {"damping": "damping", "armature": "armature", "friction": "frictionloss"}[field]
            getattr(bind.native, f"set_dofs_{native}")(world._array(value[:, None]).expand(-1, len(ids)).contiguous(), ids, rows)
        else:
            for i, actuator in enumerate(bind.ir.actuators):
                if actuator.joint == target:
                    bind.set_sampled_drive(i, field, world._array(value), rows)

    for bind in {bind for _, bind, entry, _ in writes if entry.field in {"velocity_limit", "ctrl_range"}}:
        # Validate after applying both sampled fields: the new pair may be
        # valid even though one new field with the old other one was not.
        bind.validate_sampled_bounds(rows)
