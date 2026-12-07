"""Inspect loaded physics assets and prepare bounded small-signal audit inputs."""
from itertools import combinations

import numpy as np

from .importers._common import rotation


def array(value):
    if hasattr(value, 'torch'):
        value = value.torch
    if hasattr(value, 'detach'):
        value = value.detach().cpu()
    if hasattr(value, 'numpy'):
        value = value.numpy()
    return np.asarray(value)


def body(mass, com, inertia, quat=None):
    tensor = np.asarray(inertia, dtype=float)
    if tensor.shape == (3,):
        tensor = np.diag(tensor)
    if quat is not None:
        r = rotation(quat)
        tensor = r @ tensor @ r.T
    return {'mass': float(mass), 'com': np.asarray(com).tolist(), 'tensor': tensor.reshape(3, 3).tolist()}


def bounds(values):
    return [float(x) if np.isfinite(x) else None for x in values]


def geometry(kind, pos, quat, *, size=(), vertices=None):
    record = {'type': kind.lower(), 'position': np.asarray(pos).tolist(), 'quaternion': np.asarray(quat).tolist(),
              'size': np.asarray(size).tolist()}
    if vertices is not None:
        # Convex hull vertices suffice for the contract's hull metric. Keep
        # transport to a few KiB per shape, even for large authored meshes.
        from scipy.spatial import ConvexHull, QhullError

        vertices = np.asarray(vertices, dtype=float)
        if len(vertices) >= 4:
            try:
                vertices = vertices[ConvexHull(vertices).vertices]
            except QhullError:
                pass
        record['hull'] = vertices.tolist()
    return record


def snapshot(world, entity):
    """Read back model properties from the backend, not the canonical IR."""
    if not world._compiled or entity not in world.index:
        raise ValueError(f'No compiled physics binding for {entity!r}')
    name = world.backend_name
    if name in ('mujoco', 'mjwarp', 'mjx'):
        return _mujoco(world, entity)
    if name == 'genesis':
        return _genesis(world, entity)
    if name in ('isaaclab', 'isaaclab-newton'):
        return _isaac(world, entity)
    return {'unavailable': {'model': f'No native inspection adapter for {name}'}}


def contact_evidence(world, entity):
    """Same-q contact probe on the assembled native model, without advancing it."""
    if entity not in world.index:
        return None
    if world.backend_name == 'genesis':
        native = world._rigids[entity].native
        geoms = {int(g.idx): g for link in world._rigids[entity].links for g in link.geoms}
        pairs = sorted({tuple(sorted((int(i), int(j)))) for i, j in native.detect_collision()
                        if i in geoms and j in geoms})
        result = {'engine': 'genesis', 'penetrating_pairs': len(pairs),
                  'deepest': [{'geom_ids': list(pair)} for pair in pairs[:4]]}
        if not pairs:
            result['regularization'] = _genesis_constraint_rows(world, world._rigids[entity])
        return result
    if world.backend_name == 'isaaclab-newton':
        return _newton_contact_evidence(world, entity)
    if world.backend_name == 'isaaclab':
        return _physx_drive_inputs(world, entity)
    if world.backend_name not in ('mujoco', 'mjwarp', 'mjx'):
        return None
    if world.batch_size != 1 or tuple(world.scene.entity_names()) != ('asset',) or entity != 'asset':
        raise ValueError('Native drive neutralization requires a single-entity audit world')
    import mujoco as mj

    model, data, part = _mujoco_probe_state(mj, world, entity)
    dofs = part.v if world.backend_name in ('mujoco', 'mjwarp') and len(part.v) == model.nv else None
    result = _mujoco_contacts(mj, model, data, set(part.gids), dofs=dofs)
    if (world.backend_name == 'mjx' and not result['penetrating_pairs'] and len(part.v) == model.nv
            and 0 < model.nv <= 256 and (part.ir.couplings or any(j.friction > 0 for j in part.ir.movable_joints))):
        result['regularization'] = _mjx_constraint_rows(mj, world, part.v)
    return result


