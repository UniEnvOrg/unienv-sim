"""Device-only MJWarp contact collection. No sensor enablement or solver changes."""
import logging

import torch
import warp as wp
from unienv_sim.world.contact_pairs import ContactPairs, ContactPairsReading, PairReader

from . import _lab_api as lab
from ._identity import geom_identity, mjwarp_solver
from ._pair_kernel import Table, compact_solved, reduce_pairs


_LOG = logging.getLogger(__name__)


def _overflow_masks(mjw):
    flags = getattr(mjw, 'OverflowType', None)
    names = {name: int(getattr(flags, name, 0)) for name in ('ITERATIONS', 'LS_ITERATIONS')}
    solver = names['ITERATIONS'] | names['LS_ITERATIONS']
    # Complement the integer, not IntFlag: unknown future bits must fail closed.
    return solver, ~solver, names


def _table(n, capacity, width, device):
    def zeros(shape, dtype=int):
        return wp.zeros(shape, dtype=dtype, device=device)

    t = Table()
    shape = (n, capacity)
    t.keys = zeros(shape)
    t.points = zeros(shape)
    t.dist = zeros(shape, float)
    t.normal = zeros(shape, wp.vec3)
    t.force = zeros(shape, float)
    t.size, t.skipped, t.native = zeros(n), zeros(n), zeros(n)
    t.previous_flags, t.solver_bits = zeros(n), zeros(n)
    words = (width * width + 31) // 32 if width * (width - 1) // 2 > capacity else 1
    t.seen = zeros((n, words))
    return t


def _clear(t, rows):
    for array in (t.size, t.skipped, t.native, t.seen):
        if rows is None:
            array.zero_()
        else:
            wp.to_torch(array).index_fill_(0, rows, 0)


