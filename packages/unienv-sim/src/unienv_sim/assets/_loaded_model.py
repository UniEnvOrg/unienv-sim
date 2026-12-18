"""Inspect loaded physics assets and prepare bounded small-signal audit inputs."""
from itertools import combinations

import numpy as np

from ..state.kinematics import relative_pose
from .importers.primitives import rotation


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
    inspectors = dict.fromkeys(('mujoco', 'mjwarp', 'mjx'), _mujoco)
    inspectors.update(dict.fromkeys(('isaaclab', 'isaaclab-newton', 'ovphysx'), _isaac), genesis=_genesis)
    result = (inspectors[name](world, entity) if name in inspectors else
              {'unavailable': {'model': f'No native inspection adapter for {name}'}})
    handle = world.physics_assets[entity]
    if row := realization_evidence(handle):
        result['realization'] = row
        # A remote adapter can elect to flatten a previously selected
        # reference composition while building the world. Report the loaded
        # handle together with the check of that same realization.
        if (selection := handle.provenance) is not None:
            result['composition_selection'] = selection.to_metadata()
    return result


def realization_evidence(handle):
    if handle.composition is None:
        return None
    check = handle.consistency
    row = ({'status': 'passed' if check.ok else 'failed', 'differences': list(check.problems),
            'native_differences': list(check.native_differences)} if check is not None else
           {'status': 'not_run', 'reason': 'adapter did not report check_realization'})
    if handle.composition.realization == 'supplied' and handle.native and handle.input_path is not None:
        from ._resources import native_source_hashes

        row['supplied'] = {'source_key': handle.source_key, 'files': native_source_hashes(handle.input_path)}
    return row


def contact_evidence(world, entity):
    """Same-q contact probe on the assembled native model, without advancing it."""
    if entity not in world.index:
        return None
    if world.backend_name == 'genesis':
        native = world._rigids[entity].native
        geoms = {int(g.idx): g for link in world._rigids[entity].links for g in link.geoms}
        pairs = sorted({tuple(sorted((int(i), int(j)))) for i, j in native.detect_collision()
                        if i in geoms and j in geoms})
        result = {'engine': 'genesis', 'active_pairs': len(pairs), 'penetrating_pairs': len(pairs),
                  'deepest': [{'geom_ids': list(pair)} for pair in pairs[:4]]}
        if not pairs:
            from unienv_sim_genesis._upstream import audit_friction_controls

            if control := audit_friction_controls(world, world.asset_ir(entity)):
                result['integrator_control'] = control
        return result
    if world.backend_name == 'isaaclab-newton':
        return None  # Public contact buffers are not a same-q solver query.
    if world.backend_name == 'isaaclab':
        return _physx_drive_inputs(world, entity)
    if world.backend_name not in ('mujoco', 'mjwarp', 'mjx'):
        return None
    if world.batch_size != 1 or tuple(world.scene.entity_names()) != ('asset',) or entity != 'asset':
        raise ValueError('Contact evidence requires a single-entity audit world')
    import mujoco as mj

    from unienv_sim_mujoco._parity import contact_rows

    model, data, part = _mujoco_probe_state(mj, world, entity)
    dofs = part.v if world.backend_name == 'mujoco' and len(part.v) == model.nv else None
    result = contact_rows(mj, model, data, set(part.gids), dofs=dofs)
    if (not result['active_pairs'] and len(part.v) == model.nv and 0 < model.nv <= 256
            and (part.ir.couplings or any(j.friction > 0 for j in part.ir.movable_joints))):
        if world.backend_name == 'mjx':
            result['regularization'] = _mjx_constraint_rows(mj, world, part.v)
        elif world.backend_name == 'mjwarp':
            from unienv_sim_mjwarp._upstream import audit_constraint_rows

            result['regularization'] = audit_constraint_rows(world, model, data, part.v, result)
    return result


def _mjx_constraint_rows(mj, world, dofs):
    from unienv_sim_mjx._upstream import data_field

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
    rows = world.func_world.audit_constraint_rows(state)
    if rows is None:
        return None
    kind, J, D, pos, loss = map(array, rows)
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


