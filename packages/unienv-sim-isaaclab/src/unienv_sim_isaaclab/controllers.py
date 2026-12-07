"""Isaac Lab differential IK over the canonical link tree and masked batch."""
import torch

from unienv_sim.controllers import EEFPoseController
from unienv_sim.controllers._ik_model import IDENTITY, IKModel, link_paths
from unienv_sim.state import fields as f
from unienv_sim.state.kinematics import _rotate, body_poses_from_joints, compose_pose
from unienv_sim.state.layout import joint_slices

from ._binding import xyzw


class IsaacDifferentialIK:
    name = "isaaclab-differential-ik"

    def __init__(self, world, controller):
        self.world, self.node = world, controller
        self._solvers = {}

    def setup(self, ir, links, joints):
        model = self.model = IKModel(ir, links, joints)
        ids = {body.name: i for i, body in enumerate(model.ir.links)}
        selected = {joint.name: joint for joint in model.ir.joints}
        chain = [selected[name] for name in joints]
        self._targets = [ids[b] for b in model.bodies]
        self._children = [ids[j.child] for j in chain]
        self._axes = self.world._array([j.axis for j in chain])
        self._pivots = self.world._array([j.pivot for j in chain])
        self._rotational = self.world._array([j.type != "prismatic" for j in chain], torch.bool)
        self._valid = self.world._array([[j.name in link_paths(ir, (link,))[0] for j in chain] for link in links], torch.bool)
        self._offsets = self.world._array(model.offsets)
        self._lo, self._hi = self.world._array(model.lo), self.world._array(model.hi)
        self._solvers.clear()

    def _pose_jacobian(self, fixed, q):
        xp = self.world.backend
        fixed[:, self.model.selected] = q
        root = self.world._array(IDENTITY).expand(len(q), 7)
        poses = body_poses_from_joints(self.model.ir, root, fixed, backend=xp, device=self.world.device)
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
            live[:, [joint_slices(w.asset_ir(self.node.entity))[j][0] for j in self.node.gripper_joints]] = self.node._grip_command[rows]
        fixed = live[:, self.model.full_ids].clone()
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
    def __init__(self, world, *args, solver="native", impl=None, **kwargs):
        if solver == "native":
            solver = IsaacDifferentialIK(world, self)
        super().__init__(world, *args, solver=solver, **kwargs)

    def pre_environment_step(self, dt, *, priority=0):
        if self._action is not None and self.gripper_joints and isinstance(self.solver, IsaacDifferentialIK):
            width = len(self._arm)
            self._grip_command = self._action[:, self._pose_size:].clamp(self._lo[width:], self._hi[width:])
        try:
            super().pre_environment_step(dt, priority=priority)
        finally:
            self._grip_command = None
