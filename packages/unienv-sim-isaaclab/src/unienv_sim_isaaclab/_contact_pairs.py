"""Device-only MJWarp contact collection. No sensor enablement or solver changes."""
import torch
import warp as wp
from unienv_sim.world.contact_pairs import ContactPairs, ContactPairsReading, PairReader

from ._identity import geom_identity, mjwarp_solver
from ._pair_kernel import Table, compact_solved, reduce_pairs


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
                or cfg.update_data_interval != 1):
            raise unsupported(WORLD_RULES, 'world.contact_pairs.unsupported', 'world/contact_pairs',
                              'contact_pairs requires the verified rigid CUDA MJWarp solver, update_data_interval=1 '
                              'and newton_contact_pipeline="mujoco"; Newton conversion can silently clamp contacts',
                              consumer='isaaclab-newton:physics', role='physics')
        super().__init__(world.scene.contact_pairs, ())
        self.solver = None
        self.first = True
        manager = world.native.physics_manager
        if self.spec.union:
            manager.register_state_force_callback(self.before_substep)
        manager.register_post_step_callback(self.after_step)

    def bind(self, world):
        import mujoco_warp

        self.contact_force = mujoco_warp.contact_force
        self.solver = mjwarp_solver(world)
        table = geom_identity(world)
        self.names = table.names
        self.width = max(1, len(self.names))
        if self.width ** 2 > 2 ** 31:
            raise ValueError('Too many canonical geoms for int32 contact pair keys')
        indices = {key: i for i, key in enumerate(self.names)}
        self.n, self.device = world.batch_size, world.device
        self.indices = wp.array([indices[key] for key in table.geom_identity], dtype=int, device=self.device)
        capacity = self.solver.mjw_data.naconmax
        self.ids = wp.from_torch(torch.arange(capacity, dtype=torch.int32, device=self.device))
        self.force = wp.empty(capacity, dtype=wp.spatial_vector, device=self.device)
        self.links = wp.zeros(self.n + capacity, dtype=int, device=self.device)
        self.steps = wp.zeros(self.n, dtype=int, device=self.device)
        self.snapshot = _table(self.n, self.spec.capacity, self.width, self.device)
        self.history = _table(self.n, self.spec.capacity, self.width, self.device) if self.spec.union else self.snapshot
        self.valid = torch.zeros(self.n, device=self.device, dtype=torch.bool)
        self.device_valid = wp.from_torch(self.valid)

    def before_substep(self, state):
        # This is host control flow at graph *construction*, not a device flag.
        # Never consume stale data on entry, including after reset/write/clear.
        if not self.first:
            self._accumulate()
        self.first = False

    def after_step(self):
        self._accumulate()
        self.first = True

    def _accumulate(self):
        if self.solver is None:
            return
        d = self.solver.mjw_data
        c = d.contact
        self.contact_force(self.solver.mjw_model, d, self.ids, False, self.force)
        wp.launch(compact_solved, dim=d.naconmax, device=self.device,
                  inputs=[d.nacon, c.worldid, c.efc_address, self.links])
        # Each contact belongs to just one row. Separate blocks avoid serializing
        # every row's ordered insertions in the same divergent warp at small N.
        wp.launch(reduce_pairs, dim=self.n, block_dim=1, device=self.device,
                  inputs=[d.nacon, d.overflow, self.links, c.geom, c.dist, c.frame, self.force,
                          self.indices, self.width, self.snapshot, self.history, self.spec.union, self.steps,
                          self.device_valid])

    def invalidate(self, rows):
        self.valid.index_fill_(0, rows, False)
        wp.to_torch(self.steps).index_fill_(0, rows, 0)
        _clear(self.snapshot, rows)
        if self.spec.union:
            _clear(self.history, rows)

    def read(self, clear_union):
        snapshot = _pack(self.snapshot, self.width)
        union = steps = None
        if self.spec.union:
            union = _pack(self.history, self.width)
            steps = wp.to_torch(self.steps).clone()
            if clear_union:
                _clear(self.history, None)
                self.steps.zero_()
        return self.checked(ContactPairsReading(**vars(snapshot), valid=self.valid.clone(), union=union, union_steps=steps))