def _mujoco_probe_state(mj, world, entity):
    from ..state import fields as f

    model = world.native_binding(entity).model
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
    from unienv_sim_mujoco._parity import authored_model

    authored = authored_model(part.ir)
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
        try:
            k = authored.actuator(name).id if authored is not None else -1
        except KeyError:
            k = -1
        if (k < 0 or not np.allclose(authored.actuator_biasprm[k], model.actuator_biasprm[i], rtol=1e-7, atol=1e-10)
                or not np.allclose(authored.actuator_gainprm[k], model.actuator_gainprm[i], rtol=1e-7, atol=1e-10)):
            unresolved.append(name)
            continue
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
                damping.append({'name': name, 'rate': kd, 'authored_rate': -float(authored.actuator_biasprm[k, 2]), 'terms': terms})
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


def warp_active_contacts(data, engine):
    count = int(array(data.nacon)[0])
    if count > data.naconmax or int(array(data.nefc)[0]) > data.njmax:
        return None
    active = int(np.count_nonzero(array(data.contact.efc_address)[:count, 0] >= 0))
    return {'engine': engine, 'active_contacts': active}


def stepped_contact_evidence(world, entity):
    """Read the contacts of the actual step, not a replay at the final q."""
    if entity != 'asset' or world.batch_size != 1:
        return None
    # A last-substep readback cannot rule out contact in an earlier substep.
    # PhysX's diagnostic is positive-only and never certifies absence.
    backend = world.backend_name
    if backend != 'isaaclab' and getattr(world, '_substeps', 1) != 1:
        return None
    try:
        if backend == 'mujoco':
            import mujoco as mj

            from ._probe_configurations import active_limits

            model, (d,) = world.native
            limits = active_limits(mj, model, d)
            return {**({'active_limits': limits} if limits else {}), 'engine': backend,
                    'active_contacts': sum(c.efc_address >= 0 for c in d.contact[:d.ncon])}
        if backend == 'mjwarp':
            return warp_active_contacts(world.native[1], backend)
        if backend == 'mjx':
            from unienv_sim_mjx._upstream import audit_active_contacts

            return audit_active_contacts(world.world_state.data)
        if backend == 'genesis':
            contacts = world._rigids[entity].native.get_contacts(is_padded=True, exclude_self_contact=False)
            return {'engine': backend, 'active_contacts': int(np.count_nonzero(array(contacts['valid_mask'])))}
        if backend == 'isaaclab-newton':
            from unienv_sim_isaaclab._upstream import audit_newton_contacts

            from ._probe_configurations import ProbeUnavailable

            try:
                return audit_newton_contacts(world)
            except ProbeUnavailable as exc:
                return {'unavailable': str(exc)}  # Preserve the refusal across the host boundary.
    except (ImportError, AttributeError, IndexError, KeyError, TypeError, ValueError):
        return None  # If the API cannot prove absence, don't certify the mismatch.
    if backend != 'isaaclab':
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
    return {'engine': 'physx', 'active_pairs': None, 'penetrating_pairs': None,
            'drive_inputs': dict(zip(binding.index.joint_names, map(list, zip(*values.values(), strict=True)), strict=True)),
            'drive_input_fields': list(values)}


def link_poses(world, entity):
    """Native pose readback for backends omitting body poses from public state."""
    if world.backend_name not in ('isaaclab', 'isaaclab-newton', 'ovphysx') or entity not in world.index:
        return None
    bind = world._rigids.get(entity)
    if bind is None or bind.native is None or bind.welded_static:
        return None
    # Explicitly flush joint writes before reading link transforms, without
    # advancing dynamics or using the canonical FK fallback. Scene anchors
    # have negative IDs; Binding.link_poses synthesizes their poses for
    # application use, but they are not native observations.
    world.native.forward()
    raw = array(bind.native.data.body_link_pose_w)
    ids = bind.index.native_body_ids
    if all(0 <= i < raw.shape[1] for i in ids):
        poses = raw[:, ids].copy()
        poses[:, :, :3] -= array(world._origins)[:, None]
        return poses[:, :, [0, 1, 2, 6, 3, 4, 5]].tolist()
    origins = array(world._origins)
    result = {}
    for name, i in zip(bind.index.body_names, ids, strict=True):
        if 0 <= i < raw.shape[1]:
            pose = raw[:, i, [0, 1, 2, 6, 3, 4, 5]].copy()
            pose[:, :3] -= origins
            result[name] = pose.tolist()
    return result


