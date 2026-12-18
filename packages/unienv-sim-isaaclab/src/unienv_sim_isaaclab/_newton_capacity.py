"""One-world MJWarp contact sizing, before any adapter binds solver buffers."""
import logging
from time import perf_counter

from unienv_sim.world.native_options import effective_native_options, publish

from . import _lab_api as lab
from ._identity import mjwarp_solver
from ._native_options import NEWTON_CAPACITY


def _probe(solver, nconmax, njmax):
    import mujoco_warp as mjw
    import warp as wp

    live = solver.mjw_data
    with wp.ScopedDevice(live.qpos.device):
        scratch = mjw.make_data(solver.mj_model, nworld=1, naconmax=nconmax, njmax=njmax)
        # The live model's batched parameters are indexed at row zero too.
        for name in ('qpos', 'qvel', 'mocap_pos', 'mocap_quat', 'eq_active', 'time'):
            dst = getattr(scratch, name)
            if dst.size:
                wp.copy(dst, getattr(live, name), count=dst.size)
        mjw.fwd_position(solver.mjw_model, scratch, factorize=False)
        contacts = int(scratch.nacon.numpy()[0])
        collisions = int(scratch.ncollision.numpy()[0])
        constraints = int(scratch.nefc.numpy()[0])
        overflow = bool(scratch.overflow.numpy()[0]) or max(contacts, collisions) >= nconmax or constraints >= njmax
        return contacts, collisions, constraints, overflow


def _target(current, peak):
    return 1 << (4 * peak - 1).bit_length() if 4 * peak > current else current


def size_initial_contacts(world):
    """Probe only native MJWarp. Never rebuild the external Newton contact pipeline."""
    if world.scene.deformables:
        return
    sim = world.native
    cfg = sim.cfg.physics.solver_cfg
    options = world.options.get('solver', {})
    if (not cfg.use_mujoco_contacts or cfg.disable_contacts or cfg.use_mujoco_cpu
            or options.get('nconmax') is not None):
        return
    solver = mjwarp_solver(world, required=False)
    if solver is None:
        return
    nconmax = solver.mjw_data.naconmax // solver.mjw_data.nworld
    njmax = solver.mjw_data.njmax
    start = perf_counter()
    for factor in (16, 32):
        contacts, collisions, constraints, overflow = _probe(
            solver, factor * max(nconmax, 1), factor * max(njmax, 1))
        if not overflow:
            break
    probe_time = perf_counter() - start
    del solver  # do not keep the old allocation alive beyond initialize_solver()

    target = _target(nconmax, max(contacts, collisions))
    rows = njmax if options.get('njmax') is not None else _target(njmax, constraints)
    rebuild = target > nconmax or rows > njmax
    if overflow:
        logging.getLogger(__name__).warning(
            'isaaclab-newton: S0 probe overflowed twice; counts are lower bounds, check '
            'newton_contact_capacity and solver.njmax')
    rebuild_time = 0.
    physics = effective_native_options(world)['physics']
    if rebuild:
        # On verified Lab the native contact path replaces Contacts and the
        # solver, re-evaluates FK and schedules graph capture on the first step.
        # Contact sensors consume the manager's current Contacts at update time.
        cfg.nconmax = target
        if rows > njmax:
            cfg.njmax = rows
        start = perf_counter()
        lab.reinit_solver(world)
        rebuild_time = perf_counter() - start
        physics = {**physics, 'newton_contact_capacity_source': 'auto_s0', NEWTON_CAPACITY: target,
                   'solver': {**physics['solver'], 'nconmax': target, 'njmax': cfg.njmax}}
    publish(world, 'physics', {**physics, 'newton_contact_s0_peak': contacts,
                               'newton_collision_s0_peak': collisions,
                               'newton_constraint_s0_peak': constraints, 'newton_contact_probe_seconds': probe_time,
                               'newton_contact_rebuilt': rebuild, 'newton_contact_rebuild_seconds': rebuild_time})