def _mjx_constraint_rows(mj, world, dofs):
    from unienv_sim_mjx._upstream import audit_position_constraints, data_field

    model = world.func_world.model
    state = world.world_state
    # JAX reserves rows for every potential collision even when the actual
    # pose is empty. Bound the allocated element count (4 MiB at f32), not
    # the static row count; the active solve below is separately bounded.
    jacobian_shape = data_field(state.data, 'efc_J').shape
    if not 0 < jacobian_shape[-2] * jacobian_shape[-1] <= 1024**2:
        return None
    integrator = model.opt.integrator
    if integrator not in (mj.mjtIntegrator.mjINT_EULER, mj.mjtIntegrator.mjINT_IMPLICITFAST):
        return None
    kind, J, D, pos, loss = map(array, audit_position_constraints(world.func_world, state))
    # A static JAX buffer also includes inactive contacts and limits. Only
    # accept a rest pose where all nonzero rows are affine equality or drag.
    J = J[:, dofs]
    live = np.linalg.norm(J, axis=1) > 1e-10
    kind, J, D, pos, loss = (a[live] for a in (kind, J, D, pos, loss))
    equality = int(mj.mjtConstraint.mjCNSTR_EQUALITY)
    friction = int(mj.mjtConstraint.mjCNSTR_FRICTION_DOF)
    if (not 0 < len(kind) <= 4096 or np.any((kind != equality) & (kind != friction))
            or np.any(np.abs(pos) > 1e-6) or np.any(D <= 0.) or not np.isfinite(D).all()):
        return None
    drag = np.flatnonzero(kind == friction)
    if len(drag):
        drag = drag[np.argmax(np.abs(J[drag]), axis=1).argsort()]
    order = np.r_[np.flatnonzero(kind == equality), drag]
    return {'jacobian': J[order].tolist(), 'resistance': (1. / D[order]).tolist(),
            'friction_bounds': [None if kind[i] == equality else float(loss[i]) for i in order],
            'integration': ('full_velocity_implicit' if integrator == mj.mjtIntegrator.mjINT_IMPLICITFAST
                            else ('explicit' if model.opt.disableflags & mj.mjtDisableBit.mjDSBL_EULERDAMP
                                  else 'passive_damping_implicit'))}


def _genesis_constraint_rows(world, bind):
    """Genesis 1.4.6 at a contact-free, zero-velocity scalar configuration."""
    import genesis as gs

    native = bind.native
    names = bind.index.joint_names
    if (gs.__version__ != '1.4.6' or len(names) != native.n_dofs
            or any(len(bind.joint_dofs[name]) != 1 for name in names)):
        return None  # No oracle for floating or non-scalar native coordinates.
    dofs = [bind.joint_dofs[name][0] for name in names]
    bound = array(native.get_dofs_frictionloss(dofs)).reshape(-1)
    rows = np.flatnonzero(bound > gs.EPS)
    if not len(rows) and not native.n_equalities:
        return None
    invweight = array(native.get_dofs_invweight(dofs)).reshape(-1)
    # Upstream add_frictionloss_constraints uses imp_aref at displacement
    # zero, so imp = dmin. The resistance is derived from native input
    # parameters, not fitted to a measured velocity or constraint force.
    impedance = np.asarray([array(native.get_joint(names[i]).get_sol_params()).reshape(-1, 7)[0, 2]
                            for i in rows])
    if not np.isfinite(impedance).all() or np.any((impedance <= 0.) | (impedance >= 1.)):
        return None
    jac = list(np.eye(len(names))[rows])
    resistance = list(np.maximum(invweight[rows] * (1. - impedance) / impedance, gs.EPS))
    bounds = bound[rows].tolist()
    if native.n_equalities:
        index = {jid: i for i, jid in enumerate(bind.index.native_joint_ids)}
        q = (array(native.get_qpos()).reshape(-1) - array(native.init_qpos).reshape(-1))[array(bind.qs)]
        for eq in native.equalities:
            if (eq.type != gs.EQUALITY_TYPE.JOINT or eq.eq_obj1id not in index
                    or (eq.eq_obj2id >= 0 and eq.eq_obj2id not in index)):
                return None
            offset, scale, *higher = eq.eq_data[:5]
            if any(higher):
                return None
            follower, leader = index[eq.eq_obj1id], index.get(eq.eq_obj2id)
            if abs(q[follower] - offset - (scale * q[leader] if leader is not None else 0.)) > 1e-6:
                return None  # Nonzero equality preload is not in the oracle.
            row = np.eye(len(names))[follower]
            weight = invweight[follower]
            if leader is not None:
                row[leader] -= scale
                weight += invweight[leader]
            dmin = float(array(eq.get_sol_params()).reshape(-1, 7)[0, 2])
            if not 0. < dmin < 1.:
                return None
            jac.append(row)
            resistance.append(max(weight * (1. - dmin) / dmin, gs.EPS))
            bounds.append(None)
    return {'jacobian': np.asarray(jac).tolist(), 'resistance': [float(v) for v in resistance],
            'friction_bounds': bounds,
            'implicit_constraint_mass': world.native.rigid_solver.rigid_config.integrator == gs.integrator.approximate_implicitfast}


