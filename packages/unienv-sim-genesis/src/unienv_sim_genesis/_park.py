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


class ParkPlan:
    def __init__(self):
        self.bounds = None
        self._plans = {}
        self._target = None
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
        for name, *_ in groups:
            self._plans[name] = None

    def _prepare(self, world):
        if self._target is not None and all(p is not None for p in self._plans.values()):
            return
        ids, _, groups, _ = self.bounds
        for name, plan in self._plans.items():
            if plan is not None:
                continue
            choices = world._choices[name]
            rows = world._rows(None)
            self._plans[name] = [
                (i, world._rigids[slot_asset_key(name, obj.name)], inactive, world.slot_parking_pose(name, i, len(inactive)))
                for i, obj in enumerate(world.slot_specs[name].choices) if len(inactive := rows[choices != i])]
        # Structural assignment is updated outside the hot path; reuse the
        # full per-link bounds until a portable slot switch changes a row.
        target = world._zeros((world.batch_size, len(ids), 3))
        for name, choice, cols, park in groups:
            target[:, cols] = torch.where((world._choices[name] == choice)[:, None, None], 0., park)
        self._target = target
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
        if self._batch is not None:
            qs, dofs, slices = self._batch
            solver = world._scene.rigid_solver
            qpos, velocity = solver.get_qpos(qs), solver.get_dofs_velocity(dofs)
            for bind, rows, pose, qslice, vslice in slices:
                if len(bind.qs):
                    pose = torch.cat((pose, bind.saved[f.JOINT_POS][rows]), dim=-1)
                qpos[rows, qslice] = pose
                velocity[rows, vslice] = 0.
            solver.set_dofs_velocity(velocity, dofs, skip_forward=True)
            solver.set_qpos(qpos, qs)
            return
        for plan in self._plans.values():
            for _, bind, rows, pose in plan:
                bind.repin(rows, pose)

    def check(self, world):
        if self.bounds is None:
            return
        self._prepare(world)
        ids, radii, _, planes = self.bounds
        if not len(ids):
            return
        solver = world._scene.rigid_solver
        pos = solver.get_links_pos(ids)
        bounded = ((pos - self._target).abs().amax(-1) + radii < _PARK_ENVELOPE).all()
        if len(planes):
            quat = solver.get_geoms_quat(planes)
            normal = rotate(quat, quat.new_tensor((0., 0., 1.)).expand_as(quat[..., :3]))
            position = solver.get_geoms_pos(planes)
            planes_valid = ((normal[..., :2].abs() < 1e-6).all() & (normal[..., 2] > 0.).all()
                            & (position.abs() < _PARK_ENVELOPE).all())
            # Merge both predicates so successful CUDA steps synchronize only once.
            if not bool(bounded & planes_valid):
                if not bool(bounded):
                    raise ValueError(f"Genesis park safety envelope exceeded ({_PARK_ENVELOPE:g} m around the scene or park pose); use reload")
                raise ValueError("Genesis park slots require horizontal upward-facing infinite planes near the scene; use reload")
        elif not bool(bounded):
            raise ValueError(f"Genesis park safety envelope exceeded ({_PARK_ENVELOPE:g} m around the scene or park pose); use reload")
