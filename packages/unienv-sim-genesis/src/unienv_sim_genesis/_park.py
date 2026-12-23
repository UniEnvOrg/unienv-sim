"""Park-slot collision safety, bounds and cached native repins."""

import genesis as gs
import numpy as np
import torch

from unienv_sim.state import fields as f
from unienv_sim.state.layout import slot_asset_key

from ._rigid import rotate


# The solver has no per-row geom masks. Reject out-of-envelope scenes rather
# than treating distant geometry as exactly disabled. Radii conservatively
# bound the cooked collision and render geometry about each native link.
_PARK_ENVELOPE = 1e4
_PARK_HEIGHT = 1e6


def _columns(ids, width):
    # Only exact native-order intervals can avoid the solver's last-occurrence
    # reduction for indexed writes. Never include an unrelated coordinate.
    start, stop = ids[0], ids[-1] + 1
    if ids != tuple(range(start, stop)):
        return ids
    return None if (start, stop) == (0, width) else slice(start, stop)


class _FreeSlot:
    """A rectangular selection of K passive, single-link free bodies."""

    def __init__(self, world, name, members):
        self.solver = world.native.rigid_solver
        self.k = len(members)
        self.links = _columns(tuple(b.root.idx for b in members), self.solver.n_links)
        self.qs = _columns(tuple(q for b in members for q in b._park_columns), self.solver.n_qs)
        self.dofs = _columns(tuple(v for b in members for v in range(b.native.dof_start, b.native.dof_end)),
                             self.solver.n_dofs)
        self.ids = torch.arange(self.k, device=world.device)
        self.pose = torch.cat([world.slot_parking_pose(name, i, 1) for i in range(self.k)])
        self.parked = torch.zeros((world.batch_size, self.k), dtype=torch.bool, device=world.device)
        self.saved_pose, self.saved_twist = self._state(None)
        for i, b in enumerate(members):
            b.last_parked = self.parked[:, i]
            b.saved = {f.ROOT_POSE: self.saved_pose[:, i], f.BODY_POSE: self.saved_pose[:, i:i + 1],
                       f.ROOT_TWIST: self.saved_twist[:, i]}

    def _state(self, rows):
        pos = self.solver.get_links_pos(self.links, rows, relative=True)
        quat = self.solver.get_links_quat(self.links, rows, relative=True)
        vel = self.solver.get_dofs_velocity(self.dofs, rows).reshape(-1, self.k, 6)
        return torch.cat((pos, quat), -1), torch.cat((vel[..., :3], rotate(quat, vel[..., 3:])), -1)

    def read(self, alias, choices, rows):
        pose, twist = self._state(None)
        live = ((choices >= 0) & (choices < self.k))[:, None]
        index = (rows, choices.clamp(0, self.k - 1))
        alias[f.ROOT_POSE] = torch.where(live, pose[index], alias[f.ROOT_POSE])
        alias[f.ROOT_TWIST] = torch.where(live, twist[index], alias[f.ROOT_TWIST])
        alias[f.BODY_POSE][:, 0] = alias[f.ROOT_POSE]

    def write(self, rows, chosen, patch):
        # Core completes shared-layout switches from the outgoing pose and
        # twist. A partial edit without a switch keeps the other world fields.
        envs = None if len(rows) == len(self.parked) else rows
        index = slice(None) if envs is None else rows
        pose, twist = self._state(envs)
        inactive = chosen[:, None] != self.ids
        capture = (inactive & ~self.parked[index])[..., None]
        self.saved_pose[index] = torch.where(capture, pose, self.saved_pose[index])
        self.saved_twist[index] = torch.where(capture, twist, self.saved_twist[index])
        self.parked[index] = inactive

        if f.ROOT_POSE in patch:
            pose = patch[f.ROOT_POSE][:, None]
        else:
            pose = self.solver.get_qpos(self.qs, envs).reshape(-1, self.k, 7)
        if f.ROOT_TWIST in patch:
            twist = patch[f.ROOT_TWIST][:, None]
        target = torch.where(inactive[..., None], self.pose, pose)
        self.solver.set_qpos(target.flatten(1), self.qs, envs)
        # Use the authored-link rotation after FK, like RigidBinding.write.
        q = self.solver.get_links_quat(self.links, envs, relative=True)
        omega = rotate(torch.cat((q[..., :1], -q[..., 1:]), -1), twist[..., 3:])
        v = torch.cat((twist[..., :3].expand_as(omega), omega), -1)
        self.solver.set_dofs_velocity(v.masked_fill(inactive[..., None], 0.).flatten(1), self.dofs, envs)

    def repin(self, choices):
        inactive = (choices[:, None] != self.ids)[..., None]
        q = self.solver.get_qpos(self.qs).reshape(-1, self.k, 7)
        v = self.solver.get_dofs_velocity(self.dofs).reshape(-1, self.k, 6)
        self.solver.set_dofs_velocity(v.masked_fill(inactive, 0.).flatten(1), self.dofs)
        self.solver.set_qpos(torch.where(inactive, self.pose, q).flatten(1), self.qs)


