"""One-world MJWarp contact sizing, before any adapter binds solver buffers."""
import logging
from time import perf_counter

import numpy as np

from unienv_sim.world._mjwarp_capacity import collider_bodies, contact_floor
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


def _joint_positions(world, solver, roots):
    """Columns in scratch qpos, and the same joint values as first reset.

    Lab has not yet bound the articulations. Match the compiled joint labels
    in world zero; the USD and canonical joint orders need not agree.
    """
    from collections import defaultdict

    from unienv_sim.state.kinematics import compose_pose
    from unienv_sim.state.layout import joint_reference_position, joint_slices, split_asset_key
    from unienv_sim.world._initial_state import _joint_defaults

    from ._visual_mirror import ENV0

    model = solver.mj_model
    addresses = defaultdict(list)
    starts = np.append(model.jnt_qposadr, model.nq)
    for j, native in enumerate(solver.mjc_jnt_to_newton_jnt.numpy()[0]):
        if native >= 0:
            label = solver.model.joint_label[native].removeprefix(ENV0 + '/')
            addresses[label.partition('/')[0], label.rpartition('/')[2]].extend(range(starts[j], starts[j + 1]))
    columns, blocks = [], []
    for i, (key, entry) in enumerate(world._entries.items()):
        ir = world.asset_ir(key)
        if not ir.movable_joints:
            continue
        if key in world._slot_sources:
            slot, choice = split_asset_key(key)
            values = world._scene_values[slot]['choices'][choice]
        else:
            values = world._scene_values[key]
        sample = _joint_defaults(world, key, ir, np.arange(world.batch_size), values)
        defaults = np.concatenate([joint_reference_position(j) for j in ir.movable_joints])
        q = np.vstack((sample, defaults))
        offset = len(columns)
        for name, (start, width, _, _) in joint_slices(ir).items():
            if name == ir.scene_base:
                # The free base is represented by a world-frame free joint.
                base = ir.scene_base_joint.origin
                ref = compose_pose(entry.poses[0], np.array((*base.position, *base.quat)))
                q[:, start:start+7] = compose_pose(ref, q[:, start:start+7])
                adr = model.jnt_qposadr[model.body_jntadr[roots[key]]]
                columns.extend(range(adr, adr + 7))
            else:
                label = entry.joints[name]
                # Floating joints lower to three slides and a ball; planar
                # joints lower to multiple coordinates sharing one label.
                for part in (label,) if isinstance(label, str) else label:
                    columns.extend(addresses[f'Entity{i}', part])
            if len(columns) != offset + start + width:
                raise ValueError(f'Newton S0: no unique compiled coordinates for {key}/{name}')
        blocks.append(q)
    return columns, np.column_stack(blocks).astype(np.float32) if blocks else None


def _assignments(world, solver, scratch, report):
    """Only edit the disposable world: never change builder qpos0 or live state."""
    import mujoco as mj

    from ._visual_mirror import ENV0

    if 'park' not in world.slot_modes.values() and not any(world.asset_ir(key).movable_joints for key in world._entries):
        yield
        return
    model = solver.mj_model
    entities = {f'Entity{i}': key for i, key in enumerate(world._entries)}
    roots = {}
    for body, native in enumerate(solver.mjc_body_to_newton.numpy()[0]):
        if native < 0 or model.body_parentid[body] != 0:
            continue
        label = solver.model.body_label[native].removeprefix(ENV0 + '/')
        if (key := entities.get(label.partition('/')[0])) is not None:
            # A scene wrapper can also have anchored scenery. Its moving
            # subtree, not the last fixed sibling, owns the free joint.
            j = model.body_jntadr[body]
            if key not in roots or (j >= 0 and model.jnt_type[j] == mj.mjtJoint.mjJNT_FREE):
                roots[key] = body
    q = scratch.qpos.numpy().copy()
    pos, quat = scratch.mocap_pos.numpy().copy(), scratch.mocap_quat.numpy().copy()
    columns, joints = _joint_positions(world, solver, roots)
    for row, poses in world._initial_templates(report, joints=joints):
        if joints is not None:
            q[0, columns] = joints[row]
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


def _moving_count(world, solver):
    """Allow the largest choice per park slot, regardless of the sampled assignment."""
    from collections import Counter

    from ._visual_mirror import ENV0

    _, bodies = collider_bodies(solver.mj_model)
    if 'park' not in world.slot_modes.values():
        return len(bodies)
    # Newton compiles all choices. A choice may span several welded or
    # articulated bodies, so total its colliders before taking the slot max.
    native = solver.mjc_body_to_newton.numpy()[0]
    counts = Counter(solver.model.body_label[i].removeprefix(ENV0 + '/').partition('/')[0]
                     for i in native[bodies] if i >= 0)
    total, largest = len(bodies), {}
    for i, key in enumerate(world._entries):
        if key in world._slot_sources:
            slot, _ = world._slot_sources[key]
            if world.slot_modes[slot] == 'park':
                count = counts[f'Entity{i}']
                total -= count
                largest[slot] = max(largest.get(slot, 0), count)
    return total + sum(largest.values())


def _upstream_bucket(minimum):
    # Preserve MJWarp 4.1's nconmax=None buckets if Newton raises the 128 seed.
    return next((v for v in (128, 192, 256, 384, 512, 768, 1024, 1536, 2048, 3072, 4096, 6144, 8192)
                 if v >= minimum), minimum)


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
    moving = _moving_count(world, solver)
    floor = contact_floor(moving)
    report = {'newton_moving_colliders': moving, 'newton_contact_floor': floor}
    for factor in (16, 32):
        contacts, collisions, constraints, overflow = _probe(
            world, solver, factor * max(nconmax, 1), factor * max(njmax, 1), report)
        if not overflow:
            break
    probe_time = perf_counter() - start
    del solver  # do not keep the old allocation alive beyond initialize_solver()

    target = _target(max(_upstream_bucket(nconmax), floor), max(contacts, collisions))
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
