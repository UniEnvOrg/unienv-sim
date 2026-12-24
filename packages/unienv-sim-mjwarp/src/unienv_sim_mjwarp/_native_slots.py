"""One MJWarp free body per rigid slot, with per-world compiled model rows."""
from collections import Counter
from typing import Any

import mujoco as mj
import numpy as np
import torch
import warp as wp
from unienv_sim.assets.exporters.mjcf import (
    DIRECT_RESTITUTION_IMPEDANCE,
    DIRECT_RESTITUTION_STIFFNESS,
    direct_restitution_damping,
)
from unienv_sim.errors import UnsupportedError
from unienv_sim.state import fields as f
from unienv_sim.world.build_report import SLOT_RULES
from unienv_sim_mujoco.components import apply_fixed_properties
from unienv_sim_mujoco.contacts import contact_geoms

from ._upstream import mjw
from .components import PROPERTY_FIELDS

_BODY = ('body_mass', 'body_inertia', 'body_ipos', 'body_iquat', 'body_gravcomp')
_GEOM = ('geom_dataid', 'geom_matid', 'geom_rgba', 'geom_size', 'geom_pos', 'geom_quat',
         'geom_aabb', 'geom_rbound', 'geom_margin', 'geom_gap', 'geom_friction', 'geom_solref',
         'geom_solimp', 'geom_surfacevel', 'geom_adhesion')
FIELDS = frozenset((*_BODY, *_GEOM))
_SHARED = ('type', 'contype', 'conaffinity', 'condim', 'priority', 'group')


def refuse(name, reason):
    detail = f"mjwarp: native slot {name!r}: {reason}; use mode='park'"
    item = SLOT_RULES.decide('slot.unsupported', f'slot/{name}', detail=detail,
                             subject=name, consumer='mjwarp:physics', role='physics')
    raise UnsupportedError(detail, items=[item])


def validate(parts):
    for part in parts:
        ir = part.ir
        if (part.fixed or len(ir.links) != 1 or ir.joints or ir.actuators or ir.tendons
                or ir.couplings or ir.loop_closures or ir.deformable_rest):
            refuse(part.slot, f'{part.key} must be one free rigid link without joints, tendons or equalities')


def _layout(m, parts):
    """Union by (non-batched signature, occurrence); never coerce a primitive to a mesh."""
    columns, representatives, layouts = {}, [], []
    for p in parts:
        counts, layout = Counter(), {}
        for g in p.gids:
            if m.geom_type[g] in (mj.mjtGeom.mjGEOM_PLANE, mj.mjtGeom.mjGEOM_HFIELD, mj.mjtGeom.mjGEOM_SDF):
                refuse(p.slot, f'{p.key} requires mesh or finite primitive geometry')
            signature = (*(getattr(m, 'geom_' + key)[g] for key in _SHARED), *m.geom_fluid[g])
            key = (signature, counts[signature])
            counts[signature] += 1
            if key not in columns:
                columns[key] = len(columns)
                representatives.append(g)
            layout[columns[key]] = g
        layouts.append(layout)
    if not columns:
        refuse(parts[0].slot, 'no geometry')
    # Keep real, finite primitive sizes even in holes. A zero rbound means plane!
    source = np.tile(representatives, (len(parts) + 1, 1))
    present = np.zeros_like(source, bool)
    for i, layout in enumerate(layouts):
        for j, g in layout.items():
            source[i, j], present[i, j] = g, True
    return source, present


def compress(world):
    """Compile all choices once before removing redundant trees, retaining their assets."""
    slots = {k: parts for k, parts in world._slots.items() if world.slot_modes[k] == 'native'}
    if not slots:
        return {}
    m = world._spec.compile()
    for p in world._parts.values():
        p.bind(m)
    apply_fixed_properties(world, m)
    return {name: NativeSlot(world._spec, m, parts) for name, parts in slots.items()}


