"""Device-only MJWarp contact collection. No sensor enablement or solver changes."""
import logging

import torch
import warp as wp
from unienv_sim.world._mjwarp_pairs import WarpPairReader, _table

from ._identity import geom_identity, mjwarp_solver


_LOG = logging.getLogger(__name__)


class NewtonPairs(WarpPairReader):
    def __init__(self, world):
        from unienv_sim.errors import unsupported
        from unienv_sim.world.build_report import WORLD_RULES
        from ._speed import _verified_runtime

        cfg = world.native.cfg.physics.solver_cfg
        if (not _verified_runtime() or world.scene.deformables or cfg.use_mujoco_cpu
                or not cfg.use_mujoco_contacts):
            raise unsupported(WORLD_RULES, 'world.contact_pairs.unsupported', 'world/contact_pairs',
                              'contact_pairs requires the verified rigid CUDA MJWarp solver '
                              'and newton_contact_pipeline="mujoco"; Newton conversion can silently clamp contacts',
                              consumer='isaaclab-newton:physics', role='physics')
        super().__init__(world, ())
        self.solver = None
        self.substep = 0

    def bind(self, world):
        import mujoco_warp

        manager = world.native.backend_manager
        self.substeps = world.native.cfg.physics.num_substeps
        manager.register_post_solver_substep_callback(self.after_solve)

        self.contact_force = mujoco_warp.contact_force
        self.solver = mjwarp_solver(world)
        table = geom_identity(world)
        self.names = table.names
        capacity = self.solver.mjw_data.naconmax
        self._allocate(world, table.geom_identity, capacity, mujoco_warp, _LOG)
        self.snapshot.per_solve = True
        self.snapshot.pending = wp.zeros((self.n, 2), dtype=int, device=self.device)
        per_world = capacity // self.n
        njmax = self.solver.mjw_data.njmax
        self.native_budget = (f'newton_contact_capacity from {per_world} to {2 * per_world} '
                              f'or solver.njmax from {njmax} to {2 * njmax} for constraint overflow')

    def after_solve(self, contacts, observables, state, dt):
        # Lab records exactly num_substeps calls per graph. Even without a
        # union, retain capacity errors before the next solve clears them.
        self.substep = (self.substep + 1) % self.substeps
        self._accumulate(self.substep == 0 or (self.spec.union and self.spec.union_forces))

    def flush_overflow(self, rows=None):
        if hasattr(self, 'snapshot'):
            counts = wp.to_torch(self.snapshot.pending)
            for col, field in enumerate(('overflow', 'native_overflow')):
                if field not in self._warned:
                    self._pending_overflow[field] = (counts[:, col] > 0) | self._pending_overflow.get(field, False)
            if rows is None:
                counts.zero_()
            else:
                counts[rows] = 0
        super().flush_overflow(rows)

    def _accumulate(self, forces=True):
        if self.solver is None:
            return
        d = self.solver.mjw_data
        if forces:
            self.contact_force(self.solver.mjw_model, d, self.ids, False, self.force)
        self._reduce(d, self.force, self.snapshot, self.spec.union, self.steps, self.device_valid)

    def _reduce(self, d, force, snapshot, accumulate, steps, valid):
        c = d.contact
        self._launch(d.nacon, d.ncollision, d.overflow, d.nefc, d.njmax, c.worldid, c.efc_address,
                     c.geom, c.dist, c.frame, force, snapshot, accumulate, steps, valid)

    def reset(self, rows):
        self._reset(rows, self.solver.mjw_data.overflow)

    def collision(self, world):
        from copy import copy
        import mujoco as mj
        import mujoco_warp
        from ._sidecar_state import written_state

        # Use the live (potentially randomized) model but never mutate solver data.
        live = self.solver.mjw_data
        with wp.ScopedDevice(self.device):
            d = mujoco_warp.make_data(self.solver.mj_model, nworld=self.n, naconmax=live.naconmax,
                                      naccdmax=live.naccdmax, njmax=live.njmax, njmax_nnz=live.njmax_nnz,
                                      nvmax=live.nvmax)
            poses = ('qpos', 'qvel', 'mocap_pos', 'mocap_quat')
            for name in (*poses, 'eq_active', 'time'):
                wp.copy(getattr(d, name), getattr(live, name))
            for row in range(self.n):
                if world._valid_contacts[row] and not world._checkpoint_contact_rows[row]:
                    continue
                # As in sidecar.sync, Newton joint writes haven't reached MJWarp yet.
                model = copy(self.solver.mj_model)
                data = mj.MjData(model)
                written_state(world, self.solver, row, model, data)
                for name in poses:
                    value = getattr(data, name)
                    if value.size:
                        wp.to_torch(getattr(d, name))[row].copy_(torch.as_tensor(value))
            mujoco_warp.fwd_position(self.solver.mjw_model, d, factorize=False)
            snapshot = _table(self.n, self.spec.capacity, self.width, self.device)
            valid = torch.zeros_like(self.valid)
            self._reduce(d, wp.zeros_like(self.force), snapshot, False, wp.zeros_like(self.steps), wp.from_torch(valid))
            return self._reading(snapshot, valid, False, False)
