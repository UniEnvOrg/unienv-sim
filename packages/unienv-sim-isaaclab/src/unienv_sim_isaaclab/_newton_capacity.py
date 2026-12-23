"""One-world MJWarp contact sizing, before any adapter binds solver buffers."""
import logging
from time import perf_counter

from unienv_sim.world.native_options import effective_native_options, publish

from ._identity import mjwarp_solver
from ._native_options import NEWTON_CAPACITY


def park_prototype(world, builder):
    """Move the inactive free trees *after* USD import, before CPU sizing.

    Translating USD prims by 1e6 m destroys sub-centimetre shape offsets on
    import. Keep the authored local frames, and translate each tree rigidly.
    Newton's MJWarp template uses only the first world.
    """
    import newton
    import warp as wp

    from ._visual_mirror import ENV0

    if 'park' not in world.slot_modes.values():
        return
    inactive = {}
    for i, key in enumerate(world._entries):
        if key in world._slot_sources:
            slot, choice = world._slot_sources[key]
            if world.slot_modes[slot] == 'park' and world._build_sample.values[slot]['choice'][0] != choice:
                inactive[f'Entity{i}'] = world._parking_pose(slot, choice)
    shifts = {}
    for joint, child in enumerate(builder.joint_child):
        if child < 0 or builder.body_world[child] > 0:
            continue
        label = builder.body_label[child].removeprefix(ENV0 + '/')
        pose = inactive.get(label.partition('/')[0])
        if pose is None:
            continue
        if builder.joint_parent[joint] == -1 and builder.joint_type[joint] == newton.JointType.FREE:
            start = builder.joint_q_start[joint]
            shifts[child] = wp.vec3(*pose[:3]) - wp.transform_get_translation(builder.body_q[child])
            builder.joint_q[start:start + 3] = pose[:3]
        elif builder.joint_parent[joint] in shifts:
            shifts[child] = shifts[builder.joint_parent[joint]]
        else:
            continue
        transform = builder.body_q[child]
        builder.body_q[child] = wp.transform(wp.transform_get_translation(transform) + shifts[child],
                                             wp.transform_get_rotation(transform))


def _assignments(world, solver, scratch, report):
    """Apply each sampled park layout in the disposable MJWarp world."""
    from ._visual_mirror import ENV0

    if "park" not in world.slot_modes.values():
        yield
        return
    model = solver.mj_model
    entities = {f'Entity{i}': key for i, key in enumerate(world._entries)}
    roots = {}
    for body, native in enumerate(solver.mjc_body_to_newton.numpy()[0]):
        if native < 0 or model.body_parentid[body] != 0:
            continue
        label = solver.model.body_label[native].removeprefix(ENV0 + '/')
        if (key := entities.get(label.partition('/')[0])) in world._slot_sources:
            roots[key] = body
    q = scratch.qpos.numpy().copy()
    pos, quat = scratch.mocap_pos.numpy().copy(), scratch.mocap_quat.numpy().copy()
    for poses in world._park_templates(report):
        for key, pose in poses.items():
            body = roots[key]
            mocap = model.body_mocapid[body]
            if mocap >= 0:
                pos[0, mocap], quat[0, mocap] = pose[:3], pose[3:]
            elif not world._entries[key].fixed:
                start = model.jnt_qposadr[model.body_jntadr[body]]
                q[0, start:start+7] = pose
        for dst, host in ((scratch.qpos, q), (scratch.mocap_pos, pos), (scratch.mocap_quat, quat)):
            if dst.size:
                dst.assign(host)
        yield


def _probe(world, solver, nconmax, njmax, report=None):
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
        contacts = collisions = constraints = 0
        for _ in _assignments(world, solver, scratch, report):
            mjw.fwd_position(solver.mjw_model, scratch, factorize=False)
            contacts = max(contacts, int(scratch.nacon.numpy()[0]))
            collisions = max(collisions, int(scratch.ncollision.numpy()[0]))
            constraints = max(constraints, int(scratch.nefc.numpy()[0]))
            overflow = bool(scratch.overflow.numpy()[0]) or max(contacts, collisions) >= nconmax or constraints >= njmax
            if overflow:
                break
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
    report = {}
    for factor in (16, 32):
        contacts, collisions, constraints, overflow = _probe(
            world, solver, factor * max(nconmax, 1), factor * max(njmax, 1), report)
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
        sim.backend_manager.initialize_solver()
        rebuild_time = perf_counter() - start
        physics = {**physics, 'newton_contact_capacity_source': 'auto_s0', NEWTON_CAPACITY: target,
                   'solver': {**physics['solver'], 'nconmax': target, 'njmax': cfg.njmax}}
    publish(world, 'physics', {**physics, **report, 'newton_contact_s0_peak': contacts,
                               'newton_collision_s0_peak': collisions,
                               'newton_constraint_s0_peak': constraints, 'newton_contact_probe_seconds': probe_time,
                               'newton_contact_rebuilt': rebuild, 'newton_contact_rebuild_seconds': rebuild_time})
