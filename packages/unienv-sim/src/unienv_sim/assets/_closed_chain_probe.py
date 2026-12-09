"""Canonical point-loop pose and tangent for the loaded small-signal probe."""

import numpy as np
from unienv_interface.backends import NumpyComputeBackend

from ..state.kinematics import body_poses_from_joints, rotate


def point_loop_probe(ir, q, projection, *, tolerance):
    """Find a feasible pose and return its tangent in full joint coordinates.

    ``projection`` already enforces the affine joint equalities. Solve only
    for increments in those coordinates; the native solver does not choose
    the canonical pose or its tangent. A rejected trial can use another seed.
    """
    from scipy.optimize import least_squares

    indices = {link.name: i for i, link in enumerate(ir.links)}
    left, right = ([indices[getattr(loop, f'link_{side}')] for loop in ir.loop_closures] for side in ('a', 'b'))
    anchor_a, anchor_b = (np.array([getattr(loop, f'anchor_{side}').position for loop in ir.loop_closures])
                          for side in ('a', 'b'))
    # A common rigid root transform cannot affect closure or its tangent.
    root = np.array([[0., 0., 0., 1., 0., 0., 0.]])

    def residual(offset):
        positions = q + (projection @ offset)[None, :]
        poses = body_poses_from_joints(ir, root, positions)[0]
        a, b = poses[left], poses[right]
        return (a[:, :3] - b[:, :3] + rotate(a[:, 3:], anchor_a, NumpyComputeBackend)
                - rotate(b[:, 3:], anchor_b, NumpyComputeBackend)).ravel()

    if not projection.shape[1]:
        return None
    solved = least_squares(residual, np.zeros(projection.shape[1]), jac='3-point',
                           gtol=1e-13, max_nfev=60)
    gap = np.max(np.linalg.norm(solved.fun.reshape(-1, 3), axis=1))
    if not solved.success or not np.isfinite(gap) or gap > tolerance:
        return None
    q = q + (projection @ solved.x)[None, :]
    for joint, value in zip(ir.movable_joints, q[0]):
        if joint.limits and not joint.limits.lower + 1e-6 < value < joint.limits.upper - 1e-6:
            return None
    _, values, v = np.linalg.svd(solved.jac, full_matrices=True)
    # Three rows per anchor can be geometrically dependent (a planar four-bar
    # has only two directions). Use the measured Jacobian rank, not row count.
    rank_tolerance = max(1e-9, 1e-7 * values[0])
    rank = int(np.count_nonzero(values > rank_tolerance))
    if not rank or rank == projection.shape[1] or values[rank - 1] < 10 * rank_tolerance:
        return None
    return q, projection @ v[rank:].T, {
        'max_anchor_residual_m': float(gap),
        'jacobian_rank': rank,
        'independent_dofs': projection.shape[1] - rank,
    }


def canonical_contacts(ir):
    """Reference contact check when an adapter has no pre-step readback."""
    import mujoco as mj

    from ._loaded_model import mjcf_penetrations
    from ._resources import replace_ir
    from .convert import get_exporter
    from .export_cache import export_cached

    # The reference performs position-only collision detection. It need not
    # encode dynamics constraints or drives in the installed MJCF version.
    contact_ir = replace_ir(ir, actuators=(), couplings=(), loop_closures=(), tendons=(), keyframes={}, default_keyframe=None)
    exported = export_cached(contact_ir, get_exporter('mjcf'), 'physics', False)
    if any(entry.feature.startswith('collision') and entry.category != 'exact' for entry in exported.loss.entries):
        raise ValueError('canonical collision policy or geometry was lost during the reference export')
    model = mj.MjModel.from_xml_path(str(exported.path))
    data = mj.MjData(model)
    qpos = [model.joint(j.name).qposadr[0] for j in ir.movable_joints]

    def observe(q):
        data.qpos[qpos] = q[0]
        return {**mjcf_penetrations(model, data), 'model': 'canonical IR (not backend collision readback)'}

    return observe