def _pack(t, width):
    size = wp.to_torch(t.size)
    keys = wp.to_torch(t.keys)
    capacity = keys.shape[1]
    valid = torch.arange(capacity, device=keys.device)[None, :] < size[:, None]
    return ContactPairs(size.clamp_max(capacity), (size - capacity).clamp_min(0),
                        torch.where(valid, keys // width, -1), torch.where(valid, keys % width, -1),
                        torch.where(valid, wp.to_torch(t.dist), torch.nan),
                        torch.where(valid[..., None], wp.to_torch(t.normal), torch.nan),
                        torch.where(valid, wp.to_torch(t.force), 0.), torch.where(valid, wp.to_torch(t.points), 0),
                        wp.to_torch(t.skipped).clone(), wp.to_torch(t.native).bool())


class NewtonPairs(PairReader):
    def __init__(self, world):
        from unienv_sim.errors import unsupported
        from unienv_sim.world.build_report import WORLD_RULES
        from ._speed import _verified_runtime

        cfg = world.native.cfg.physics.solver_cfg
        if (not _verified_runtime() or world.scene.deformables or cfg.use_mujoco_cpu or not cfg.use_mujoco_contacts
                or not lab.configured_interval_ok(cfg)):
            raise unsupported(WORLD_RULES, 'world.contact_pairs.unsupported', 'world/contact_pairs',
                              'contact_pairs requires the verified rigid CUDA MJWarp solver, update_data_interval=1 '
                              'and newton_contact_pipeline="mujoco"; Newton conversion can silently clamp contacts',
                              consumer='isaaclab-newton:physics', role='physics')
        super().__init__(world.scene.contact_pairs, ())
        self.solver = None
        self.first = True
        lab.step_hooks(world, self.before_substep if self.spec.union else None, self.after_step, binding=False)

    def bind(self, world):
        import mujoco_warp

        self.contact_force = mujoco_warp.contact_force
        self.solver_mask, self.capacity_mask, self.warning_names = _overflow_masks(mujoco_warp)
        self.solver = mjwarp_solver(world)
        lab.step_hooks(world, self.before_substep if self.spec.union else None, self.after_step, binding=True)
        table = geom_identity(world)
        self.names = table.names
        self.width = max(1, len(self.names))
        if self.width ** 2 > 2 ** 31:
            raise ValueError('Too many canonical geoms for int32 contact pair keys')
        indices = {key: i for i, key in enumerate(self.names)}
        self.n, self.device = world.batch_size, world.device
        self.indices = wp.array([indices[key] for key in table.geom_identity], dtype=int, device=self.device)
        capacity = self.solver.mjw_data.naconmax
        per_world = capacity // self.n
        njmax = self.solver.mjw_data.njmax
        self.native_budget = (f'newton_contact_capacity from {per_world} to {2 * per_world} '
                              f'or solver.njmax from {njmax} to {2 * njmax} for constraint overflow')
        self.ids = wp.from_torch(torch.arange(capacity, dtype=torch.int32, device=self.device))
        self.force = wp.zeros(capacity, dtype=wp.spatial_vector, device=self.device)
        self.links = wp.zeros(self.n + capacity, dtype=int, device=self.device)
        self.steps = wp.zeros(self.n, dtype=int, device=self.device)
        self.snapshot = _table(self.n, self.spec.capacity, self.width, self.device)
        self.history = _table(self.n, self.spec.capacity, self.width, self.device) if self.spec.union else self.snapshot
        self.previous_read = torch.zeros(self.n, device=self.device, dtype=torch.int32)
        self.valid = torch.zeros(self.n, device=self.device, dtype=torch.bool)
        self.device_valid = wp.from_torch(self.valid)

    def before_substep(self, state):
        # This is host control flow at graph *construction*, not a device flag.
        # Never consume stale data on entry, including after reset/write/clear.
        if not self.first:
            self._accumulate(self.spec.union_forces)
        self.first = False

    def after_step(self):
        self._accumulate()
        self.first = True

    def _accumulate(self, forces=True):
        if self.solver is None:
            return
        d = self.solver.mjw_data
        if forces:
            self.contact_force(self.solver.mjw_model, d, self.ids, False, self.force)
        self._reduce(d, self.force, self.snapshot, self.spec.union, self.steps, self.device_valid)

    def _reduce(self, d, force, snapshot, accumulate, steps, valid):
        c = d.contact
        wp.launch(compact_solved, dim=d.naconmax, device=self.device,
                  inputs=[d.nacon, c.worldid, c.efc_address, self.links])
        # Each contact belongs to just one row. Separate blocks avoid serializing
        # every row's ordered insertions in the same divergent warp at small N.
        wp.launch(reduce_pairs, dim=self.n, block_dim=1, device=self.device,
                  inputs=[d.nacon, d.ncollision, d.overflow, d.nefc, d.njmax, self.solver_mask, self.capacity_mask,
                          lab.STICKY_OVERFLOW, self.links, c.geom, c.dist, c.frame, force,
                          self.indices, self.width, snapshot, self.history, accumulate, steps, valid])

    def reset(self, rows):
        self.invalidate(rows)
        # Lab can reset the environment without clearing MJWarp's sticky flags.
        # Baseline the selected rows only. Ordinary state writes are not resets.
        wp.to_torch(self.snapshot.previous_flags)[rows] = wp.to_torch(self.solver.mjw_data.overflow)[rows]
        wp.to_torch(self.snapshot.solver_bits).index_fill_(0, rows, 0)
        self.previous_read.index_fill_(0, rows, 0)

    def invalidate(self, rows):
        self.valid.index_fill_(0, rows, False)
        wp.to_torch(self.steps).index_fill_(0, rows, 0)
        _clear(self.snapshot, rows)
        if self.spec.union:
            _clear(self.history, rows)

    def read(self, clear_union):
        return self._reading(self.snapshot, self.valid, clear_union, True)

    def _reading(self, table, valid, clear_union, solved):
        snapshot = _pack(table, self.width)
        if not solved:
            snapshot.normal_force.masked_fill_(snapshot.a >= 0, torch.nan)
        union = steps = None
        if self.spec.union:
            union = _pack(self.history, self.width)
            if not self.spec.union_forces:
                union.normal_force.masked_fill_(union.a >= 0, torch.nan)
            steps = wp.to_torch(self.steps).clone()
            if clear_union:
                _clear(self.history, None)
                self.steps.zero_()
        cumulative = wp.to_torch(self.snapshot.solver_bits).clone()
        new = cumulative & ~self.previous_read
        if solved:
            self.previous_read.copy_(cumulative)
            if _LOG.isEnabledFor(logging.DEBUG):
                for name, bit in self.warning_names.items():
                    if bit and name not in self._warned and (new & bit).any():
                        _LOG.debug('MJWarp solver warning: %s', name)
                        self._warned.add(name)
        return self.checked(ContactPairsReading(**vars(snapshot), valid=valid.clone(), union=union,
                                                union_steps=steps, solved=solved, solver_warnings=new,
                                                solver_warnings_cumulative=cumulative))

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