def _mujoco(world, entity):
    import mujoco as mj

    bound = world.native_binding(entity)
    index, m = bound.index, bound.model

    # A compound native joint stack has a virtual canonical frame (body ID
    # -1) for each intermediate coordinate. Do not index the last native
    # body via NumPy's negative-index convention or count its colliders twice.
    bodies = {n: body(m.body_mass[i], m.body_ipos[i], m.body_inertia[i], m.body_iquat[i])
              for n, i in zip(index.body_names, index.native_body_ids) if i >= 0}
    joints = {n: bounds(m.jnt_range[i]) if m.jnt_limited[i] else [None, None]
              for n, i in zip(index.joint_names, index.native_joint_ids) if i >= 0}
    friction = {n: [float(m.dof_frictionloss[m.jnt_dofadr[i]])] * 2
                for n, i in zip(index.joint_names, index.native_joint_ids, strict=True)
                if i >= 0 and m.jnt_type[i] in (int(mj.mjtJoint.mjJNT_HINGE), int(mj.mjtJoint.mjJNT_SLIDE))}
    geoms, names, cids, geom_owner = {}, {}, {}, {}
    explicit = {tuple(sorted(map(int, pair))) for pair in zip(m.pair_geom1, m.pair_geom2)}
    explicit_geoms = {i for pair in explicit for i in pair}
    for n, bid in zip(index.body_names, index.native_body_ids):
        if bid < 0:
            continue
        gids = range(m.body_geomadr[bid], m.body_geomadr[bid] + m.body_geomnum[bid])
        geom_owner.update(dict.fromkeys(gids, n))
        cids[bid] = [i for i in gids if i in explicit_geoms or m.geom_contype[i] or m.geom_conaffinity[i]]
        names[bid] = n
        geoms[n] = []
        for i in cids[bid]:
            kind = mj.mjtGeom(int(m.geom_type[i])).name.removeprefix('mjGEOM_').lower()
            mesh = None
            if kind == 'mesh':
                row = m.geom_dataid[i]
                start = m.mesh_vertadr[row]
                mesh = m.mesh_vert[start:start + m.mesh_vertnum[row]]
            shape = geometry(kind, m.geom_pos[i], m.geom_quat[i], size=m.geom_size[i], vertices=mesh)
            shape['native_name'] = mj.mj_id2name(m, mj.mjtObj.mjOBJ_GEOM, i)
            geoms[n].append(shape)
    excluded = {int(sig) for sig in m.exclude_signature}
    parent = bool(m.opt.disableflags & int(mj.mjtDisableBit.mjDSBL_FILTERPARENT))

    def eligible(a, b):
        if any(tuple(sorted((i, j))) in explicit for i in cids[a] for j in cids[b]):
            return True  # A listed pair bypasses dynamic masks and body exclusions.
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
    pairs = [[geom_owner[a], m.geom(a).name.removeprefix(part.prefix),
              geom_owner[b], m.geom(b).name.removeprefix(part.prefix)]
             for a, b in zip(m.pair_geom1, m.pair_geom2) if a in geom_owner and b in geom_owner]
    return dict(bodies=bodies, joints=joints, joint_friction=friction, geoms=geoms, filters=filters,
                sites=sites, explicit_pairs=pairs)


def _genesis(world, entity):
    from unienv_sim_genesis._upstream import eligible_geom_pairs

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
    result = dict(bodies=bodies, joints=joints, geoms=geoms)
    valid = eligible_geom_pairs(world.native.rigid_solver)
    if valid is not None:
        sites = [(name, [g.idx for g in link.geoms]) for name, link in zip(bind.index.body_names, bind.links)]
        result['filters'] = [[a, b, any(tuple(sorted((i, j))) in valid for i in x for j in y)]
                             for (a, x), (b, y) in combinations(sites, 2) if x and y]
    elif sum(bool(shapes) for shapes in geoms.values()) > 1:
        result['unavailable'] = {'collision_filter': 'Genesis exposes observed contacts, not the eligible pair table'}
        result['documented_unavailable'] = {
            'collision_filter': 'docs/backends/upstream/genesis.yaml:asset_parity.collision_pair_readback'
        }
    return result