def _mujoco_probe_state(mj, world, entity):
    from ..state import fields as f

    model = world.native_model(0) if world.backend_name == 'mujoco' else world._host
    state = world.state()[entity]
    part = world._parts[entity]
    data = mj.MjData(model)
    if len(part.q):
        data.qpos[part.q] = array(state[f.JOINT_POS])[0]
    root = array(state[f.ROOT_POSE])[0]
    if part.mocap >= 0:
        data.mocap_pos[part.mocap], data.mocap_quat[part.mocap] = root[:3], root[3:]
    elif part.qroot >= 0:
        data.qpos[part.qroot:part.qroot+7] = root
    return model, data, part


def neutralize_unprobed_drives(world, entity):
    """Hold native-only affine servos at this pose, for this audit only.

    They remain loaded and keep their damping; neither positions nor model
    parameters are modified. They are not independently certified by the test.
    """
    if world.backend_name not in ('mujoco', 'mjwarp', 'mjx'):
        return None
    if world.batch_size != 1 or tuple(world.scene.entity_names()) != ('asset',) or entity != 'asset':
        raise ValueError('Native drive neutralization requires a single-entity audit world')
    import mujoco as mj

    model, data, part = _mujoco_probe_state(mj, world, entity)
    represented = {i for i, _ in part.control}
    unmatched = [i for i in range(model.nactuator) if model.actuator(i).name.startswith(part.prefix)
                 and (i not in represented or model.actuator_plugin[i] >= 0)]
    if not unmatched:
        return None
    mj.mj_kinematics(model, data)
    mj.mj_comPos(model, data)
    mj.mj_tendon(model, data)
    mj.mj_transmission(model, data)
    commands, damping, unresolved, neutralized = {}, [], [], []
    joints = dict(zip(part.index.native_joint_ids, part.index.joint_names, strict=True))
    for i in unmatched:
        name = model.actuator(i).name.removeprefix(part.prefix)
        adr = int(model.actuator_ctrladr[i])
        if (model.actuator_plugin[i] >= 0 or model.actuator_ctrlnum[i] != 1 or adr < 0
                or model.actuator_dyntype[i] != mj.mjtDyn.mjDYN_NONE
                or model.actuator_gaintype[i] != mj.mjtGain.mjGAIN_FIXED
                or model.actuator_biastype[i] != mj.mjtBias.mjBIAS_AFFINE
                or model.actuator_trntype[i] != mj.mjtTrn.mjTRN_TENDON
                or model.actuator_delay[i] or model.actuator_armature[i]
                or model.actuator_damping[i] or np.any(model.actuator_dampingpoly[i])):
            unresolved.append(name)
            continue
        gain = float(model.actuator_gainprm[i, 0])
        force_at_zero = float(model.actuator_biasprm[i, 0] + model.actuator_biasprm[i, 1] * data.actuator_length[i])
        value = -force_at_zero / gain if gain else np.inf
        if (not np.isfinite(value) or (model.actuator_ctrllimited[adr]
                and not model.actuator_ctrlrange[adr, 0] <= value <= model.actuator_ctrlrange[adr, 1])):
            unresolved.append(name)
            continue
        # Native damping is retained in the actual solve. Represent its
        # tangent in the oracle only from the authored tendon/joint geometry
        # and bias law corroborated below, never from a fitted response.
        kd = -float(model.actuator_biasprm[i, 2])
        trn = int(model.actuator_trnid[i, 0])
        pos = int(model.tendon_adr[trn]); stop = pos + int(model.tendon_num[trn])
        terms = {}
        for w in range(pos, stop):
            jid = int(model.wrap_objid[w])
            if model.wrap_type[w] != mj.mjtWrap.mjWRAP_JOINT or jid not in joints:
                break
            terms[joints[jid]] = terms.get(joints[jid], 0.) + float(model.wrap_prm[w]) * float(model.actuator_gear[i, 0])
        else:
            if kd >= 0 and terms:
                commands[adr] = value
                damping.append({'name': name, 'rate': kd, 'terms': terms})
                neutralized.append({'name': name, 'initial_bias_force': force_at_zero, 'target': value})
                continue
        unresolved.append(name)
    if commands and not unresolved:
        ids, values = list(commands), list(commands.values())
        if world.backend_name == 'mujoco':
            world._sim.set_controls(np.array([0]), np.asarray(ids), np.asarray(values)[None, :])
        elif world.backend_name == 'mjwarp':
            import torch

            ctrl = world.tensor('ctrl')
            ctrl[0, ids] = torch.as_tensor(values, device=ctrl.device, dtype=ctrl.dtype)
        else:
            state = world.world_state
            world.world_state = state._replace(data=state.data.replace(ctrl=state.data.ctrl.at[0, np.asarray(ids)].set(values)))
        world._cached = None
    return {'neutralized': neutralized, 'unresolved': unresolved, 'native_tendon_damping': damping}


