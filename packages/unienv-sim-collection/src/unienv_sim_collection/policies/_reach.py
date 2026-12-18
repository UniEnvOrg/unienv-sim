"""Batched bounded IR IK used only to score grasp targets on reset."""
from dataclasses import dataclass
from math import isfinite
from typing import Any

from unienv_sim.assets.ir import SCALAR_JOINT_TYPES
from unienv_sim.controllers.ik_model import IDENTITY, IKModel
from unienv_sim.state.kinematics import compose_pose, cross, rotate

from .motion import norm, rotation_delta, rotation_vector


@dataclass(frozen=True)
class _Joint:
    parent: str
    child: str
    prismatic: bool
    origin: Any
    axis: Any
    pivot: Any
    rest: float
    column: int | None
    full_column: int | None


class ReachScorer:
    """Fixed-iteration pose IK using the core's canonical TCP chain and limits.

    Construct once on the consumer's backend/device. Pass reset-row base poses
    and full canonical joint coordinates to ``bind`` to seed from live state.
    No native simulator call or host-side convergence/selection is needed.
    """
    def __init__(self, ir, frame, joints, *, xp, device=None, dtype=None, iterations=24, damping=.02,
                 rotation_weight=.25, threshold=.05):
        if type(iterations) is not int or iterations < 1 or not all(
                isfinite(v) and v > 0 for v in (damping, rotation_weight, threshold)):
            raise ValueError("Reach IK needs positive iterations, damping, rotation weight and threshold")
        model = IKModel(ir, [frame], tuple(joints))
        if any(j.type != "fixed" and j.type not in SCALAR_JOINT_TYPES for j in model.ir.joints):
            raise ValueError("Grasp reach IK needs a scalar or fixed TCP chain")
        self.iterations, self.rotation_weight, self.threshold = iterations, rotation_weight, threshold
        dtype = xp.float32 if dtype is None else dtype

        def array(v):
            return xp.asarray(v, dtype=dtype, device=device)

        cols = {start: col for col, start in enumerate(model.selected)}
        self.root, self.body = model.ir.root, model.bodies[0]
        self.home = array([model.default[i] for i in model.selected])
        self.offset = array(model.offsets[0])
        self.lo, self.hi = array(model.lo), array(model.hi)
        self.base = array(IDENTITY)
        self.regularization = xp.eye(6, dtype=dtype, device=device) * damping**2
        self.identity = array((1., 0., 0., 0.))
        self.nj = len(model.selected)
        self.seeds = xp.asarray([model.full_ids[i] for i in model.selected], dtype=xp.default_index_dtype, device=device)
        chain = []
        for j in model.ir.joints:
            start = model.slices[j.name][0] if j.name in model.slices else None
            chain.append(_Joint(j.parent, j.child, j.type == "prismatic",
                                array((*j.origin.position, *j.origin.quat)), array(j.axis), array(j.pivot),
                                j.default_position, cols.get(start), model.full_ids[start] if start is not None else None))
        self.chain = tuple(chain)

    @classmethod
    def from_embodiment(cls, embodiment, *, xp, arm="arm", device=None, **options):
        return cls(embodiment.asset.ir, embodiment.frames[arm], embodiment.arms[arm].joints,
                   xp=xp, device=device, **options)

    def bind(self, *, base_pose=None, joint_pos=None):
        """Bind packed observed rows; return a scorer accepted by ``rank_grasps``."""
        return _ReachRows(self, base_pose, joint_pos)

    def __call__(self, xp, target):
        return self.error(xp, target)

    def _forward(self, xp, root, q, context):
        poses = {self.root: root}
        axes = [None] * self.nj
        for j in self.chain:
            pose = compose_pose(poses[j.parent], j.origin, xp)
            if j.full_column is not None:
                if j.column is None:
                    x = 0. if context is None else context[:, None, j.full_column:j.full_column+1] - j.rest
                else:
                    x = q[..., j.column:j.column+1] - j.rest
                    axis = rotate(pose[..., 3:], j.axis, xp)
                    anchor = None if j.prismatic else pose[..., :3] + rotate(pose[..., 3:], j.pivot, xp)
                    axes[j.column] = axis, anchor
                if context is not None or j.column is not None:
                    if j.prismatic:
                        translation = x * j.axis
                        rotation = xp.broadcast_to(self.identity, (*translation.shape[:-1], 4))
                    else:
                        rotation = xp.concat((xp.cos(x*.5), xp.sin(x*.5)*j.axis), axis=-1)
                        translation = j.pivot - rotate(rotation, j.pivot, xp)
                    pose = compose_pose(pose, xp.concat((translation, rotation), axis=-1), xp)
            poses[j.child] = pose
        tcp = compose_pose(poses[self.body], self.offset, xp)
        linear, angular = [], []
        for direction, anchor in axes:
            if anchor is None:
                linear.append(xp.broadcast_to(direction, tcp[..., :3].shape))
                angular.append(xp.zeros_like(tcp[..., :3]))
            else:
                linear.append(cross(direction, tcp[..., :3]-anchor, xp))
                angular.append(xp.broadcast_to(direction, tcp[..., :3].shape))
        return tcp, xp.concat((xp.stack(linear, axis=-1), self.rotation_weight*xp.stack(angular, axis=-1)), axis=-2)

    def error(self, xp, target, *, base_pose=None, joint_pos=None):
        """Return metres + radians of the best iterate for each [N, K] target."""
        return self.solve(xp, target, base_pose=base_pose, joint_pos=joint_pos)[0]

    def solve(self, xp, target, *, base_pose=None, joint_pos=None):
        """Return the best residual and its joint coordinates, e.g. for limit-margin costs."""
        n, k = target.shape[:2]
        root = self.base if base_pose is None else base_pose[:, None, :]
        root = xp.broadcast_to(root, (n, k, 7))
        q = self.home if joint_pos is None else xp.take(joint_pos, self.seeds, axis=-1)[:, None, :]
        q = xp.clip(xp.broadcast_to(q, (n, k, self.nj)), self.lo, self.hi)
        best = xp.full_like(target[..., 0], float("inf"))
        best_q = q
        for _ in range(self.iterations):
            tcp, jac = self._forward(xp, root, q, joint_pos)
            pos = target[..., :3] - tcp[..., :3]
            rot = rotation_vector(xp, rotation_delta(xp, tcp[..., 3:], target[..., 3:]))
            residual = norm(xp, pos) + norm(xp, rot)
            best_q = xp.where((residual < best)[..., None], q, best_q)
            best = xp.minimum(best, residual)
            err = xp.concat((pos, self.rotation_weight * rot), axis=-1)
            jt = xp.matrix_transpose(jac)
            correction = xp.linalg.solve(jac @ jt + self.regularization, err[..., None])
            delta = (jt @ correction)[..., 0]
            q = xp.clip(q + xp.clip(delta, -.25, .25), self.lo, self.hi)
        return best, best_q


@dataclass(frozen=True)
class _ReachRows:
    scorer: ReachScorer
    base_pose: Any
    joint_pos: Any

    @property
    def threshold(self):
        return self.scorer.threshold

    def __call__(self, xp, target):
        return self.scorer.error(xp, target, base_pose=self.base_pose, joint_pos=self.joint_pos)
