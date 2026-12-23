"""Retain Newton's per-solve capacity diagnostics through graph replay."""
import warnings

import torch
import warp as wp


@wp.kernel
def _count(flags: wp.array[int], local_mask: int, shared_mask: int, counts: wp.array[int]):
    i = wp.tid()
    # Both solvers broadcast shared pool flags to all rows. Count once.
    if i == 0:
        global_bits = flags[0] & shared_mask
        if flags.shape[0] == counts.shape[0]:
            # The Newton observable reserves the final entry for global world -1.
            global_bits |= flags[flags.shape[0] - 1] & local_mask
        if global_bits != 0:
            counts[counts.shape[0] - 1] += 1
    if (flags[i] & local_mask) != 0:
        counts[i] += 1


class SolverOverflow:
    def __init__(self, world):
        import mujoco_warp as mjw
        from newton.solvers import SolverMuJoCo

        self.counts = wp.zeros(world.batch_size + 1, dtype=int, device=str(world.device))
        # MJWarp itself checks batch-wide ncollision[0] / nacon[0]
        # against naconmax in forward.py (rigid scenes only).
        self.shared = (int(mjw.OverflowType.BROADPHASE | mjw.OverflowType.NARROWPHASE)
                       | int(SolverMuJoCo.OverflowBits.CONTACT_PIPELINE | SolverMuJoCo.OverflowBits.SOLVER_NCONMAX))
        self.local = ~(self.shared | int(mjw.OverflowType.ITERATIONS | mjw.OverflowType.LS_ITERATIONS))
        self.external = not world.native.cfg.physics.solver_cfg.use_mujoco_contacts
        if self.external:
            world.native.backend_manager.request_solver_observables(SolverMuJoCo.ObservableKind.OVERFLOW, owner=self)

    def bind(self, world, data):
        # With native collisions all bits come directly from MJWarp. No need
        # to request a second copy in Newton's observable for this path.
        self.flags = data.overflow
        world.native.backend_manager.register_post_solver_substep_callback(self.after_solve)

    def after_solve(self, contacts, observables, state, dt):
        flags = observables.overflow if self.external else self.flags
        wp.launch(_count, dim=self.counts.size - 1, device=self.counts.device,
                  inputs=[flags, self.local, self.shared, self.counts])

    def flush(self, rows=None):
        counts = wp.to_torch(self.counts)
        if rows is None:
            rows = torch.arange(counts.numel() - 1, device=counts.device)
        if not rows.numel():
            return
        values = torch.cat((counts[rows], counts[-1:])).tolist()
        counts[rows] = 0
        counts[-1] = 0
        if any(values):
            affected = {row: n for row, n in zip(rows.tolist(), values) if n}
            warnings.warn(f'Newton solver capacity overflow: substeps per row {affected}, global (shared) '
                          f'{values[-1]} since the last report; check newton_contact_capacity and solver.njmax', RuntimeWarning, stacklevel=3)
