"""Shared IK chain, bounds, forward-kinematic scoring and home retry."""

from dataclasses import replace

import numpy as np

from unienv_interface.backends import NumpyComputeBackend

from ..assets.ir import AssetIR, Frame, JointLimits, Link, SCALAR_JOINT_TYPES
from ..scene.spec import Pose
from ..state.kinematics import body_poses_from_joints, compose_pose, joint_motion, normalized_joint_axis, relative_pose
from ..state.layout import joint_reference_position, joint_slices

IDENTITY = (0., 0., 0., 1., 0., 0., 0.)


def link_paths(ir, links):
    """Return the ancestor joints, link names and local transforms, in the requested link order."""
    parents = {j.child: j for j in ir.joints}
    frames = {f.name: f for f in ir.frames}
    bodies = {link.name for link in ir.links}
    if not links or len({(isinstance(link, Frame), link.name if isinstance(link, Frame) else link)
                         for link in links}) != len(links):
        raise ValueError("IK needs distinct target links")
    names, offsets, ancestors = [], [], set()
    for name in links:
        if isinstance(name, Frame):
            body, offset = name.link, (*name.origin.position, *name.origin.quat)
            if body not in bodies:
                raise ValueError(f"IK frame {name.name!r} names missing link {body!r}")
        elif name in bodies:
            body, offset = name, IDENTITY
        elif name in frames:
            frame = frames[name]
            body, offset = frame.link, (*frame.origin.position, *frame.origin.quat)
        else:
            raise ValueError(f"Unknown IK link/frame {name!r}")
        names.append(body)
        offsets.append(offset)
        while body != ir.root:
            j = parents[body]
            ancestors.add(j.name)
            body = j.parent
    return ancestors, names, offsets


def position_limits(ir, joints):
    """Intersect physical joint bounds with all position actuator control ranges."""
    physical = {j.name: j.limits for j in ir.movable_joints}
    result = {}
    for name in joints:
        lim = physical[name] or JointLimits(-np.inf, np.inf)
        lo, hi = lim.lower, lim.upper
        for a in ir.actuators:
            if a.joint == name and a.command_kind == "position" and a.ctrl_range is not None and a.gear:
                lower, upper = sorted(value * (a.control_scale / a.gear) for value in a.ctrl_range)
                lo, hi = max(lo, lower), min(hi, upper)
        if lo > hi:
            raise ValueError(f"Conflicting position limits on joint {name!r}")
        result[name] = replace(lim, lower=lo, upper=hi)
    return result