def _isaac(world, entity):
    native, index = world.native_assets[entity], world.index[entity]
    binding = world._rigids[entity]
    data = native.data
    bodies = {}
    unavailable = {}
    result = {'usd_mass_api': True}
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
    if binding.anchored:
        result['static_links'] = sorted(binding.anchored)
    if not world.uses_kit and not world.uses_newton:
        unavailable.update(collision_geometry='PhysX tensor view does not expose cooked hulls',
                           collision_filter='PhysX tensor view does not expose per-pair cooked filter state')
        result['coverage_ledger'] = dict.fromkeys(unavailable, 'asset_parity.cooked_collision_readback')
    elif world.uses_newton:
        from newton import __version__

        result['newton_version'] = __version__
        try:
            result.update(_newton_collisions(world, entity, binding))
        except (AttributeError, TypeError, IndexError, KeyError, ValueError) as exc:
            why = f'Newton contact model inspection unavailable: {type(exc).__name__}: {exc}'
            unavailable.update(collision_geometry=why, collision_filter=why)
            result['unavailable_cause'] = dict.fromkeys(('collision_geometry', 'collision_filter'), 'unexplained')
    unavailable.update(result.pop('unavailable', {}))
    result['unavailable'] = unavailable
    if not binding.welded_static:
        masses = array(data.body_mass).reshape(world.batch_size, -1)[0]
        inertia = array(data.body_inertia).reshape(world.batch_size, -1, 3, 3)[0]
        width = 7 if world.uses_kit else 3
        com = array(data.body_com_pose_b if world.uses_kit else data.body_com_pos_b).reshape(world.batch_size, -1, width)[0]
        # The PhysX tensor API already reconstructs inertia in the body frame
        # (a non-axis-aligned COM orientation is separate). Do not rotate twice.
        bodies = {n: body(masses[i], com[i, :3], inertia[i])
                  for n, i in zip(index.body_names, index.native_body_ids) if i >= 0}
    else:
        detail = 'fixed body is welded to scene; no native welded-aggregate readback'
        if world.uses_newton:
            aggregate = _newton_welded_body(world, binding, result)
        else:
            try:
                aggregate = _physx_welded_body(world, entity, binding)
            except Exception as exc:
                # The Kit tensor view can raise plain Exception on native read errors.
                detail += f': {type(exc).__name__}: {exc}'
                aggregate = None
        if aggregate is None:
            unavailable['inertia'] = detail
            result.setdefault('unavailable_cause', {})['inertia'] = 'native_welded_ownership'
        else:
            result['welded_body'] = aggregate
    raw = getattr(data, 'joint_pos_limits', None)
    joints = {}
    if raw is not None:
        limits = array(raw).reshape(world.batch_size, -1, 2)[0]
        if not world.uses_newton:
            # PhysX's tensor projection of unbounded USD limits is ±FLT_MAX.
            sentinel = np.finfo(np.float32).max
        else:
            from newton import MAXVAL

            sentinel = MAXVAL
        unbounded = limits == np.asarray([-sentinel, sentinel], dtype=limits.dtype)
        limits = np.where(unbounded, np.copysign(np.inf, limits), limits)
        joints = {n: bounds(limits[i]) for n, i in zip(index.joint_names, index.native_joint_ids) if i >= 0}
    elif any(i >= 0 for i in index.native_joint_ids):
        unavailable['joint_limits'] = 'loaded asset has no position-limit readback'
    if world.backend_name == 'ovphysx' and any(i >= 0 for i in index.native_joint_ids):
        try:
            from isaaclab_ov import tensor_types as tt

            raw = native.root_view.get_attribute(tt.DOF_FRICTION_PROPERTIES)
            friction = array(raw).reshape(world.batch_size, -1, 3)[0]
            result['joint_friction'] = {n: friction[i, :2].astype(float).tolist()
                                        for n, i in zip(index.joint_names, index.native_joint_ids, strict=True) if i >= 0}
        except (ImportError, AttributeError, RuntimeError, ValueError, IndexError) as exc:
            unavailable['joint_friction'] = f'Cannot read native static/dynamic friction: {exc}'
    return dict(result, bodies=bodies, joints=joints,
                empty_frames=sorted(world._rigids[entity].empty_frames))


