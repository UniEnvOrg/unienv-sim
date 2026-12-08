"""Version-sensitive Isaac Lab / Isaac Sim APIs and native audit observations."""

import numpy as np


# UPSTREAM(asset_parity.live_constraint_rows)
def audit_newton_contacts(world, entity):
    # Isaac Lab exposes get_model() and get_state_0(), but no public solver
    # getter. Do not substitute the CPU template for the active GPU model.
    try:
        result = _contact_evidence(world, entity)
        if result is not None:
            return result
    except (AttributeError, ImportError, KeyError, IndexError, TypeError, ValueError):
        pass
    return {'engine': 'newton', 'penetrating_pairs': None,
            'impedance_unavailable': 'live Newton MuJoCo constraint readback unavailable'}


def _contact_evidence(world, entity):
    from unienv_sim.assets._loaded_model import array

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
            result['regularization'] = _warp_constraint_rows(mj, live, data, [by_dof[v] for v in wanted], result)
        else:
            result['impedance_unavailable'] = 'canonical DOF ordering does not address all native rows'
    return result


def _mujoco_contacts(mj, model, data, geoms, *, engine):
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
    return result


def stepped_newton_contacts():
    """Count active contacts on the actual Newton MuJoCo solver tick."""
    try:
        from isaaclab_newton.physics import NewtonManager
        from newton.solvers import SolverMuJoCo

        solver = NewtonManager._solver
        if not isinstance(solver, SolverMuJoCo) or not solver._use_mujoco_contacts:
            return None
        if solver.use_mujoco_cpu:
            d = solver.mj_data
            return {'engine': 'newton_mujoco', 'active_contacts': sum(c.efc_address >= 0 for c in d.contact[:d.ncon])}
        from unienv_sim.assets._loaded_model import warp_active_contacts

        return warp_active_contacts(solver.mjw_data, 'newton_mujoco_warp')
    except (ImportError, AttributeError, IndexError, TypeError, ValueError):
        return None


def _warp_constraint_rows(mj, model, data, dofs, diagnostic):
    from unienv_sim.assets._loaded_model import array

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


def vertex_attachment(stage, path, sim_mesh, link, indices, positions):
    """Author explicit (not proximity-selected) vertex-to-link constraints.

    The Kit OmniPhysics schema has no stable Python class in the supported
    distribution. Check the registered typed schema and its properties before
    authoring; never substitute an auto attachment which may select other IDs.
    """
    from pxr import Tf, Usd, Vt

    schema = "OmniPhysicsVtxXformAttachment"
    registry = Usd.SchemaRegistry()
    if registry.GetTypeFromSchemaTypeName(schema) == Tf.Type.Unknown:
        return False
    prim = stage.DefinePrim(path, schema)
    ids = prim.GetAttribute("omniphysics:vtxIndicesSrc0")
    offsets = prim.GetAttribute("omniphysics:localPositionsSrc1")
    src0, src1 = [prim.GetRelationship(f"omniphysics:src{i}") for i in (0, 1)]
    return bool(ids and offsets and src0 and src1
                and ids.Set(list(indices))
                and offsets.Set(Vt.Vec3fArray.FromNumpy(positions))
                and src0.SetTargets([sim_mesh]) and src1.SetTargets([link]))


def newton_proxy_config(rigid, vbd, *, cable, one_way, proxy_bodies):
    """Isaac Lab 3.0's experimental-public authored-task coupling preset."""
    from isaaclab_contrib.coupling import CouplerEntryCfg, CouplerProxyCfg, CouplerProxyMappingCfg
    from isaaclab_newton.physics import NewtonCollisionPipelineCfg

    entities = r"/World/envs/env_[^/]+/Entity[0-9]+"
    proxies = [CouplerProxyMappingCfg(source="rigid", destination="soft", bodies=proxy_bodies,
        mode="lagged", proxy_relaxation=0. if one_way else .15, collide_interval=1,
        collision_pipeline=NewtonCollisionPipelineCfg(enable_rigid_soft_full_surface_contact=not cable),
    )] if proxy_bodies else []
    return CouplerProxyCfg(entries=[
        CouplerEntryCfg(name="rigid", solver_cfg=rigid, bodies=[entities]),
        CouplerEntryCfg(name="soft", solver_cfg=vbd, all_particles=not cable, include_static_shapes=True,
                        bodies=[r"/World/envs/env_[^/]+/Deformable[0-9]+"] if cable else []),
    ], proxies=proxies, iterations=1)


def physx_rest_mesh(native):
    """Public PhysX tensor view: cached rest data, not the warm-up step's positions."""
    view = native.root_view
    return (view.get_rest_nodal_positions().numpy(), view.get_simulation_element_indices().numpy(),
            view.get_collision_element_indices().numpy(), native.max_collision_vertices_per_body)


def cable_damping(stage, path, damping):
    """Newton USD schemas 0.8.0 fields not forwarded by Lab's CableMaterialCfg."""
    from pxr import Sdf

    material = stage.GetPrimAtPath(path)
    schema = "NewtonCurvesDeformableMaterialAPI"
    if not material or (not material.HasAPI(schema) and not material.ApplyAPI(schema)):
        return False
    for mode in ("Stretch", "Shear", "Bend", "Twist"):
        attr = material.GetAttribute(f"newton:curves{mode}Damping")
        if not attr or attr.GetTypeName() != Sdf.ValueTypeNames.Float or not attr.Set(float(damping)):
            return False
    return True


def cable_attachment(stage, path, curve, target, indices, offsets):
    """Newton's documented PhysicsAttachment point-to-xform USD convention."""
    from pxr import Sdf, Vt

    prim = stage.DefinePrim(path, "PhysicsAttachment")
    return bool(prim and prim.GetTypeName() == "PhysicsAttachment"
        and stage.GetPrimAtPath(curve) and stage.GetPrimAtPath(target)
        and prim.CreateRelationship("physics:src0").SetTargets([curve])
        and prim.CreateRelationship("physics:src1").SetTargets([target])
        and prim.CreateAttribute("physics:type0", Sdf.ValueTypeNames.Token).Set("point")
        and prim.CreateAttribute("physics:type1", Sdf.ValueTypeNames.Token).Set("xform")
        and prim.CreateAttribute("physics:indices0", Sdf.ValueTypeNames.IntArray).Set(list(indices))
        and prim.CreateAttribute("physics:coords1", Sdf.ValueTypeNames.Vector3fArray).Set(Vt.Vec3fArray.FromNumpy(offsets))
        and prim.CreateAttribute("physics:attachmentEnabled", Sdf.ValueTypeNames.Bool).Set(True))