class IKModel:
    def __init__(self, ir, links, joints):
        ancestors, bodies, offsets = link_paths(ir, links)
        chain = tuple(j for j in ir.joints if j.name in ancestors)
        moving = {j.name for j in chain if j.type != "fixed"}
        scalar = {j.name for j in chain if j.type in SCALAR_JOINT_TYPES}
        if not joints or len(set(joints)) != len(joints) or not set(joints) <= scalar:
            raise ValueError("IK joints must be distinct scalar movable ancestors of the target links")
        # Frozen coupled ancestors (e.g. two linked lift slides) contribute
        # live FK, not optimization variables. Never vary either endpoint.
        if any(c.follower in joints or c.leader in joints for c in ir.couplings):
            raise ValueError("Portable IK does not enforce joint couplings on controlled paths")
        for loop in ir.loop_closures:
            a, _, _ = link_paths(ir, (loop.link_a,))
            b, _, _ = link_paths(ir, (loop.link_b,))
            if moving & (a ^ b):
                raise ValueError(f"Portable IK does not enforce loop closure {loop.name!r} on a target path")
        joint_limits = position_limits(ir, joints)
        chain = tuple(replace(j, axis=tuple(normalized_joint_axis(j)), limits=joint_limits.get(j.name, j.limits))
                      if j.type in SCALAR_JOINT_TYPES else j for j in chain)
        self.ir = AssetIR(ir.name, ir.root, (Link(ir.root), *(Link(j.child) for j in chain)), chain)
        self.bodies, self.offsets = bodies, np.asarray(offsets)
        slices = joint_slices(ir)
        self.slices = joint_slices(self.ir)
        self.full_ids = [i for j in self.ir.movable_joints for i in range(slices[j.name][0], sum(slices[j.name][:2]))]
        self.full_width = sum(s[1] for s in slices.values())
        self.selected = [self.slices[name][0] for name in joints]
        self.default = np.array([v for j in self.ir.movable_joints for v in joint_reference_position(j)])
        self.lo, self.hi = [np.array([getattr(joint_limits[j], bound) for j in joints])
                            for bound in ("lower", "upper")]
        home = ir.keyframes.get("home", {})
        self.home = np.clip([home.get(name, self.default[i]) for name, i in zip(joints, self.selected)], self.lo, self.hi)
        body_ids = {link.name: i for i, link in enumerate(self.ir.links)}
        self._body_ids = [body_ids[name] for name in bodies]
        self._replace_ids = list(range(len(self.default)))
        for i, col in enumerate(self.selected):
            self._replace_ids[col] = len(self.default) + i
        self.frozen = tuple(j for j in self.ir.movable_joints if j.name not in joints)
        frozen_names = {j.name for j in self.frozen}
        self.solver_ir = replace(self.ir, joints=tuple(replace(j, type="fixed") if j.name in frozen_names else j
                                                       for j in self.ir.joints))
        used = {link.name for link in ir.links} | {j.name for j in ir.joints}
        tcp_names = []
        for i in range(len(bodies)):
            name = f"__ik_tcp_{i}"
            while name in used:
                name += "_"
            tcp_names.append(name)
        self.tcp_frames = tuple(Frame(name, body, Pose(tuple(pose[:3]), tuple(pose[3:])))
                                for name, body, pose in zip(tcp_names, bodies, self.offsets))

    def frozen_poses(self, fixed):
        """Live parent-relative transforms for joints removed from the optimization."""
        poses = []
        for j in self.frozen:
            start, width, _, _ = self.slices[j.name]
            motion = joint_motion(j, fixed[:, start:start + width], NumpyComputeBackend, None)
            origin = np.asarray((*j.origin.position, *j.origin.quat), dtype=fixed.dtype)
            poses.append(compose_pose(origin, motion))
        return np.stack(poses, axis=1) if poses else np.empty((len(fixed), 0, 7), dtype=fixed.dtype)

    def errors(self, target, q, fixed, *, backend=NumpyComputeBackend, device=None):
        """Position and shortest-arc orientation errors at feasible arm coordinates."""
        xp = backend
        full = xp.concat((fixed, q), axis=-1)
        root = xp.asarray(IDENTITY, dtype=q.dtype, device=device)
        poses = body_poses_from_joints(self.ir, xp.broadcast_to(root, (len(q), 7)), full[:, self._replace_ids],
                                       backend=xp, device=device)[:, self._body_ids]
        offsets = xp.asarray(self.offsets, dtype=q.dtype, device=device)
        return pose_errors(target, compose_pose(poses, offsets, xp), xp)


def pose_errors(target, actual, xp):
    delta = relative_pose(target, actual, xp)
    return (xp.sqrt(xp.sum(delta[..., :3] ** 2, axis=-1)),
            2 * xp.arctan2(xp.sqrt(xp.sum(delta[..., 4:] ** 2, axis=-1)), xp.abs(delta[..., 3])))


def retry_ik(solve, errors, current, home, lo, hi, *, backend=NumpyComputeBackend, device=None,
             position_tol=1e-5, rotation_tol=1e-4, rotation_weight=.25, saved=None):
    """Solve current-first, then retry only unconverged rows from the home seed.

    ``solve`` and ``errors`` take packed coordinates and corresponding row IDs.
    Compare candidates after clipping. Keep the current-seeded candidate on a tie,
    or the checkpointed command if both solves fail and it has lower residual.
    """
    xp = backend

    def assess(q, rows):
        pos, rot = errors(q, rows)
        ok = xp.all((pos <= position_tol) & (rot <= rotation_tol), axis=-1)
        score = xp.sum(pos ** 2 + (rotation_weight * rot) ** 2, axis=-1)
        return ok, xp.where(xp.isfinite(score), score, np.inf)

    def candidate(seed, rows):
        q = xp.clip(solve(seed, rows), lo, hi)
        return xp.where(xp.all(xp.isfinite(q), axis=-1)[:, None], q, seed)

    rows = xp.asarray(np.arange(len(current)), device=device)
    first = candidate(xp.clip(current, lo, hi), rows)
    ok, score = assess(first, rows)
    from_home = xp.zeros((len(current),), dtype=xp.default_boolean_dtype, device=device)
    failed = np.flatnonzero(xp.to_numpy(~ok))
    if not len(failed):
        return first, from_home
    failed = xp.asarray(failed, device=device)
    retry = candidate(xp.broadcast_to(home, (len(failed), current.shape[-1])), failed)
    retry_ok, retry_score = assess(retry, failed)
    use_home = retry_ok | (retry_score < score[failed])
    best = xp.where(use_home[:, None], retry, first[failed])
    if saved is not None:
        saved = xp.clip(saved[failed], lo, hi)
        _, saved_score = assess(saved, failed)
        use_saved = ~retry_ok & (saved_score < xp.where(use_home, retry_score, score[failed]))
        best = xp.where(use_saved[:, None], saved, best)
        use_home = use_home & ~use_saved
    first[failed] = best
    from_home[failed] = use_home
    return first, from_home