def stepped_contact_evidence(world, entity):
    """Positive solver contact evidence after an Isaac audit-only tick."""
    if world.backend_name != 'isaaclab' or entity != 'asset':
        return None
    sensors = world.native_element('loaded_parity_contacts')
    if not sensors:
        return None
    measured = 0
    hits = {}
    for name, sensor in sensors.items():
        if not sensor.is_initialized:
            continue
        forces = getattr(sensor.data, 'net_normal_forces_w', None)
        if forces is None:
            continue
        force = float(np.linalg.norm(array(forces)[0]))
        if np.isfinite(force):
            measured += 1
            if force > 1e-4:
                hits[name] = force
    return {'engine': 'physx', 'net_normal_force_n': hits, 'bodies_read': measured} if measured else None


def _physx_drive_inputs(world, entity):
    """Drive readback independent of the resulting step; no contact certification."""
    binding = world._rigids[entity]
    if not binding.fixed or not binding.scalar or not binding.ir.actuators:
        return None
    data = binding.native.data
    ids = array(binding.dofs)
    props = ('joint_stiffness', 'joint_damping', 'joint_armature', 'joint_viscous_friction_coeff')
    if not all(getattr(data, field, None) is not None for field in props):
        return None
    values = {field: array(getattr(data, field))[0, ids].astype(float).tolist() for field in props}
    return {'engine': 'physx', 'penetrating_pairs': None,
            'drive_inputs': dict(zip(binding.index.joint_names, map(list, zip(*values.values(), strict=True)), strict=True)),
            'drive_input_fields': list(values)}


def _newton_contact_evidence(world, entity):
    import mujoco as mj
    from isaaclab_newton.physics import NewtonManager
    from newton.solvers import SolverMuJoCo

    solver = NewtonManager._solver
    bind = world._rigids[entity]
    if (not isinstance(solver, SolverMuJoCo) or not solver._use_mujoco_contacts
            or not bind.fixed or len(world.index) != 1 or len(bind.dofs) != solver.mj_model.nv):
        return None  # The inspected carrier must match the live contact path and entity.
    model = solver.mj_model
    state = NewtonManager.get_state_0()
    if solver.use_mujoco_cpu:
        data = mj.MjData(model)
        solver._update_mjc_data(data, solver.model, state)
        return _mujoco_contacts(mj, model, data, set(range(model.ngeom)), engine='newton_mujoco_bridge')

    # Constraint parameters in the live MJWarp model may differ from the
    # CPU template. Compute position-dependent rows in scratch storage on
    # the same device/solver, not by replaying the integration on the CPU.
    import warp as wp
    from newton import Model

    live, live_data, mjw = solver.mjw_model, solver.mjw_data, solver._mujoco_warp
    if (live_data.nworld != 1 or model.nv > 256 or solver.enable_sleeping
            or not live.opt.run_collision_detection):
        return None
    with wp.ScopedDevice(solver.model.device), solver._scoped_mujoco_warp_execution():
        data = mjw.make_data(model, nworld=1, njmax=min(live_data.njmax, 4096),
                             naconmax=min(live_data.naconmax, 4096))
        solver._update_mjc_data(data, solver.model, state)
        wp.copy(data.eq_active, live_data.eq_active)
        mjw.fwd_position(live, data, factorize=False)
    ncon = int(array(data.nacon)[0])
    if ncon > data.naconmax or int(array(data.nefc)[0]) > data.njmax:
        return None  # A truncated contact buffer cannot certify the pose.
    distances = array(data.contact.dist)[:ncon]
    pairs = array(data.contact.geom)[:ncon]
    contacts = ((distances < -1e-5) & (array(data.contact.efc_address)[:ncon, 0] >= 0)).nonzero()[0]
    result = {'engine': 'newton_mujoco_warp', 'penetrating_pairs': int(len(contacts)),
              'candidate_pairs': ncon,
              'deepest': [{'distance_m': float(distances[i]), 'geoms': [model.geom(int(g)).name for g in pairs[i]]}
                          for i in sorted(contacts, key=lambda i: distances[i])[:4]]}
    if not len(contacts):
        # Broadphase candidates may remain in the buffer at positive distance.
        # Inspect the actual EFC rows before excluding an otherwise valid pose.
        layout = bind.native.root_view.frequency_layouts[Model.AttributeFrequency.JOINT_DOF]
        selection = np.arange(layout.slice.start, layout.slice.stop) if layout.slice is not None else array(layout.indices)
        wanted = selection[array(bind.dofs)] + layout.offset
        native_order = array(solver.mjc_dof_to_newton_dof)[0]
        if len(wanted) == len(native_order) and set(wanted) == set(native_order):
            by_dof = {v: i for i, v in enumerate(native_order)}
            result['regularization'] = _mjwarp_constraint_rows(mj, live, data, [by_dof[v] for v in wanted], result)
        else:
            result['impedance_unavailable'] = 'canonical DOF ordering does not address all native rows'
    return result


