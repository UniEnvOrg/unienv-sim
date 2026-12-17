"""Canonical point-loop pose and tangent for the loaded small-signal probe."""

import numpy as np
from unienv_interface.backends import NumpyComputeBackend

from ..state.kinematics import body_poses_from_joints, rotate


def anchor_residual(ir):
    """Return point-anchor errors, in metres, at full scalar joint coordinates."""
    indices = {link.name: i for i, link in enumerate(ir.links)}
    left, right = ([indices[getattr(loop, f'link_{side}')] for loop in ir.loop_closures] for side in ('a', 'b'))
    anchor_a, anchor_b = (np.array([getattr(loop, f'anchor_{side}').position for loop in ir.loop_closures])
                          for side in ('a', 'b'))
    # A common rigid root transform cannot affect closure or its tangent.
    root = np.array([[0., 0., 0., 1., 0., 0., 0.]])

    def residual(positions):
        poses = body_poses_from_joints(ir, root, positions)[0]
        a, b = poses[left], poses[right]
        return (a[:, :3] - b[:, :3] + rotate(a[:, 3:], anchor_a, NumpyComputeBackend)
                - rotate(b[:, 3:], anchor_b, NumpyComputeBackend)).ravel()
    return residual


def point_loop_probe(ir, q, projection, *, tolerance):
    """Find a feasible pose and return its tangent in full joint coordinates.

    ``projection`` already enforces the affine joint equalities. Solve only
    for increments in those coordinates; the native solver does not choose
    the canonical pose or its tangent. A rejected trial can use another seed.
    """
    from scipy.optimize import least_squares

    residual = anchor_residual(ir)

    def reduced(offset):
        return residual(q + (projection @ offset)[None, :])

    if not projection.shape[1]:
        return None
    solved = least_squares(reduced, np.zeros(projection.shape[1]), jac='3-point',
                           gtol=1e-13, max_nfev=60)
    gap = np.max(np.linalg.norm(solved.fun.reshape(-1, 3), axis=1))
    if not solved.success or not np.isfinite(gap) or gap > tolerance:
        return None
    q = q + (projection @ solved.x)[None, :]
    tangent = _nullspace(solved.jac)
    if tangent is None:
        return None
    rank = projection.shape[1] - tangent.shape[1]
    return q, projection @ tangent, {
        'max_anchor_residual_m': float(gap),
        'jacobian_rank': rank,
        'independent_dofs': projection.shape[1] - rank,
    }


HOLD_SECONDS = .1
TRANSIENT_CAUSE = 'unverified_closed_chain_transient'


def _nullspace(jac):
    _, values, v = np.linalg.svd(jac, full_matrices=True)
    # Three rows per anchor can be geometrically dependent (a planar four-bar
    # has only two directions). Use the measured Jacobian rank, not row count.
    rank_tolerance = max(1e-9, 1e-7 * values[0])
    rank = int(np.count_nonzero(values > rank_tolerance))
    if not rank or rank == jac.shape[1] or values[rank - 1] < 10 * rank_tolerance:
        return None
    return v[rank:].T


def passive_kick(ir):
    """Scalar coordinates and a unit-DOF loop kick at the exact reference pose."""
    from ..state.layout import joint_reference_position, joint_slices
    from .ir import SCALAR_JOINT_TYPES

    joints = [j for j in ir.movable_joints if j.name != ir.scene_base]
    linked = linked_joints(ir)
    if (not joints or ir.couplings or any(loop.kind != 'point' for loop in ir.loop_closures)
            or any(j.type not in SCALAR_JOINT_TYPES or j.name not in linked for j in joints)):
        return None
    # Keep placement columns out of the Jacobian: otherwise a rigid translation
    # would be evidence of mobility even for a jammed mechanism.
    residual = anchor_residual(ir.with_pinned_scene_base())
    q = np.array([joint_reference_position(j)[0] for j in joints])
    h = 1e-6
    jac = np.column_stack([(residual((q + d)[None]) - residual((q - d)[None])) / (2 * h)
                           for d in h * np.eye(len(q))])
    tangent = _nullspace(jac)
    if tangent is None or tangent.shape[1] != 1:
        return None
    speed = tangent[:, 0] * (.2 / np.max(np.abs(tangent)))

    def violation(v):
        return max((max(0., j.limits.lower - x, x - j.limits.upper)
                    for j, x in zip(joints, q + HOLD_SECONDS * v) if j.limits), default=0.)

    speed = min((speed, -speed), key=violation)
    layout = joint_slices(ir)
    positions = np.concatenate([joint_reference_position(j) for j in ir.movable_joints])
    velocity = np.zeros(sum(nv for _, _, _, nv in layout.values()))
    velocity[[layout[j.name][2] for j in joints]] = speed
    return positions, velocity, [layout[j.name][0] for j in joints], speed


def native_integration_control(adapter, entity, joints, elapsed):
    """Run matched controls from a detached CPU-MuJoCo integration state.

    No prototype/export substitutes for the loaded solver. Only the integrator
    and then equality impedance change; contacts or inactive loops invalidate
    these controls. Backends without a matching control get no waiver.
    """
    if adapter.backend_name != 'mujoco' or not hasattr(adapter, 'native_snapshot'):
        return {}
    from copy import copy

    import mujoco as mj

    model, data = adapter.native_snapshot(0)
    substeps = round(elapsed / model.opt.timestep)
    if not substeps or not np.isclose(substeps * model.opt.timestep, elapsed):
        return {}
    if (not model.neq or not data.eq_active.all()
            or model.opt.disableflags & int(mj.mjtDisableBit.mjDSBL_EQUALITY)):
        return {}
    index = adapter.index[entity]
    ids = dict(zip(index.joint_names, index.native_joint_ids))
    dofs = model.jnt_dofadr[[ids[j.name] for j in joints]]
    results = {}
    for label in ('loaded', 'rk4', 'rk4_near_hard'):
        model_i, data_i = copy(model), copy(data)
        if label != 'loaded':
            model_i.opt.integrator = mj.mjtIntegrator.mjINT_RK4
        if label == 'rk4_near_hard':
            model_i.eq_solimp[:, :2] = .9999
        for _ in range(substeps):
            mj.mj_step(model_i, data_i)
            if data_i.ncon:
                return {}
        results[label] = data_i.qvel[dofs].copy()
    return results


def linked_joints(ir):
    """Joints that act inside a point loop, including affine drive leaders."""
    parent = {j.child: j for j in ir.joints}

    def ancestors(link):
        names = set()
        while link in parent:
            j = parent[link]
            names.add(j.name)
            link = j.parent
        return names

    linked = set()
    for loop in ir.loop_closures:
        linked |= ancestors(loop.link_a) ^ ancestors(loop.link_b)
    for _ in ir.couplings:
        for c in ir.couplings:
            if c.leader is not None and (c.follower in linked or c.leader in linked):
                linked.update((c.follower, c.leader))
    return linked
