"""Collect MJWarp 4.x geom pairs in the ordinary and scheduled step graphs."""
import logging

import torch
import warp as wp
from unienv_sim.world._mjwarp_pairs import WarpPairReader, _table, track_status
from unienv_sim_mujoco._identity import contact_identity

from ._native_slots import owner_table
from ._upstream import mjw


class MjwarpPairs(WarpPairReader):
    def __init__(self, world):
        self.host = world.host_model
        self.model, self.data = world._model, world._data
        variants = world._variants.values()
        table = contact_identity(self.host, world._parts, world._flexes, skip_bodies={s.bid for s in variants})
        names = set(table)
        names.update(name for s in variants for row in s.identities for name in row)
        super().__init__(world, tuple(sorted(names - {None})))
        self._allocate(world, table, self.data.naconmax, mjw, logging.getLogger(__name__))
        if world._variants:
            ids = {name: i for i, name in enumerate(self.names)}
            self.indices = owner_table(world, [ids.get(key, -1) for key in table],
                                       lambda s: [[ids.get(key, -1) for key in row] for row in s.identities])
        ncon, nj = self.data.naconmax // self.n, self.data.njmax
        self.native_budget = (f'nconmax from {ncon} to {2 * ncon} or njmax from {nj} to {2 * nj} '
                              'for constraint overflow')
        self.pending = False

    def _stream(self):
        # Step graphs replay on the caller's Torch stream, not Warp's default.
        return wp.ScopedStream(wp.stream_from_torch(torch.cuda.current_stream(self.device)), sync_enter=False)

    def _reduce(self, d, force, snapshot, accumulate, steps, valid, *, deferred=False):
        c = d.contact
        self._launch(d.nacon, d.ncollision, d.overflow, d.nefc, d.njmax, c.worldid, c.efc_address,
                     c.geom, c.dist, c.frame, force, snapshot, accumulate, steps, valid, deferred=deferred,
                     flex=c.flex, ngeom=self.host.ngeom)

    def collect(self, *, last):
        d = self.data
        if not self.spec.union:
            wp.launch(track_status, dim=self.n, device=self.device,
                      inputs=[d.nacon, d.ncollision, d.overflow, d.nefc, d.njmax, d.naconmax,
                              self.solver_mask, self.capacity_mask, self.snapshot, self.device_valid])
            return
        if last or self.spec.union_forces:
            mjw.contact_force(self.model, d, self.ids, False, self.force)
        self._reduce(d, self.force, self.snapshot, True, self.steps, self.device_valid)

    def flush(self):
        # Without a union only the latest solve matters. Materialize it once on
        # demand, or before a masked mutation can destroy another row's contacts.
        if self.pending:
            with self._stream():
                mjw.contact_force(self.model, self.data, self.ids, False, self.force)
                self._reduce(self.data, self.force, self.snapshot, False, self.steps, self.device_valid, deferred=True)
            self.pending = False

    def reset(self, rows):
        self._reset(rows, self.data.overflow)

    def invalidate(self, rows):
        self.flush()
        super().invalidate(rows)

    def read(self, clear_union):
        self.flush()
        with self._stream():
            return super().read(clear_union)

    def collision(self, world):
        live = self.data
        with self._stream():
            d = mjw.make_data(self.host, nworld=self.n, naconmax=live.naconmax, naccdmax=live.naccdmax,
                              njmax=live.njmax, njmax_nnz=live.njmax_nnz, nvmax=live.nvmax)
            for name in ('qpos', 'qvel', 'mocap_pos', 'mocap_quat', 'eq_active', 'time'):
                wp.copy(getattr(d, name), getattr(live, name))
            mjw.fwd_position(self.model, d, factorize=False)
            snapshot = _table(self.n, self.spec.capacity, self.width, self.device)
            valid = torch.zeros_like(self.valid)
            self._reduce(d, wp.zeros_like(self.force), snapshot, False, wp.zeros_like(self.steps), wp.from_torch(valid))
            return self._reading(snapshot, valid, False, False)