def _mjwarp_constraint_rows(mj, model, data, dofs, diagnostic):
    rows = int(array(data.nefc)[0])
    if not 0 < rows <= min(data.njmax, 4096):
        diagnostic['impedance_unavailable'] = f'{rows} native constraint rows, need 1 to 4096'
        return None
    if model.opt.integrator not in (mj.mjtIntegrator.mjINT_EULER, mj.mjtIntegrator.mjINT_IMPLICITFAST,
                                    mj.mjtIntegrator.mjINT_IMPLICIT):
        diagnostic['impedance_unavailable'] = f'native integrator {model.opt.integrator} is not modeled'
        return None
    efc = data.efc
    kind = array(efc.type)[0, :rows]
    equality = int(mj.mjtConstraint.mjCNSTR_EQUALITY)
    friction = int(mj.mjtConstraint.mjCNSTR_FRICTION_DOF)
    if model.is_sparse:
        J = np.zeros((rows, model.nv))
        entries, columns = array(efc.J)[0, 0], array(efc.J_colind)[0, 0]
        for i, (offset, count) in enumerate(zip(array(efc.J_rowadr)[0, :rows], array(efc.J_rownnz)[0, :rows])):
            span = slice(offset, offset + count)
            J[i, columns[span]] = entries[span]
    else:
        J = array(efc.J)[0, :rows, :model.nv]
    J = J[:, dofs]
    keep = np.linalg.norm(J, axis=1) > 1e-10
    if np.any(keep & (kind != equality) & (kind != friction)):
        diagnostic['impedance_unavailable'] = 'native constraints include active contacts, tendon friction, or limits'
        diagnostic['active_native_constraint_types'] = np.unique(kind[keep]).astype(int).tolist()
        return None
    pos = array(efc.pos)[0, :rows]
    if np.any(np.abs(pos[keep]) > 1e-6):
        diagnostic['impedance_unavailable'] = 'native affine equality is not at rest'
        diagnostic['max_abs_native_constraint_position'] = float(np.max(np.abs(pos[keep])))
        return None
    d = array(efc.D)[0, :rows].astype(float)
    if np.any(d[keep] <= 0.) or not np.isfinite(d[keep]).all():
        diagnostic['impedance_unavailable'] = 'native constraint matrix has invalid diagonal resistance'
        return None
    loss = array(efc.frictionloss)[0, :rows]
    # GPU packing does not guarantee friction rows follow our joint order.
    drag = np.flatnonzero(keep & (kind == friction))
    if len(drag):
        drag = drag[np.argmax(np.abs(J[drag]), axis=1).argsort()]
    order = np.r_[np.flatnonzero(keep & (kind == equality)), drag]
    return {'jacobian': J[order].tolist(), 'resistance': (1. / d[order]).tolist(),
            'friction_bounds': [None if kind[i] == equality else float(loss[i]) for i in order]}


def _mujoco_contacts(mj, model, data, geoms, *, dofs=None, engine='mujoco'):
    mj.mj_fwdPosition(model, data)
    pairs = {}
    for c in data.contact[:data.ncon]:
        if c.efc_address >= 0 and c.dist < -1e-5 and c.geom1 in geoms and c.geom2 in geoms:
            pair = tuple(sorted((int(c.geom1), int(c.geom2))))
            pairs[pair] = min(float(c.dist), pairs.get(pair, 0.))
    deepest = sorted(pairs, key=pairs.__getitem__)[:4]
    result = {'engine': engine, 'penetrating_pairs': len(pairs),
              'deepest': [{'distance_m': pairs[pair], 'geoms': [model.geom(i).name for i in pair]}
                          for pair in deepest]}
    if not data.ncon and dofs is not None:
        # A diagnostic for the zero-velocity scalar audit, not a second native
        # integration. Only forward-position data enter the diagnosis.
        result['regularization'] = _constraint_rows(mj, model, data, dofs)
    return result


