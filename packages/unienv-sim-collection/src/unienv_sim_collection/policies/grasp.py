"""Device-only grasp projection and ranking (called at reset, not at a retry tick)."""
from math import isfinite
from typing import NamedTuple

from unienv_sim.state.kinematics import cross, quaternion_product, rotate

from .grasp_providers import CONTACT_INSET, GraspSet
from .motion import norm, pose_error


class GraspView(NamedTuple):
    """World-frame grasp fields plus the TCP pose and a validity/padding mask."""
    candidates: GraspSet
    tcp: object
    valid: object


def world_grasps(xp, table, asset_idx, obj_pose):
    """Project a padded local table using the *current* object pose.

    Empty slot index -1 and all padding are marked invalid; no dynamic-size
    compaction, device readback, or copy into a new backend takes place.
    """
    ids = xp.clip(asset_idx, 0, table.values.shape[0] - 1)
    v = xp.take(table.values, ids, axis=0)
    count = xp.take(table.counts, ids, axis=0)
    valid = (xp.arange(v.shape[1], device=xp.device(v))[None, :] < count[:, None]) & ((asset_idx >= 0) & (asset_idx < table.values.shape[0]))[:, None]
    p, q = obj_pose[:, None, :3], obj_pose[:, None, 3:]
    position = p + rotate(q, v[..., :3], xp)
    tcp = xp.concat((position, quaternion_product(q, xp.take(table.quaternion, ids, axis=0), xp)), axis=-1)
    return GraspView(GraspSet(position, rotate(q, v[..., 3:6], xp), rotate(q, v[..., 6:9], xp),
                              v[..., 9], v[..., 10]), tcp, valid)


def rank_grasps(xp, table, asset_idx, obj_pose, tcp_pose, *, k=4, filter=None, cost=None,
                reach=None, temperature=None, rng=None):
    """Return [N, k] local candidate indices; unavailable positions contain -1.

    Call on the packed reset rows. Optional ``filter(xp, view)`` and
    ``cost(xp, view)`` are pure batched functions returning [N, K]. Without an
    IK scorer the base cost is current TCP translation distance plus rotation
    angle; with ``reach`` it is the final IK residual in metres plus radians.
    Reach rejection precedes cost and sampling, so a low cost cannot buy
    feasibility. Ties preserve candidate order. A positive temperature uses
    a Gumbel perturbation (Boltzmann sampling without replacement). For a
    functional RNG pass a fresh subkey for each call.
    """
    if type(k) is not int or k < 1:
        raise ValueError("k must be a positive integer")
    if temperature is not None and (not isfinite(temperature) or temperature < 0 or (temperature > 0 and rng is None)):
        raise ValueError("temperature must be nonnegative; positive temperature requires an RNG")
    return _rank(xp, table, asset_idx, obj_pose, tcp_pose, k=k, filter=filter, cost=cost,
                 reach=reach, temperature=temperature, rng=rng)


def _rank(xp, table, asset_idx, obj_pose, tcp_pose, *, k, filter=None, cost=None,
          reach=None, temperature=None, rng=None, exclude=None):
    view = world_grasps(xp, table, asset_idx, obj_pose)
    if exclude is not None:
        # Preference filters need to see which candidates are still eligible.
        view = view._replace(valid=view.valid & ~exclude)
    valid = view.valid if filter is None else view.valid & filter(xp, view)
    if reach is None:
        pos, rot = pose_error(xp, tcp_pose[:, None, :], view.tcp)
        error = pos + rot
    else:
        error = reach(xp, view.tcp)
        valid = valid & (error <= reach.threshold)
    score = error - view.candidates.quality
    if cost is not None:
        score = score + cost(xp, view)
    valid = valid & xp.isfinite(score)
    device = xp.device(score)
    if temperature:
        _, u = xp.random_uniform(score.shape, rng=rng, dtype=score.dtype, device=device)
        score = score + temperature * xp.log(-xp.log(xp.clip(u, min=1e-7, max=1.-1e-7)))
    indices = xp.argsort(xp.where(valid, score, float("inf")), axis=-1, stable=True)[:, :k]
    indices = xp.where(xp.take_along_axis(valid, indices, axis=-1), indices, -1)
    if indices.shape[1] < k:
        pad = xp.full((len(indices), k - indices.shape[1]), -1, dtype=indices.dtype, device=device)
        indices = xp.concat((indices, pad), axis=-1)
    return indices



class _RowScorer:
    """Keep a normal two-argument scorer, with a packed-row route for graphs."""

    def __init__(self, score, values):
        self.score, self.values = score, values

    def __call__(self, xp, view):
        return self.score(xp, view, self.values)

    def for_rows(self, xp, view, rows):
        values = self.values
        return self.score(xp, view, values[rows] if getattr(values, "ndim", 0) else values)

def tabletop_filter(gripper, *, table_z=None, min_table_clearance=0., prefer_top_down=False):
    """Prefer clear/top-down grasps, then top-down, then all, per row.

    Clearance includes the lowest corner of each open finger and its depth,
    not just the fingertip TCP. ``table_z`` is a scalar or packed [N] heights.
    """
    def choose(xp, view, row_height):
        a, o = view.candidates.approach, view.candidates.opening
        z = a / xp.clip(norm(xp, a), min=1e-12)[..., None]
        y = o - xp.sum(o*z, axis=-1, keepdims=True)*z
        y = y / xp.clip(norm(xp, y), min=1e-12)[..., None]
        valid = view.valid
        if prefer_top_down:
            down = (z[..., 2] <= -.5) & valid
            valid = xp.where(xp.any(down, axis=-1, keepdims=True), down, valid)
        if row_height is None:
            return valid
        lateral = cross(z, y, xp)
        drop = ((gripper.width*.5 + gripper.finger_thickness)*xp.abs(y[..., 2]) +
                gripper.finger_width*.5*xp.abs(lateral[..., 2]) + xp.clip(gripper.depth*z[..., 2], min=0.))
        height = row_height[:, None] if getattr(row_height, "ndim", 0) else row_height
        clear = valid & (view.candidates.position[..., 2] - drop >= height + min_table_clearance)
        return xp.where(xp.any(clear, axis=-1, keepdims=True), clear, valid)
    return _RowScorer(choose, table_z)


def tabletop_cost(aabb, *, min_contact_depth=.02, centering_scale=.05):
    """Legacy tilt, shallow pad contact and horizontal off-centre costs.

    ``aabb`` is the current world-space [N, 2, 3] bound, not a simulator call.
    """
    if not all(isfinite(v) and v > 0 for v in (min_contact_depth, centering_scale)):
        raise ValueError("tabletop contact depth and centering scale must be positive")

    def cost(xp, view, bounds):
        approach = view.candidates.approach
        contact = view.candidates.position - CONTACT_INSET * approach
        shallow = xp.clip(1. - (bounds[:, 1:2, 2] - contact[..., 2])/min_contact_depth, 0., 1.)
        center = ((bounds[:, :1] + bounds[:, 1:2])*.5)[..., :2]
        return 1. + approach[..., 2] + shallow + norm(xp, contact[..., :2] - center)/centering_scale
    return _RowScorer(cost, aabb)
