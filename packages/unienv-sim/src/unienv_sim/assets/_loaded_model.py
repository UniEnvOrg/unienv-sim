"""Read-only inspection of loaded physics assets. Never substitute the IR for a native observation."""
from itertools import combinations

import numpy as np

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
    """This is the only inspection call dispatched on a simulator host."""
    if not world._compiled or entity not in world.index:
        raise ValueError(f'No compiled physics binding for {entity!r}')
    name = world.backend_name
    inspectors = dict.fromkeys(('mujoco', 'mjwarp', 'mjx'), _mujoco)
    inspectors.update(dict.fromkeys(('isaaclab', 'isaaclab-newton', 'ovphysx'), _isaac), genesis=_genesis)
    result = (inspectors[name](world, entity) if name in inspectors else
              {'unavailable': {'model': f'No native inspection adapter for {name}'}})
    if row := realization_evidence(world.physics_assets[entity]):
        result['realization'] = row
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
    """Same-q contact probe on the assembled MJCF model, without advancing it."""
    if world.backend_name not in ('mujoco', 'mjwarp', 'mjx') or entity not in world.index:
        return None
    import mujoco as mj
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
    mj.mj_fwdPosition(model, data)
    from ._probe_configurations import active_pairs

    geoms = set(part.gids)
    pairs = {pair: distance for pair, distance in active_pairs(data).items() if geoms.intersection(pair)}
    deepest = sorted(pairs, key=lambda pair: (pairs[pair], pair))[:4]
    return {'engine': 'mujoco', 'active_pairs': len(pairs),
            'penetrating_pairs': sum(distance < -1e-5 for distance in pairs.values()),
            'deepest': [{'distance_m': pairs[pair], 'geoms': [model.geom(i).name or f'#{i}' for i in pair],
                         'bodies': [model.body(model.geom_bodyid[i]).name for i in pair]} for pair in deepest]}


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

    bound = world.native_binding(entity)
    index, m = bound.index, bound.model
    bodies = {n: body(m.body_mass[i], m.body_ipos[i], m.body_inertia[i], m.body_iquat[i])
              for n, i in zip(index.body_names, index.native_body_ids)}
    joints = {n: bounds(m.jnt_range[i]) if m.jnt_limited[i] else [None, None]
              for n, i in zip(index.joint_names, index.native_joint_ids)}
    geoms, names, cids = {}, {}, {}
    explicit = {tuple(sorted((int(a), int(b)))) for a, b in zip(m.pair_geom1, m.pair_geom2)}
    for n, bid in zip(index.body_names, index.native_body_ids):
        gids = range(m.body_geomadr[bid], m.body_geomadr[bid] + m.body_geomnum[bid])
        cids[bid] = [i for i in gids if m.geom_contype[i] or m.geom_conaffinity[i] or any(i in p for p in explicit)]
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
        if any(tuple(sorted((i, j))) in explicit for i in cids[a] for j in cids[b]):
            return True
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
    return dict(bodies=bodies, joints=joints, geoms=geoms, filters=filters, sites=sites)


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
    binding = world._rigids[entity]
    data = native.data
    bodies = {}
    unavailable = {}
    result = {}
    if not world.uses_newton:
        unavailable.update(collision_geometry='PhysX tensor view does not expose cooked hulls',
                           collision_filter='PhysX tensor view does not expose per-pair cooked filter state')
        result['coverage_ledger'] = dict.fromkeys(unavailable, 'asset_parity.cooked_collision_readback')
    else:
        try:
            result.update(_newton_collisions(world, native, index,
                                             welded_root=binding.ir.root if binding.welded_static else None))
        except (AttributeError, TypeError, IndexError, KeyError, ValueError) as exc:
            why = f'Newton contact model inspection unavailable: {type(exc).__name__}: {exc}'
            unavailable.update(collision_geometry=why, collision_filter=why)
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
                  for n, i in zip(index.body_names, index.native_body_ids)}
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
        joints = {n: bounds(limits[i]) for n, i in zip(index.joint_names, index.native_joint_ids)}
    elif index.joint_names:
        unavailable['joint_limits'] = 'loaded asset has no position-limit readback'
    return dict(result, bodies=bodies, joints=joints, float32_inertia=True,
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


def _newton_collisions(world, native, index, *, welded_root=None):
    from newton import GeoType, ShapeFlags

    model = world.native.physics_manager.get_model()
    layouts = native.root_view.frequency_layouts
    layout = next(v for k, v in layouts.items() if k.name == 'BODY')
    selection = np.arange(layout.slice.start, layout.slice.stop) if layout.slice is not None else array(layout.indices)
    body_ids = selection + layout.offset  # first batch row
    flags, kind, size, tf = [array(getattr(model, x)) for x in ('shape_flags', 'shape_type', 'shape_scale', 'shape_transform')]
    owners = dict(zip(index.body_names, index.native_body_ids))
    if welded_root is not None:
        if len(set(owners.values())) != 1:
            raise ValueError('static weld did not bind to exactly one native body')
        # Query that one body instead of projecting its entire shape list onto
        # every alias. Preserve all native shapes, including extra shapes.
        owners = {welded_root: owners[welded_root]}
    ids = {n: [i for i in model.body_shapes.get(int(body_ids[j]), ()) if flags[i] & ShapeFlags.COLLIDE_SHAPES]
           for n, j in owners.items()}
    geoms = {}
    for name, shapes in ids.items():
        geoms[name] = []
        for i in shapes:
            t = GeoType(kind[i]).name.lower()
            source = model.shape_source[i]
            v = array(source.vertices) * size[i] if t in ('mesh', 'convex_mesh') and source is not None else None
            geoms[name].append(geometry(t, tf[i, :3], tf[i, [6, 3, 4, 5]], size=size[i], vertices=v))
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