def _constraint_rows(mj, model, data, dofs):
    if not data.nefc or model.opt.integrator not in (mj.mjtIntegrator.mjINT_EULER,
                                                     mj.mjtIntegrator.mjINT_IMPLICITFAST,
                                                     mj.mjtIntegrator.mjINT_IMPLICIT):
        return None
    kind = data.efc_type
    equality = int(mj.mjtConstraint.mjCNSTR_EQUALITY)
    friction = int(mj.mjtConstraint.mjCNSTR_FRICTION_DOF)
    if np.any((kind != equality) & (kind != friction)) or np.any(np.abs(data.efc_pos) > 1e-6):
        return None
    if mj.mj_isSparse(model):
        jacobian = np.zeros((data.nefc, model.nv))
        for i, (adr, count) in enumerate(zip(data.efc_J_rowadr, data.efc_J_rownnz)):
            span = slice(adr, adr + count)
            jacobian[i, data.efc_J_colind[span]] = data.efc_J[span]
    else:
        jacobian = data.efc_J.reshape(data.nefc, model.nv)
    jacobian = jacobian[:, dofs]
    live = np.linalg.norm(jacobian, axis=1) > 1e-10
    return {'jacobian': jacobian[live].tolist(), 'resistance': data.efc_R[live].tolist(),
            'friction_bounds': [None if t == equality else float(b) for t, b in
                                zip(kind[live], data.efc_frictionloss[live])]}


def link_poses(world, entity):
    """Native pose readback for backends omitting body poses from public state."""
    if world.backend_name not in ('isaaclab', 'isaaclab-newton') or entity not in world.index:
        return None
    bind = world._rigids.get(entity)
    if bind is None or bind.native is None or bind.welded_static:
        return None
    # Explicitly flush joint writes before reading link transforms, without
    # advancing dynamics or using the canonical FK fallback.
    world.native.forward()
    raw = array(bind.native.data.body_link_pose_w)[:, bind.index.native_body_ids].copy()
    raw[:, :, :3] -= array(world._origins)[:, None]
    return raw[:, :, [0, 1, 2, 6, 3, 4, 5]].tolist()


def _mujoco(world, entity):
    import mujoco as mj

    index = world.index[entity]
    m = world.native_model(0) if world.backend_name == 'mujoco' else world._host
    # A compound native joint stack has a virtual canonical frame (body ID
    # -1) for each intermediate coordinate. Do not index the last native
    # body via NumPy's negative-index convention or count its colliders twice.
    bodies = {n: body(m.body_mass[i], m.body_ipos[i], m.body_inertia[i], m.body_iquat[i])
              for n, i in zip(index.body_names, index.native_body_ids) if i >= 0}
    joints = {n: bounds(m.jnt_range[i]) if m.jnt_limited[i] else [None, None]
              for n, i in zip(index.joint_names, index.native_joint_ids)}
    geoms, names, cids, geom_owner = {}, {}, {}, {}
    for n, bid in zip(index.body_names, index.native_body_ids):
        if bid < 0:
            continue
        gids = range(m.body_geomadr[bid], m.body_geomadr[bid] + m.body_geomnum[bid])
        geom_owner.update(dict.fromkeys(gids, n))
        # The canonical MJCF importer uses contact masks for the portable
        # geometry and filter graph. Explicit <pair> rules are tracked below
        # separately, including geoms with two zero masks.
        cids[bid] = [i for i in gids if m.geom_contype[i] or m.geom_conaffinity[i]]
        names[bid] = n
        geoms[n] = []
        for i in cids[bid]:
            kind = mj.mjtGeom(int(m.geom_type[i])).name.removeprefix('mjGEOM_').lower()
            mesh = None
            if kind == 'mesh':
                row = m.geom_dataid[i]
                start = m.mesh_vertadr[row]
                mesh = m.mesh_vert[start:start + m.mesh_vertnum[row]]
            geoms[n].append(geometry(kind, m.geom_pos[i], m.geom_quat[i], size=m.geom_size[i], vertices=mesh))
    excluded = {int(sig) for sig in m.exclude_signature}
    parent = bool(m.opt.disableflags & int(mj.mjtDisableBit.mjDSBL_FILTERPARENT))

    def eligible(a, b):
        aa, bb = int(m.body_weldid[a]), int(m.body_weldid[b])
        if aa == bb or ((a << 16) | b) in excluded:
            return False
        if not parent and aa and bb and (m.body_weldid[m.body_parentid[aa]] == bb or m.body_weldid[m.body_parentid[bb]] == aa):
            return False
        return any(int(m.geom_contype[i]) & int(m.geom_conaffinity[j]) or
                   int(m.geom_contype[j]) & int(m.geom_conaffinity[i]) for i in cids[a] for j in cids[b])

    filters = [[names[a], names[b], bool(eligible(a, b))] for a, b in combinations(sorted(cids), 2) if cids[a] and cids[b]]
    sites = {}
    part = world._parts[entity]
    for frame in part.ir.frames:
        site_id = mj.mj_name2id(m, mj.mjtObj.mjOBJ_SITE, part.prefix + frame.name)
        if site_id < 0:
            continue
        site = m.site(site_id)
        sites[frame.name] = dict(link=names.get(int(site.bodyid[0])), position=site.pos.tolist(), quaternion=site.quat.tolist())
    pairs = [[geom_owner[a], m.geom(a).name or str(a), geom_owner[b], m.geom(b).name or str(b)]
             for a, b in zip(m.pair_geom1, m.pair_geom2) if a in geom_owner and b in geom_owner]
    return dict(bodies=bodies, joints=joints, geoms=geoms, filters=filters, sites=sites, explicit_pairs=pairs)