def _newton_welded_body(world, binding, model):
    """Read the one native rigid body, never one copy per canonical alias."""
    ir, index = binding.ir, binding.index
    if (model.get('welded_collision_root') != ir.root or ir.movable_joints or ir.loop_closures
            or set(index.body_names) != {link.name for link in ir.links}
            or set(index.native_body_ids) != {0}):
        return None
    try:
        data = binding.native.data
        mass = array(data.body_mass).reshape(world.batch_size, 1)[0, 0]
        com = array(data.body_com_pos_b).reshape(world.batch_size, 3)[0]
        inertia = array(data.body_inertia).reshape(world.batch_size, 3, 3)[0]
        pose = array(data.body_link_pose_w).reshape(world.batch_size, 7)[0, [0, 1, 2, 6, 3, 4, 5]].copy()
        pose[:3] -= array(world._origins)[0]
    except (AttributeError, IndexError, RuntimeError, TypeError, ValueError):
        return None
    if not np.isfinite(np.r_[mass, com, inertia.ravel(), pose]).all() or np.linalg.norm(pose[3:]) == 0.:
        return None
    return {'root': ir.root, 'links': list(index.body_names), 'pose': pose.tolist(), **body(mass, com, inertia)}


def _physx_welded_body(world, entity, binding):
    ir, index = binding.ir, binding.index
    links = tuple(link.name for link in ir.links)
    if (ir.movable_joints or ir.loop_closures or tuple(index.body_names) != links
            or tuple(index.native_body_ids) != (0,) * len(links)):
        return None
    path = world.numbered_path(world._sensor_paths[entity][ir.root], 0)
    if world.uses_kit:
        view = world.native.physics_sim_view.create_rigid_body_view(path)
        if view.count != 1 or tuple(view.prim_paths) != (path,):
            return None
        pose = array(view.get_transforms())[0]
        mass = array(view.get_masses()).reshape(1)[0]
        com = array(view.get_coms())[0, :3]
        inertia = array(view.get_inertias())[0]
    else:
        values = _ovphysx_rigid_columns(world.native.physics_manager, path)
        if values is None:
            return None
        pose = np.r_[values['position'], values['orientation']]
        mass = values['mass'].item()
        com = values['centerOfMassPosition']
        inertia = values['inertia']
    # PhysX already returns the inertia about COM in the prim's axes. The COM
    # orientation is a separate readback, not a rotation to apply to inertia.
    pose = np.asarray(pose, dtype=float)
    if (pose.shape != (7,) or np.shape(com) != (3,) or np.shape(inertia) != (9,)
            or not np.isfinite(np.r_[mass, com, inertia, pose]).all() or np.linalg.norm(pose[3:]) == 0.):
        return None
    pose = pose[[0, 1, 2, 6, 3, 4, 5]]
    pose[:3] -= array(world._origins)[0]
    return {'root': ir.root, 'links': list(links), 'pose': pose.tolist(), **body(mass, com, inertia)}


def _ovphysx_rigid_columns(manager, path):
    from ovphysx.types import SimObjectType
    from ovstage import PathDictionary

    # The public read API returns batched columns keyed by native prim paths.
    # Select the exact actor independently in each column; no instancer/alias
    # fallback and no dependency on enumeration order across properties.
    required = ['position', 'orientation', 'mass', 'centerOfMassPosition', 'inertia']
    values = {}
    physx = manager.get_physx_instance()
    with PathDictionary(manager.backend.stage) as paths, physx.read(SimObjectType.RIGID_BODY, required) as result:
        for group in result.groups:
            name = paths.token_to_string(group.attribute)
            if name not in required or group.is_array:
                continue
            prims = paths.get_path_strings(group.prim_list)
            if path not in prims:
                continue
            if (name in values or prims.count(path) != 1 or len(group.tensors) != 1
                    or group.index_map is not None or group.prim_index_map is not None):
                return None
            data = array(group.tensors[0])
            if len(data) != len(prims):
                return None
            values[name] = data[prims.index(path)].copy()
    return values if values.keys() == set(required) else None


