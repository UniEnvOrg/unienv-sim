"""Batched reads and writes for shared, free, single-link MJWarp park slots."""

import numpy as np
import torch
import warp as wp

from unienv_sim.state import fields as f
from unienv_sim.state.kinematics import rotate


def groups(world):
    return {name: RigidSlot(world, name, parts) for name, parts in world._slots.items()
            if world.slot_modes[name] == "park" and name not in world.split_slots
            and all(p.present and not p.fixed and not p.virtual and len(p.ir.links) == 1
                    and not (p.ir.joints or p.ir.actuators or p.ir.tendons or p.ir.couplings or p.ir.loop_closures)
                    and p.values.keys() == {f.ROOT_POSE, f.ROOT_TWIST} for p in parts)}


class RigidSlot:
    def __init__(self, world, name, parts):
        self.choice = world._choices[name]
        self.indices = torch.arange(len(parts), device=world.device)
        self.bodies = world._tensor([(p.root, p.index.native_body_ids[0]) for p in parts], torch.long)
        self.q = world._tensor([p.qroot for p in parts], torch.long)[:, None] + torch.arange(7, device=world.device)
        self.v = world._tensor([p.vroot for p in parts], torch.long)[:, None] + torch.arange(6, device=world.device)
        self.parking = torch.cat([p.parking for p in parts])
        # Keep the step graph, render, per-choice writes and native checkpoint
        # on views of the same buffers. Rebind before graph capture.
        self.active = torch.stack([p.active for p in parts], 1)
        self.saved = {key: torch.stack([p.values[key] for p in parts], 1) for key in (f.ROOT_POSE, f.ROOT_TWIST)}
        self.park_q = torch.zeros_like(self.saved[f.ROOT_POSE])
        for i, p in enumerate(parts):
            p.active = self.active[:, i]
            for key, values in self.saved.items():
                p.values[key] = values[:, i]
            p.park_q = wp.from_torch(self.park_q[:, i])
            p.park_args = (wp.from_torch(p.active), *p.park_args[1:3], p.park_q)

        # Flatten the variable number of geoms and materials per choice once.
        self.columns = []
        self._bind(world, wp.to_torch(world._model.geom_margin),
                   [(world._tensor(p.gids, torch.long), p.active_margin) for p in parts], -1e8)
        if "render" in world.roles:
            for key, ids, alpha in (("geom_rgba", "draw_unmat", "geom_alpha"), ("mat_rgba", "draw_mat", "mat_alpha")):
                if key in world._render_views:
                    self._bind(world, world._render_views[key][..., 3],
                               [(getattr(p, ids), getattr(p, alpha)) for p in parts], 0.)

    def _bind(self, world, dest, columns, off):
        present = [(i, ids, values) for i, (ids, values) in enumerate(columns) if ids is not None and len(ids)]
        if present:
            owner = world._tensor(np.repeat([i for i, _, _ in present], [len(ids) for _, ids, _ in present]))
            self.columns.append((dest, torch.cat([ids for _, ids, _ in present]), owner,
                                 torch.cat([value for _, _, value in present]), off))

    def gather(self, world, rows):
        # Free joint pose is already in the post-step kinematics buffer. Only
        # rotate the selected velocity. _pack_state masks the empty-row alias.
        ids = world._all_rows if isinstance(rows, slice) else rows
        choice = self.choice[rows]
        i = choice.clamp(0, len(self.indices) - 1)
        # The fixed child may have its quaternion renormalized independently.
        poses = world._poses[ids[:, None], self.bodies[i]]
        pose = poses[:, 0]
        v = world._data_view("qvel")[ids[:, None], self.v[i]]
        twist = torch.cat((v[:, :3], rotate(pose[:, 3:], v[:, 3:], world.backend)), 1)
        return {f.SLOT_CHOICE: choice, f.ROOT_POSE: pose, f.BODY_POSE: poses[:, 1:], f.ROOT_TWIST: twist}

    def scatter(self, world, rows, chosen, patch):
        # Even a complete switch must save the outgoing choice at its last
        # live pose for checkpoints. Never read the K individual bodies.
        live = self.gather(world, rows)
        selected = chosen[:, None] == self.indices
        outgoing = self.active[rows, :, None]
        for key, saved in self.saved.items():
            previous = torch.where(outgoing, live[key][:, None], saved[rows])
            saved[rows] = torch.where(selected[..., None], patch.get(key, live[key])[:, None], previous)
        self.choice[rows] = chosen
        self.active[rows] = selected
        pose = patch.get(f.ROOT_POSE, live[f.ROOT_POSE])
        twist = patch.get(f.ROOT_TWIST, live[f.ROOT_TWIST])
        inv = torch.cat((pose[:, 3:4], -pose[:, 4:]), 1)
        v = torch.cat((twist[:, :3], rotate(inv, twist[:, 3:], world.backend)), 1)
        q = torch.where(selected[..., None], pose[:, None], self.parking)
        self.park_q[rows] = q
        ids = world._all_rows if isinstance(rows, slice) else rows
        world._data_view("qpos")[ids[:, None, None], self.q] = q
        world._data_view("qvel")[ids[:, None, None], self.v] = torch.where(selected[..., None], v[:, None], 0.)
        for dest, columns, owner, values, off in self.columns:
            dest[ids[:, None], columns] = torch.where(selected[:, owner], values, off)