def _genesis(world, entity):
    bind = world._rigids[entity]
    n = len(bind.body_ids)
    masses = array(bind.native.get_links_mass(bind.body_ids)).reshape(-1, n)[0]
    com = array(bind.native.get_links_COM(bind.body_ids)).reshape(-1, n, 3)[0]
    inertia = array(bind.native.get_links_inertia(bind.body_ids)).reshape(-1, n, 3, 3)[0]
    bodies = {name: body(mass, center, tensor, link.desc.inertial_quat)
              for name, mass, center, tensor, link in zip(bind.index.body_names, masses, com, inertia, bind.links)}
    joints = {}
    for name, dofs in bind.joint_dofs.items():
        if len(dofs) == 1:
            lo, hi = bind.native.get_dofs_limit(dofs)
            joints[name] = bounds([array(x).reshape(-1)[0] for x in (lo, hi)])
    geoms = {}
    for name, l in zip(bind.index.body_names, bind.links):
        geoms[name] = [geometry(str(g.type.name), g.init_pos, g.init_quat, vertices=g.init_verts) for g in l.geoms]
    result = dict(bodies=bodies, joints=joints, geoms=geoms, float32_inertia=inertia.dtype == np.float32)
    pairs = getattr(world.native.rigid_solver.collider, '_valid_collision_pairs', None)
    if pairs is None:
        result['unavailable'] = {'collision_filter': 'Genesis solver does not expose its cooked pair table'}
    else:
        valid = {tuple(sorted((int(i), int(j)))) for i,j in pairs}
        sites = [(n, [g.idx for g in l.geoms]) for n,l in zip(bind.index.body_names, bind.links)]
        result['filters'] = [[a,b,any(tuple(sorted((i,j))) in valid for i in x for j in y)]
                             for (a,x),(b,y) in combinations(sites,2) if x and y]
    return result


