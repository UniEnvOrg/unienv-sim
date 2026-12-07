"""Isaac Lab differential IK over the canonical link tree and masked batch."""
import torch

from unienv_sim.controllers import EEFPoseController
from unienv_sim.controllers._ik_model import IDENTITY, IKModel, link_paths
from unienv_sim.state import fields as f
from unienv_sim.state.kinematics import _rotate, body_poses_from_joints, compose_pose
from unienv_sim.state.layout import joint_slices

from ._binding import xyzw
from ._drives import SCALAR_DOF


class IsaacDifferentialIK:
    name = "isaaclab-differential-ik"

    def __init__(self, world, controller):
        self.world, self.node = world, controller
        self._solvers = {}
        self.gripper_command = None

    def setup(self, ir, links, joints):
        model = self.model = IKModel(ir, links, joints)
        ids = {body.name: i for i, body in enumerate(model.ir.links)}
        selected = {joint.name: joint for joint in model.ir.joints}
        chain = [selected[name] for name in joints]
        self._targets = self.world._ids_tensor(tuple(ids[b] for b in model.bodies))
        self._children = self.world._ids_tensor(tuple(ids[j.child] for j in chain))
        self._axes = self.world._array([j.axis for j in chain])
        self._pivots = self.world._array([j.pivot for j in chain])
        self._rotational = self.world._array([j.type != "prismatic" for j in chain], torch.bool)
        self._valid = self.world._array([[j.name in link_paths(ir, (link,))[0] for j in chain] for link in links], torch.bool)
        self._offsets = self.world._array(model.offsets)
        self._lo, self._hi = self.world._array(model.lo), self.world._array(model.hi)
        self._root = self.world._array(IDENTITY)
        self._selected = self.world._ids_tensor(tuple(model.selected))
        self._full_ids = self.world._ids_tensor(tuple(model.full_ids))
        # Precompute the topology and constants once. Scalar joint motion for
        # all links is evaluated together at each Newton iteration; the walk
        # then only composes parent and local transforms.
        self._fk = None
        if all(j.type in SCALAR_DOF or j.type == "fixed" for j in model.ir.joints):
            all_joints = model.ir.joints
            origins = self.world._array([(*j.origin.position, *j.origin.quat) for j in all_joints])
            if model.full_width:
                self._fk = (origins, tuple(ids[j.parent] for j in all_joints),
                            self.world._ids_tensor(tuple(model.slices[j.name][0] if j.name in model.slices else 0
                                                         for j in all_joints)),
                            self.world._array([j.default_position for j in all_joints]),
                            self.world._array([j.axis if j.type in SCALAR_DOF else (0., 0., 0.) for j in all_joints]),
                            self.world._array([j.pivot if j.type in ("revolute", "continuous") else (0., 0., 0.)
                                               for j in all_joints]),
                            self.world._array([j.type == "prismatic" for j in all_joints], torch.bool)[:, None],
                            self.world._array([j.type in ("revolute", "continuous") for j in all_joints], torch.bool))
        self._solvers.clear()

    def _poses(self, root, fixed):
        xp = self.world.backend
        if self._fk is None:
            return body_poses_from_joints(self.model.ir, root, fixed, backend=xp, device=self.world.device)
        origins, parents, columns, defaults, axes, pivots, slides, hinges = self._fk
        delta = fixed.index_select(1, columns) - defaults
        half = torch.where(hinges, delta * .5, 0.)[..., None]
        rot = torch.cat((half.cos(), half.sin() * axes), dim=-1)
        pos = torch.where(slides, delta[..., None] * axes, pivots - _rotate(rot, pivots, xp))
        local = compose_pose(origins, torch.cat((pos, rot), dim=-1), xp)
        poses = [root]
        for parent, offset in zip(parents, local.unbind(1), strict=True):
            poses.append(compose_pose(poses[parent], offset, xp))
        return torch.stack(poses, dim=1)

    def _pose_jacobian(self, fixed, q):
        xp = self.world.backend
        fixed.index_copy_(1, self._selected, q)
        poses = self._poses(self._root.expand(len(q), 7), fixed)
        tip = compose_pose(poses[:, self._targets], self._offsets, xp)
        child = poses[:, self._children]
        axis = _rotate(child[..., 3:], self._axes, xp)[:, None]
        pivot = (child[..., :3] + _rotate(child[..., 3:], self._pivots, xp))[:, None]
        arm = tip[:, :, None, :3] - pivot
        rotational = self._rotational[None, None, :, None]
        linear = torch.where(rotational, torch.linalg.cross(axis.expand_as(arm), arm, dim=-1), axis)
        angular = torch.where(rotational, axis, 0.).expand_as(linear)
        jac = torch.cat((linear, angular), dim=-1) * self._valid[None, :, :, None]
        return tip, jac.transpose(-2, -1)

    def solve(self, target_poses, q_init, mask=None):
        from isaaclab.controllers import DifferentialIKController, DifferentialIKControllerCfg

        w = self.world
        rows = w._rows(mask)
        if not len(rows):
            return q_init[rows]
        q = w._array(q_init)[rows].clamp(self._lo, self._hi)
        target = w._array(target_poses)[rows]
        live = w.state(mask=mask)[self.node.entity][f.JOINT_POS].clone()
        if self.node.gripper_joints:
            live[:, [joint_slices(w.asset_ir(self.node.entity))[j][0] for j in self.node.gripper_joints]] = self.gripper_command[rows]
        fixed = live.index_select(1, self._full_ids)
        n, goals = target.shape[:2]
        command = torch.cat((target[..., :3], xyzw(target[..., 3:])), dim=-1).reshape(n * goals, 7)
        if n * goals not in self._solvers:
            cfg = DifferentialIKControllerCfg(command_type="pose", ik_method="dls", ik_params={"lambda_val": .01})
            self._solvers[n * goals] = DifferentialIKController(cfg, n * goals, w.device)
        solver = self._solvers[n * goals]
        solver.set_command(command)
        # The native controller computes one differential update. Iterate in the
        # canonical tree without perturbing the simulated articulation or its cache.
        for _ in range(12):
            tip, jac = self._pose_jacobian(fixed, q)
            q_flat = q[:, None, :].expand(n, goals, q.shape[1]).reshape(n * goals, -1)
            step = solver.compute(tip[..., :3].reshape(-1, 3), xyzw(tip[..., 3:]).reshape(-1, 4),
                                  jac.reshape(n * goals, 6, -1), q_flat) - q_flat
            q = (q + step.reshape(n, goals, -1).mean(1).clamp(-.25, .25)).clamp(self._lo, self._hi)
        return q


class IsaacEEFPoseController(EEFPoseController):
    native_solver_factory = IsaacDifferentialIK

    def __init__(self, world, *args, solver="native", impl=None, **kwargs):
        if solver == "native":
            solver = self.native_solver_factory(world, self)
        super().__init__(world, *args, solver=solver, **kwargs)

    def pre_environment_step(self, dt, *, priority=0):
        solver = self.solver
        if not isinstance(solver, IsaacDifferentialIK):
            return super().pre_environment_step(dt, priority=priority)
        if self._action is not None and self.gripper_joints:
            width = len(self._arm)
            solver.gripper_command = self._action[:, self._pose_size:].clamp(self._lo[width:], self._hi[width:])
        try:
            super().pre_environment_step(dt, priority=priority)
        finally:
            solver.gripper_command = None
