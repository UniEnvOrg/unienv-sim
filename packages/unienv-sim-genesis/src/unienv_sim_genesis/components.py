"""Portable rigid contact and body properties backed by the Genesis solver."""

from __future__ import annotations

import re
from collections.abc import Sequence

import genesis as gs
import numpy as np
import torch
from scipy.spatial.transform import Rotation
from unienv_interface.space import BoxSpace, DictSpace
from unienv_interface.space.space_utils.metadata_utils import proprio_metadata
from unienv_sim.assets.runtime_overrides import checked_draw, inertia_tensor
from unienv_sim.components.contracts import BodyProperties as BodyPropertiesContract
from unienv_sim.components.contracts import Contact as ContactContract
from unienv_sim.components.contracts import (
    refuse_contact_partner,
    select_contact_bodies,
)
from unienv_sim.scene import NativeElement
from unienv_sim.state.layout import slot_asset_key
from unienv_sim.world._runtime_writes import bind_property_writers, body_property_writer

from ._checkpoint import SolvedReading
from ._rigid import rotate

Mask = torch.Tensor | np.ndarray | list[bool] | None


def _body_indices(names, selectors):
    select = set()
    selectors = names if selectors is None else selectors
    for pattern in (selectors,) if isinstance(selectors, str) else selectors:
        matches = [i for i, name in enumerate(names) if name == pattern or re.fullmatch(pattern, name)]
        if not matches:
            raise ValueError(f"Unknown Genesis contact body {pattern!r}")
        select.update(matches)
    return sorted(select)