def _isaac(world, entity):
    native, index = world.native_assets[entity], world.index[entity]
    data = native.data
    bodies = {}
    unavailable = {}
    result = {'usd_mass_api': True}
    binding = world._rigids[entity]
    if binding.fixed:
        # An MJCF world wrapper can precede the actual fixed base body.
        # Include only links reachable from the anchored root through welds.
        fixed_links = {binding.ir.root}
        edges = {j.child: j.parent for j in binding.ir.joints if j.type == 'fixed'}
        for _ in range(len(edges)):
            added = {child for child, parent in edges.items() if parent in fixed_links} - fixed_links
            if not added:
                break
            fixed_links.update(added)
        result['fixed_links'] = sorted(fixed_links)
    if world.uses_kit:
        unavailable.update(collision_geometry='PhysX tensor view does not expose cooked hulls',
                           collision_filter='PhysX tensor view does not expose per-pair cooked filter state')
        result['documented_unavailable'] = {
            check: 'docs/backends/upstream/isaaclab.yaml:asset_parity.cooked_collision_readback'
            for check in ('collision_geometry', 'collision_filter')
        }
    else:
        from newton import __version__

        result['newton_version'] = __version__
        try:
            result.update(_newton_collisions(world, native, index, welded=world._rigids[entity].welded_static))
        except (AttributeError, TypeError, IndexError, KeyError, ValueError) as exc:
            why = f'Newton contact model inspection unavailable: {type(exc).__name__}: {exc}'
            unavailable.update(collision_geometry=why, collision_filter=why)
            result['unavailable_cause'] = dict.fromkeys(('collision_geometry', 'collision_filter'), 'unexplained')
    unavailable.update(result.pop('unavailable', {}))
    result['unavailable'] = unavailable
    if not world._rigids[entity].welded_static:
        masses = array(data.body_mass).reshape(world.batch_size, -1)[0]
        inertia = array(data.body_inertia).reshape(world.batch_size, -1, 3, 3)[0]
        width = 7 if world.uses_kit else 3
        com = array(data.body_com_pose_b if world.uses_kit else data.body_com_pos_b).reshape(world.batch_size, -1, width)[0]
        # The PhysX tensor API already reconstructs inertia in the body frame
        # (a non-axis-aligned COM orientation is separate). Do not rotate twice.
        bodies = {n: body(masses[i], com[i, :3], inertia[i])
                  for n, i in zip(index.body_names, index.native_body_ids)}
    else:
        unavailable['inertia'] = 'fixed body is welded to scene; per-link inertia unavailable'
        result.setdefault('unavailable_cause', {})['inertia'] = 'native_welded_ownership'
    raw = getattr(data, 'joint_pos_limits', None)
    joints = {}
    if raw is not None:
        limits = array(raw).reshape(world.batch_size, -1, 2)[0]
        if world.uses_kit:
            # PhysX's tensor projection of unbounded USD limits is ±FLT_MAX.
            sentinel = np.finfo(np.float32).max
        else:
            from newton import MAXVAL

            sentinel = MAXVAL
        unbounded = limits == np.asarray([-sentinel, sentinel], dtype=limits.dtype)
        limits = np.where(unbounded, np.copysign(np.inf, limits), limits)
        joints = {n: bounds(limits[i]) for n, i in zip(index.joint_names, index.native_joint_ids)}
    elif index.joint_names:
        unavailable['joint_limits'] = 'loaded asset has no position-limit readback'
    return dict(result, bodies=bodies, joints=joints, float32_inertia=True)


def _newton_collisions(world, native, index, *, welded):
    from newton import GeoType, ShapeFlags

    model = world.native.physics_manager.get_model()
    layouts = native.root_view.frequency_layouts
    layout = next(v for k, v in layouts.items() if k.name == 'BODY')
    selection = np.arange(layout.slice.start, layout.slice.stop) if layout.slice is not None else array(layout.indices)
    body_ids = selection + layout.offset  # first batch row
    flags, kind, size, tf = [array(getattr(model, x)) for x in ('shape_flags', 'shape_type', 'shape_scale', 'shape_transform')]
    ids = {n: [i for i in model.body_shapes.get(int(body_ids[j]), ()) if flags[i] & ShapeFlags.COLLIDE_SHAPES]
           for n, j in zip(index.body_names, index.native_body_ids)}
    if welded:
        # The native view gives one body for the whole welded assembly. Do
        # not attribute its complete collider list to each canonical link.
        unique = set().union(*map(set, ids.values()))
        return {'welded_geom_count': len(unique), 'unavailable': {
            'collision_geometry': 'Newton welded assembly has no per-link native collider ownership',
            'collision_filter': 'Newton welded assembly has no internal link collision pairs',
        }, 'unavailable_cause': dict.fromkeys(('collision_geometry', 'collision_filter'), 'native_welded_ownership')}
    geoms = {}
    for name, shapes in ids.items():
        geoms[name] = []
        for i in shapes:
            t = GeoType(kind[i]).name.lower()
            source = model.shape_source[i]
            v = array(source.vertices) * size[i] if t in ('mesh', 'convex_mesh') and source is not None else None
            geoms[name].append(geometry(t, tf[i, :3], tf[i, [6, 3, 4, 5]], size=size[i], vertices=v))
    if model.shape_contact_pairs is None and model.shape_contact_pair_count:
        return {'geoms': geoms, 'unavailable': {'collision_filter': 'Newton has no readable native pair table'}}
    native_pairs = array(model.shape_contact_pairs) if model.shape_contact_pairs is not None else []
    valid = {tuple(sorted((int(i), int(j)))) for i, j in native_pairs}
    filters = [[a, b, any(tuple(sorted((i, j))) in valid for i in x for j in y)]
               for (a, x), (b, y) in combinations(ids.items(), 2) if x and y]
    return {'geoms': geoms, 'filters': filters}