class NativeSlot:
    def __init__(self, spec, model, parts):
        self.parts = parts
        first = parts[0]
        self.name = first.slot
        bids = [p.index.native_body_ids[0] for p in parts]
        source, self.present = _layout(model, parts)
        self.fluid = model.geom_fluid[source[-1]]
        for i, p in enumerate(parts):
            # Explicit pairs override the geom margins used to disable primitives.
            if np.isin(p.gids, np.r_[model.pair_geom1, model.pair_geom2]).any():
                refuse(self.name, f'{p.key} has explicit contact pairs')
            # The passive fluid kernel ignores both margins and mesh ids.
            if (model.opt.density or model.opt.viscosity) and self.fluid[~self.present[i], 0].any():
                refuse(self.name, f'{p.key} would leave unused fluid ellipsoids')
        # The last entry (choice -1) has a valid inertia but no visible/collidable shapes.
        self.host = {k: getattr(model, k)[[*bids, bids[0]]] for k in _BODY}
        self.host.update({k: getattr(model, k)[source] for k in _GEOM})
        missing = ~self.present
        for k, value in [('geom_dataid', -1), ('geom_matid', -1), ('geom_rgba', 0.),
                         ('geom_margin', -1.e8), ('geom_gap', 0.)]:
            self.host[k][missing] = value
        self.geom_names = [[model.geom(g).name if active else None for g, active in zip(row, valid)]
                           for row, valid in zip(source, self.present)]
        body = spec.body(first.body_name(first.ir.root))
        for j, g in enumerate(source[-1]):
            if j < len(first.gids):
                continue
            # A valid representative for MuJoCo's compiler. Keep it massless: the
            # inertia is that of the original asset, not that of the union.
            attrs = {key: int(getattr(model, 'geom_' + key)[g]) for key in _SHARED}
            if attrs['type'] == mj.mjtGeom.mjGEOM_MESH:
                attrs['meshname'] = model.mesh(model.geom_dataid[g]).name
            body.add_geom(name=f'{first.prefix}__variant{j}', size=model.geom_size[g], mass=0., **attrs)
        for p in parts[1:]:
            spec.delete(spec.body(p.wrapper))
            p.wrapper, p.prefix = first.wrapper, first.prefix
            p.root_name = p.ir.root if first.root_name else ''
            p.body_map = {p.ir.root: first.body_map.get(first.ir.root, first.ir.root)}

    def prepare_host(self, m):
        first = self.parts[0]
        self.bid, self.gids = first.index.native_body_ids[0], first.gids
        m.geom_fluid[self.gids] = self.fluid
        self.masks = m.geom_contype[self.gids], m.geom_conaffinity[self.gids]

    def probe(self, m, choice):
        # Scratch CPU model only. A mesh must keep a legal id in MuJoCo C.
        valid = self.present[choice]
        for k, table in self.host.items():
            if k in _BODY:
                getattr(m, k)[self.bid] = table[choice]
            else:
                getattr(m, k)[self.gids[valid]] = table[choice, valid]
        for dst, base in zip((m.geom_contype, m.geom_conaffinity), self.masks):
            dst[self.gids] = base * valid

    def bind(self, w):
        n = w.batch_size
        self.choice = w._choices[self.name]
        self.dirty = torch.ones_like(self.choice, dtype=torch.bool)
        self.active = self.choice[:, None] == torch.arange(len(self.parts), device=w.device)
        self.occupied = self.choice >= 0
        for p in self.parts:
            p.active = self.active[:, p.choice]
        first = self.parts[0]
        if w.slot_specs[self.name].allow_empty:
            first.park_q = wp.from_torch(w.slot_parking_pose(self.name, 0, n).contiguous())
            first.park_args = (wp.from_torch(self.occupied), wp.array(np.arange(first.qroot, first.qroot+7), dtype=int),
                               wp.array(np.arange(first.vroot, first.vroot+6), dtype=int), first.park_q)
            first.park_dim = 7
        varying = {field for p in self.parts for prop in PROPERTY_FIELDS if (p.key, prop) in w._dynamic_properties
                   for field in PROPERTY_FIELDS[prop]}
        self.tables = {}
        self.launches = []
        for k, raw in self.host.items():
            dest = wp.to_torch(getattr(w._model, k))
            table = w._tensor(raw, dest.dtype).unsqueeze(0)
            if k in varying:
                table = table.expand(n, *table.shape[1:]).clone()
            self.tables[k] = table
            offset = self.bid if k in _BODY else int(self.gids[0])
            first_col = offset * dest[0, 0].numel()
            src = table.flatten(2) if table.ndim > 2 else table.unsqueeze(-1)
            args = (wp.from_torch(self.choice), wp.from_torch(self.dirty), wp.from_torch(src),
                    wp.from_torch(dest.flatten(1)), first_col)
            self.launches.append(((n, src.shape[2]), args))

    def sample(self, w, p, prop, value, rows):
        if (p.key, prop) not in w._dynamic_properties:
            return
        i = p.choice
        if prop == 'mass':
            self.tables['body_mass'][rows, i] = value
            scale = value / float(self.host['body_mass'][i])
            self.tables['body_inertia'][rows, i] = scale[:, None] * w._tensor(self.host['body_inertia'][i], value.dtype)
        else:
            gids = contact_geoms(w._host, self.bid, prop, 'mjwarp')
            cols = np.flatnonzero(self.present[i] & np.isin(self.gids, gids))
            if not len(cols):
                raise ValueError(f'mjwarp: no contact geometry for {p.key!r}.{prop}')
            idx = w._tensor(cols, torch.long)
            if not isinstance(rows, slice):
                idx = idx[None, :]
                rows = rows[:, None]
            if prop == 'friction':
                self.tables['geom_friction'][rows, i, idx, 0] = value[:, None]
            else:
                damping = direct_restitution_damping(value, w.world_subtimestep)
                self.tables['geom_solref'][rows, i, idx, 0] = -DIRECT_RESTITUTION_STIFFNESS
                self.tables['geom_solref'][rows, i, idx, 1] = damping[:, None]
                self.tables['geom_solimp'][rows, i, idx] = w._tensor(DIRECT_RESTITUTION_IMPEDANCE, value.dtype)
                w._uses_direct_restitution = True

    def write_pose(self, w, rows, patch):
        p = self.parts[0]
        if p.park_dim:
            active = self.occupied[rows, None]
            patch = dict(patch)
            if f.ROOT_POSE in patch:
                patch[f.ROOT_POSE] = torch.where(active, patch[f.ROOT_POSE], wp.to_torch(p.park_q)[rows])
            if f.ROOT_TWIST in patch:
                patch[f.ROOT_TWIST] = torch.where(active, patch[f.ROOT_TWIST], 0.)
        w._write_native(p, rows, patch)


