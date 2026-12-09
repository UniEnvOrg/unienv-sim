"""MuJoCo-family audit probes using only the public MuJoCo API."""

import numpy as np


def contact_rows(mj, model, data, geoms, *, dofs=None, engine='mujoco'):
    mj.mj_fwdPosition(model, data)
    from unienv_sim.assets._probe_configurations import active_limits, active_pairs

    pairs = {pair: distance for pair, distance in active_pairs(data).items() if geoms.intersection(pair)}
    deepest = sorted(pairs, key=lambda pair: (pairs[pair], pair))[:4]
    result = {'engine': engine, 'active_pairs': len(pairs),
              'penetrating_pairs': sum(distance < -1e-5 for distance in pairs.values()),
              'deepest': [{'distance_m': pairs[pair], 'geoms': [model.geom(i).name or f'#{i}' for i in pair],
                           'bodies': [model.body(model.geom_bodyid[i]).name for i in pair]} for pair in deepest]}
    if limits := active_limits(mj, model, data):
        result['active_limits'] = limits
    if not data.ncon and dofs is not None:
        # A diagnostic for the zero-velocity scalar audit, not a second native
        # integration. Only forward-position data enter the diagnosis.
        result['regularization'] = constraint_rows(mj, model, data, dofs)
    return result


def constraint_rows(mj, model, data, dofs):
    if not (0 < data.nefc <= 4096 and 0 < model.nv <= 256) or model.opt.integrator not in (mj.mjtIntegrator.mjINT_EULER,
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



def authored_model(ir, *, fixed=False):
    """Independently compile the original MJCF, never the adapter's export."""
    import mujoco as mj

    src = ir.provenance
    if src is None or src.source_format != 'mjcf' or not src.source_path:
        return None
    try:
        if not fixed:
            return mj.MjModel.from_xml_path(src.source_path)
        source = mj.MjSpec.from_file(src.source_path)
        free = [j for j in source.joints if j.type == mj.mjtJoint.mjJNT_FREE]
        if len(free) > 1:
            return None
        if free:
            # The public spec preserves the joint's authored body-to-parent
            # pose. Keyframes authored for the free topology no longer fit.
            for key in list(source.keys):
                source.delete(key)
            source.delete(free[0])
        return source.compile()
    except (OSError, ValueError):
        return None


def authored_rows(ir, q, root, *, fixed):
    import mujoco as mj

    model = authored_model(ir, fixed=fixed)
    if model is None or model.nv > 256:
        return None
    data = mj.MjData(model)
    try:
        ids = [model.joint(j.name).id for j in ir.movable_joints]
    except KeyError:
        return None
    dofs = model.jnt_dofadr[ids]
    for j, val in zip(ids, q, strict=True):
        if int(model.jnt_type[j]) not in (int(mj.mjtJoint.mjJNT_HINGE), int(mj.mjtJoint.mjJNT_SLIDE)):
            return None
        data.qpos[model.jnt_qposadr[j]] = val
    free = np.flatnonzero(model.jnt_type == mj.mjtJoint.mjJNT_FREE)
    if len(free) > 1:
        return None
    if len(free):
        i = int(model.jnt_qposadr[free[0]])
        data.qpos[i:i+7] = root
    # Contacts are checked independently on the executed ticks. Exclude them
    # from this authored equality/friction parameter observation only.
    model.opt.disableflags |= int(mj.mjtDisableBit.mjDSBL_CONTACT)
    mj.mj_fwdPosition(model, data)
    return constraint_rows(mj, model, data, dofs)


def warp_constraint_rows(mj, model, data, dofs, diagnostic):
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