class ParkPlan:
    def __init__(self):
        self.bounds = None
        self.free = {}
        self._plans = {}
        self._batch = None

    def invalidate(self, name):
        if name in self._plans:
            self._plans[name] = None

    def bind(self, world):
        ids, radii, groups, planes = [], [], {}, []
        variant = {slot_asset_key(slot.name, obj.name): (slot.name, i)
                   for slot in world.scene.slots if world.slot_modes[slot.name] == "park"
                   for i, obj in enumerate(slot.choices)}
        for key, bind in world._rigids.items():
            for link in bind.native.links:
                radius = 0.
                for geom in link.geoms:
                    if geom.type == gs.GEOM_TYPE.PLANE:
                        planes.append(geom.idx)
                    else:
                        radius = max(radius, np.linalg.norm(geom.desc.mesh.verts, axis=-1).max(initial=0.)
                                     + np.linalg.norm(geom.desc.pos))
                for geom in link.vgeoms:
                    radius = max(radius, np.linalg.norm(geom.desc.vmesh.verts, axis=-1).max(initial=0.)
                                 + np.linalg.norm(geom.desc.pos))
                if not np.isfinite(radius) or radius >= _PARK_ENVELOPE:
                    raise ValueError(f"Genesis park link {key}/{link.name}: geometry is outside the {_PARK_ENVELOPE:g} m safety envelope")
                group = variant.get(key)
                if group is not None:
                    groups.setdefault(group, []).append(len(ids))
                ids.append(link.idx)
                radii.append(radius)
        t = lambda values: torch.as_tensor(values, device=world.device, dtype=torch.long)
        groups = [(name, choice, cols, world.slot_parking_pose(name, choice, 1)[0, :3])
                  for (name, choice), cols in groups.items()]
        self.bounds = t(ids), world._array(radii), groups, t(planes)
        for name in dict.fromkeys(name for name, *_ in groups):
            members = [world._rigids[slot_asset_key(name, obj.name)] for obj in world.slot_specs[name].choices]
            # K >= 2 guarantees at least one inactive body in *every* row:
            # the bulk setters cannot invalidate additional rows' contacts.
            if (world.device.type == "cuda" and not world.native.options.rigid.use_hibernation
                    and not world.native.options.sim.requires_grad and name not in world.split_slots
                    and len(members) >= 2 and all(len(b.links) == 1 and not b.targets
                        and len(b.root_dofs) == b.native.n_dofs == 6 and len(b.root_qs) == 7 for b in members)):
                self.free[name] = _FreeSlot(world, name, members)
            else:
                self._plans[name] = None

    def _prepare(self, world):
        if all(p is not None for p in self._plans.values()):
            return
        for name, plan in self._plans.items():
            if plan is not None:
                continue
            choices = world._choices[name]
            rows = world._rows(None)
            self._plans[name] = [
                (i, world._rigids[slot_asset_key(name, obj.name)], inactive, world.slot_parking_pose(name, i, len(inactive)))
                for i, obj in enumerate(world.slot_specs[name].choices) if len(inactive := rows[choices != i])]
        # Only combine repins if every row was going to have its contacts
        # invalidated anyway, and no unrelated body can be woken. Read/write
        # just the candidate coordinates through the public rigid solver API.
        entries = [item for plan in self._plans.values() for item in plan]
        self._batch = None
        if (world.device.type != "cuda" or world._scene.options.rigid.use_hibernation
                or world._scene.options.sim.requires_grad
                or not entries or not all(len(bind.root_dofs) for _, bind, _, _ in entries)
                or not any(sum(len(item[2]) for item in plan) >= world.batch_size for plan in self._plans.values())):
            return
        qs, dofs, slices = [], [], []
        for _, bind, rows, pose in entries:
            q_width = len(bind._park_columns)
            v_width = bind.native.n_dofs
            slices.append((bind, rows, pose, slice(len(qs), len(qs) + q_width), slice(len(dofs), len(dofs) + v_width)))
            qs.extend(bind._park_columns)
            dofs.extend(range(bind.native.dof_start, bind.native.dof_end))
        self._batch = tuple(qs), tuple(dofs), slices

    def repin(self, world):
        if self.bounds is None:
            return
        for name, group in self.free.items():
            group.repin(world._choices[name])
        self._prepare(world)
        if self._batch is not None:
            qs, dofs, slices = self._batch
            solver = world._scene.rigid_solver
            qpos, velocity = solver.get_qpos(qs), solver.get_dofs_velocity(dofs)
            for bind, rows, pose, qslice, vslice in slices:
                if len(bind.qs):
                    pose = torch.cat((pose, bind.saved[f.JOINT_POS][rows]), dim=-1)
                qpos[rows, qslice] = pose
                velocity[rows, vslice] = 0.
            solver.set_dofs_velocity(velocity, dofs)
            solver.set_qpos(qpos, qs)
            return
        for plan in self._plans.values():
            for _, bind, rows, pose in plan:
                bind.repin(rows, pose)

    def check(self, world):
        if self.bounds is None:
            return
        self._prepare(world)
        ids, radii, groups, planes = self.bounds
        if not len(ids):
            return
        solver = world._scene.rigid_solver
        pos = solver.get_links_pos(ids)
        target = world._zeros((world.batch_size, len(ids), 3))
        for name, choice, cols, park in groups:
            target[:, cols] = torch.where((world._choices[name] == choice)[:, None, None], 0., park)
        bounded = ((pos - target).abs().amax(-1) + radii < _PARK_ENVELOPE).all()
        if len(planes):
            quat = solver.get_geoms_quat(planes)
            normal = rotate(quat, quat.new_tensor((0., 0., 1.)).expand_as(quat[..., :3]))
            position = solver.get_geoms_pos(planes)
            planes_valid = ((normal[..., :2].abs() < 1e-6).all() & (normal[..., 2] > 0.).all()
                            & (position.abs() < _PARK_ENVELOPE).all())
            if not bool(bounded & planes_valid):
                if not bool(bounded):
                    raise ValueError(f"Genesis park safety envelope exceeded ({_PARK_ENVELOPE:g} m around the scene or park pose); use reload")
                raise ValueError("Genesis park slots require horizontal upward-facing infinite planes near the scene; use reload")
        elif not bool(bounded):
            raise ValueError(f"Genesis park safety envelope exceeded ({_PARK_ENVELOPE:g} m around the scene or park pose); use reload")