class Contact(ContactContract):
    """Expose per-link net contact forces and optional body-local points."""

    after_reload_priorities = frozenset({0})

    def __init__(self, world, name, entity, bodies=None, *, points=0, native_force=False, partner=None):
        super().__init__(world, name, entity, bodies, partner=partner)
        if self.partner is not None and native_force:
            refuse_contact_partner(world.backend_name, name,
                                   "Genesis partner filtering uses the solver contact query; omit native_force")
        if type(points) is not int or points < 0:
            raise ValueError("Genesis Contact points must be a nonnegative per-body capacity")
        self.max_points = points
        self._force_element = None
        if type(native_force) is not bool:
            raise ValueError("Genesis Contact native_force must be boolean")
        if native_force:
            if (world.scene_frozen or world.scene.deformables or world.scene.slots
                    or not any(obj.name == entity for obj in (*world.scene.objects, *world.scene.robots))):
                from unienv_sim.errors import unsupported

                from ._asset_parity import PHYSICS_ADAPTER_RULES

                raise unsupported(PHYSICS_ADAPTER_RULES, "physics.genesis.native_contact_layout", f"component/{name}",
                                  "Genesis native ContactForce needs a build-time ordinary rigid entity without slots or deformables",
                                  consumer="genesis:physics", role="physics")
            self._force_element = f"_contact_{name.encode().hex()}"
            element = NativeElement(self._force_element, "genesis:physics", "sensor", {
                "type": "contact_component", "entity": entity,
                "bodies": bodies if bodies is None or isinstance(bodies, str) else list(bodies),
            })
            if element not in world.scene.native_elements:
                world.scene.add_native_element(element, owner=self)

    def after_reload(self, *, priority: int = 0, mask: Mask = None) -> None:
        names = self.world.index[self.entity].body_names
        self._ids = _body_indices(names, self.bodies)
        self._native_force = self.world.native_element(self._force_element) if self._force_element else None
        self.world._captures.add_contact(self)
        self._forces = {}
        self._observed_links = {bind: (bind.body_ids[self._ids], bind.body_ids[self._ids] + bind.native.link_start,
                                       tuple(bind.links[i].idx for i in self._ids))
                                for bind, _ in self.world._bindings(self.entity, self.world._rows(None))}
        if self.partner is not None:
            other, bodies = self.partner
            self._contact_bind = self.world._rigids[self.entity]
            self._partner_bind = self.world._rigids[other]
            other_names = self.world.index[other].body_names
            other_ids = [other_names.index(b) for b in select_contact_bodies(other, other_names, bodies)]
            self._partner_links = self.backend.asarray([self._partner_bind.links[i].idx for i in other_ids],
                                                       dtype=self.backend.int32, device=self.device)
        dtype = self.world.state_space[self.entity]["root_pose"].dtype
        body_names = [names[i] for i in self._ids]
        shape = (self.world.batch_size, len(self._ids))
        spaces = {"net_force": BoxSpace(self.backend, low=-float("inf"), high=float("inf"), shape=(*shape, 3),
            dtype=dtype, device=self.device, metadata=proprio_metadata(frame="world", body_names=body_names, units=["N"] * 3))}
        if self.max_points:
            self._snapshot = None
            spaces["points"] = BoxSpace(self.backend, low=-float("inf"), high=float("inf"),
                shape=(*shape, self.max_points, 6), dtype=dtype, device=self.device,
                metadata=proprio_metadata(frame="link", body_names=body_names, units=["m"] * 3 + ["1"] * 3,
                    order=["x", "y", "z", "nx", "ny", "nz"], normal="towards body", padding="nan"))
        self.observation_space = DictSpace(self.backend, spaces, device=self.device)
        self._native_sample = None
        if self._native_force is not None:
            self._native_sample = SolvedReading(self.world, self._force_element, (*shape, 3),
                                                self._read_native_force, dtype=dtype)

    def _read_native_force(self):
        names = self.world.index[self.entity].body_names
        if self._ids:
            return torch.stack([self._native_force[names[i]].read_ground_truth() for i in self._ids], dim=1)
        return self.world._zeros((self.world.batch_size, 0, 3))

    def get_observation(self, mask: Mask = None) -> dict[str, torch.Tensor]:
        rows = self.world._rows(mask)
        forces = self._unfiltered_forces(rows) if self.partner is None else self._read_partner_forces(rows)
        output = {"net_force": forces}
        if self.max_points:
            output["points"] = self._points(rows)
        return output

    def _read_partner_forces(self, rows):
        xp = self.backend
        force = self._forces.get(self._contact_bind)
        if force is None:
            force = self._partner_forces(self._contact_bind)
        forces = 0. if force is None else force[rows]
        valid = self.world._valid_contacts[rows, None, None]
        return xp.broadcast_to(xp.where(valid, forces, float("nan")), (len(rows), len(self._ids), 3))

    def _unfiltered_forces(self, rows):
        if (rows is self.world._rows(None) and self._native_force is None and not self.world._has_park
                and self.entity not in self.world._owner and self.entity not in self.world.slot_specs):
            bind = self.world._rigids[self.entity]
            force = self._forces.get(bind)
            if force is None:
                sample = bind.native.get_links_net_contact_force()
                if sample is not None:
                    force = sample[:, self._observed_links[bind][0]]
                else:  # No force sample before the first solve.
                    force = self.world._zeros((len(rows), len(self._ids), 3))
            return torch.where(self.world._valid_contacts[:, None, None], force, float("nan"))
        forces = self.world._zeros((len(rows), len(self._ids), 3))
        for bind, selector in self.world._bindings(self.entity, rows):
            chosen = rows[selector]
            if len(chosen):
                local = bind.body_ids[self._ids]
                snapshot = self._forces.get(bind)
                if self._native_force is not None and len(self._ids):
                    directions = self._native_sample()[chosen]
                    force = rotate(bind.native.get_links_quat(tuple(int(i) for i in local), envs_idx=chosen), directions)
                else:
                    if snapshot is None:
                        force = bind.native.get_links_net_contact_force(envs_idx=chosen)
                        if force is None:  # Genesis has no force sample before its first solve.
                            continue
                        force = force[:, local]
                    else:
                        force = snapshot[chosen]
                if bind.last_parked is not None:
                    force = torch.where(bind.last_parked[chosen, None, None], 0.0, force)
                forces[selector] = force
        forces[~self.world._valid_contacts[rows]] = float("nan")
        return forces

    def _partner_forces(self, bind):
        data = bind.native.get_contacts(with_entity=self._partner_bind.native, is_padded=True)
        if data is None or data["force_a"] is None:
            return None
        xp = self.backend
        # Resolve exact canonical link IDs at build, then select forces for
        # both orientations of each contact (including intra-entity contacts).
        observed = self._observed_links[bind][1]
        valid = data["valid_mask"]

        def reduce(side, other):
            links = data[f"link_{side}"][:, None, :]
            target = data[f"link_{other}"][:, :, None]
            hits = xp.any(target == self._partner_links, axis=-1) & valid
            weights = (links == observed[None, :, None]) & hits[:, None]
            return xp.sum(xp.where(weights[..., None], data[f"force_{side}"][:, None], 0.), axis=2)

        return reduce("a", "b") + reduce("b", "a")

    def clear_force_snapshot(self):
        self._forces.clear()

    def capture_forces(self):
        if self._native_force is not None:
            return
        for bind, (local, _, _) in self._observed_links.items():
            if self.partner is None:
                if (force := bind.native.get_links_net_contact_force()) is not None:
                    self._forces[bind] = force[:, local]
            elif (force := self._partner_forces(bind)) is not None:
                self._forces[bind] = force

    def capture_points(self, data, valid):
        """Retain capped contacts for the observed bodies before a park clears native buffers."""
        if data is None:
            self._snapshot = None
            return
        out = self.world._zeros((self.world.batch_size, len(self._ids), self.max_points, 6)).fill_(float("nan"))
        count = min(self.max_points, data["link_a"].shape[1])
        if count:
            rows = self.world._rows(None)
            order = torch.arange(data["link_a"].shape[-1], device=out.device)
            for bind, select in self.world._bindings(self.entity, rows):
                _, ids, indices = self._observed_links[bind]
                a, b = (data[f"link_{k}"][:, None] == ids[None, :, None] for k in ("a", "b"))
                hits = (a | b) & valid[:, None]
                if bind.last_parked is not None:
                    hits &= ~bind.last_parked[:, None, None]
                idx = torch.where(hits, order, len(order)).topk(count, largest=False).values
                live = idx < len(order)
                idx = idx.clamp(max=len(order) - 1)
                normals = data["normal"][rows[:, None, None], idx]
                normals = torch.where(a.gather(-1, idx)[..., None], normals, -normals)
                points = data["position"][rows[:, None, None], idx]
                pos, q = bind.link_pose_columns(indices)
                inv = torch.cat((q[..., :1], -q[..., 1:]), -1)[:, :, None].expand(-1, -1, count, -1)
                packed = torch.cat((rotate(inv, points - pos[:, :, None]), rotate(inv, normals)), -1)
                out[:, :, :count] = torch.where((select[:, None, None] & live)[..., None], packed, out[:, :, :count])
        self._snapshot = out

    def _points(self, rows):
        if self._snapshot is None:
            return self.world._zeros((len(rows), len(self._ids), self.max_points, 6)).fill_(float("nan"))
        return torch.where(self.world._valid_contacts[rows, None, None, None], self._snapshot[rows], float("nan"))