@wp.kernel
def _select(choice: wp.array[int], dirty: wp.array[bool], table: wp.array3d[Any],
            dest: wp.array2d[Any], offset: int):
    row, col = wp.tid()
    if dirty[row]:
        i = choice[row]
        if i < 0 or i >= table.shape[1]:
            i = table.shape[1] - 1
        dest[row, offset + col] = table[row % table.shape[0], i, col]


@wp.kernel
def _finish(choice: wp.array[int], dirty: wp.array[bool], active: wp.array2d[bool], occupied: wp.array[bool]):
    row, i = wp.tid()
    active[row, i] = choice[row] == i
    if i == 0:
        occupied[row] = choice[row] >= 0
        dirty[row] = False


def switch(w):
    # One recorded launch across all slots. set_const_0 alone would leave
    # subtree masses stale; the public full refresh runs on all worlds.
    for s in w._variants.values():
        for dim, args in s.launches:
            wp.launch(_select, dim, args)
        wp.launch(_finish, s.active.shape, [wp.from_torch(a) for a in (s.choice, s.dirty, s.active, s.occupied)])
    mjw.set_const(w._model, w._data)


def write(w, rows, patches):
    changed = False
    for name, s in w._variants.items():
        choice = patches.get(name, {}).get(f.SLOT_CHOICE)
        if choice is not None:
            s.dirty[rows] |= choice != s.choice[rows]
            s.choice[rows] = choice
            changed = True
    if changed:
        w._launch(w._graphs['variants'])
    for name, s in w._variants.items():
        if patch := patches.get(name):
            s.write_pose(w, rows, patch)