def _newton_collisions(world, entity, binding):
    from newton import GeoType, ShapeFlags

    model = world._loaded_newton_model()
    index = binding.index
    layouts = binding.native.root_view.frequency_layouts
    layout = next(v for k, v in layouts.items() if k.name == 'BODY')
    selection = np.arange(layout.slice.start, layout.slice.stop) if layout.slice is not None else array(layout.indices)
    body_ids = selection + layout.offset  # first batch row
    flags, kind, size, tf = [array(getattr(model, x)) for x in ('shape_flags', 'shape_type', 'shape_scale', 'shape_transform')]
    owners = {name: i for name, i in zip(index.body_names, index.native_body_ids) if i >= 0}
    welded_root = binding.ir.root if binding.welded_static else None
    if welded_root is not None:
        if len(set(owners.values())) != 1:
            raise ValueError('static weld did not bind to exactly one native body')
        # Query that one body instead of projecting its entire shape list onto
        # every alias. Preserve all native shapes, including extra shapes.
        owners = {welded_root: owners[welded_root]}
    ids = {n: [i for i in model.body_shapes.get(int(body_ids[j]), ()) if flags[i] & ShapeFlags.COLLIDE_SHAPES]
           for n, j in owners.items()}
    static_poses = {}
    if binding.fixed and not binding.welded_static:
        # A USD collider can be a native static shape with no rigid-body id.
        # Resolve its native label against the instantiated stage, never infer
        # its pose or shape geometry from the canonical collision.
        from pxr import Sdf, UsdGeom
        from ._kinematics import quaternion

        stage = world.native.stage
        mounts = world.sensor_paths(entity) or {}
        owners = {world.numbered_path(path, 0): name for name, path in mounts.items()}
        cache = UsdGeom.XformCache()
        for i, body_id in enumerate(array(model.shape_body)):
            if body_id >= 0 or not flags[i] & ShapeFlags.COLLIDE_SHAPES:
                continue
            label = model.shape_label[i]
            if not Sdf.Path.IsValidPathString(label) or not label.startswith('/'):
                continue
            prim = stage.GetPrimAtPath(label)
            if not prim:
                continue
            path = prim.GetCustomDataByKey('unienvSimStaticOwner') or str(prim.GetParent().GetPath())
            if (name := owners.get(path)) is None:
                continue
            ids.setdefault(name, []).append(i)
            frame = cache.GetLocalToWorldTransform(stage.GetPrimAtPath(path))
            static_poses[i] = np.r_[np.asarray(frame.ExtractTranslation()),
                                     quaternion(np.asarray(frame.ExtractRotationMatrix()).T)]
    geoms = {}
    for name, shapes in ids.items():
        geoms[name] = []
        for i in shapes:
            t = GeoType(kind[i]).name.lower()
            source = model.shape_source[i]
            v = array(source.vertices) * size[i] if t in ('mesh', 'convex_mesh') and source is not None else None
            pose = tf[i, [0, 1, 2, 6, 3, 4, 5]]
            if i in static_poses:
                pose = relative_pose(static_poses[i], pose)
            geoms[name].append(geometry(t, pose[:3], pose[3:], size=size[i], vertices=v))
    if welded_root is not None:
        # No inter-body pair table can observe the original welded links.
        return {'geoms': geoms, 'welded_collision_root': welded_root}
    if model.shape_contact_pairs is None and model.shape_contact_pair_count:
        return {'geoms': geoms, 'unavailable': {'collision_filter': 'Newton has no readable native pair table'}}
    native_pairs = array(model.shape_contact_pairs) if model.shape_contact_pairs is not None else []
    valid = {tuple(sorted((int(i), int(j)))) for i, j in native_pairs}
    filters = [[a, b, any(tuple(sorted((i, j))) in valid for i in x for j in y)]
               for (a, x), (b, y) in combinations(ids.items(), 2) if x and y]
    return {'geoms': geoms, 'filters': filters}