_RIGID_RESTITUTION = ("Backend 'genesis' (Genesis 1.5) has no rigid-rigid restitution coefficient; "
                      "coup_restitution applies only to the legacy rigid/non-rigid coupler")


class BodyProperties(BodyPropertiesContract):
    """Read and write masked rigid mass and friction properties."""

    def __init__(self, world, name="body_properties"):
        self.world, self.name = world, name

    @staticmethod
    def _check(prop):
        if prop == "restitution":
            raise ValueError(_RIGID_RESTITUTION)
        if prop not in {"mass", "friction"}:
            raise ValueError(f"genesis BodyProperties does not support {prop!r}")

    def get(self, entity: str, prop: str, mask: Mask = None) -> torch.Tensor:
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

    @staticmethod
    def bind_writers(world):
        writers = bind_property_writers(world, BodyProperties(world)._write_enabled, cheap=("friction",), paid=("mass",))
        writers["restitution"] = lambda *_args: BodyProperties._check("restitution")
        return writers

    def set(self, entity: str, prop: str, values: torch.Tensor | np.ndarray | Sequence, mask: Mask = None) -> None:
        return body_property_writer(self.world, prop)(entity, values, mask)

    def _write_enabled(self, prop, entity, values, mask=None):
        rows = self.world._rows(mask)
        values = self.world._array(values)
        ir = self.world.asset_ir(entity)
        if values.shape != (len(rows), len(ir.links)):
            raise ValueError(f"Genesis BodyProperties expects ({len(rows)}, {len(ir.links)}) packed mass/friction values")
        for bind, select in self.world._bindings(entity, rows):
            chosen = rows[select]
            if len(chosen):
                _set(bind, prop, values[select], chosen)


def _get(bind, prop, rows):
    solver = bind.world.native.rigid_solver
    if prop == "mass":
        if solver.is_links_info_batched:
            return bind.native.get_links_mass(bind.body_ids, rows)
        ids = tuple(link.idx for link in bind.links)
        return solver.get_links_mass(ids).reshape(1, -1).expand(len(rows), -1)
    columns = []
    for link in bind.links:
        ids = bind.ids([geom.idx for geom in link.geoms])
        if len(ids):
            coeff = solver.get_geoms_friction(ids) * solver.get_geoms_friction_ratio(ids, rows)
            columns.append(coeff.mean(dim=-1))
        else:
            columns.append(torch.full((len(rows),), float("nan"), dtype=gs.tc_float, device=rows.device))
    return torch.stack(columns, dim=-1)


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


def apply_sampled_properties(world, sample, rows, *, build=False):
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
        if "mass" in data:
            if (name, "mass") in world._dynamic_properties or world._reset_fixed_mass:
                bind.native.set_mass(world._array(data["mass"]), rows)
            elif build:
                bind.native.set_mass(float(data["mass"][0]))
        if "friction" in data:
            _set(bind, "friction", world._array(data["friction"])[:, None].expand(-1, len(bind.links)), rows)


def apply_sampled_overrides(world, sample, rows):
    solver = world.native.rigid_solver
    writes = []
    for key, bind in world._rigids.items():
        for binding, draws in world.sampled_overrides(sample, key):
            if binding.field != "default_position":
                writes.append((key, bind, binding, checked_draw(binding, draws, key)))
    for key, bind, binding, value in sorted(writes, key=lambda item: item[2].field != "mass"):
        scope, target, field = binding.scope, binding.target, binding.field
        if scope == "link":
            link = bind.native.get_link(target)
            ids = (link.idx,)
            if link.desc.mass <= 0:
                raise ValueError(f"Genesis sampled link.{field} on {key!r}/{target} requires an inertial link")
            scale = world.built_asset_scales[key]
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
            ids = bind.ids([g.idx for g in link.geoms if g.desc.mesh.metadata.get("unienv_collision") == target])
            if not len(ids):
                raise ValueError(f"Genesis sampled friction on {key!r}/{target} has no unambiguous native collider")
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
