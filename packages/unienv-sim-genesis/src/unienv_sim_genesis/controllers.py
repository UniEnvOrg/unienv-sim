"""Batched Genesis IK behind the portable EEF action and state contract."""
from collections import Counter

import torch

from unienv_sim.controllers import EEFPoseController
from unienv_sim.controllers._ik_model import IKModel, link_paths
from unienv_sim.state import fields as f
from unienv_sim.state.kinematics import compose_pose

from ._native.couplings import tendon_couplings


class GenesisIK:
    name = "genesis-native"

    def __init__(self, world, controller):
        self.controller = controller
        self.world = world

    def setup(self, ir, links, joints):
        # Native IK solves open-tree FK, not closed-loop constraints. Apply the
        # portable path guards as well, including generated tendon equalities.
        from dataclasses import replace

        model = IKModel(replace(ir, couplings=tuple(c for _, c in tendon_couplings(ir, ir.name))), links, joints)
        self.joint_names = tuple(joints)
        _, self.bodies, offsets = link_paths(ir, links)
        self.offsets = self.world._array(offsets)
        self.lo, self.hi = self.world._array(model.lo), self.world._array(model.hi)
        self.bindings = {}
        for binding, _ in self.world._bindings(self.controller.entity, self.world._rows(None)):
            native = binding.native
            native_joints = [native.get_joint(name) for name in joints]
            self.bindings[binding] = (
                [native.get_link(name) for name in self.bodies],
                binding.ids([j.qs_idx_local[0] for j in native_joints]),
                binding.ids([j.dofs_idx_local[0] for j in native_joints]),
            )
        if len(links) > self.world.native.options.rigid.IK_max_targets:
            raise ValueError("Too many Genesis IK targets; increase options['rigid']['IK_max_targets'] or use portable IK")
        repeated = [body for body, count in Counter(self.bodies).items() if count > 1]
        if repeated:
            raise ValueError(f"Genesis IK requires distinct native target bodies (repeated: {repeated}); use portable IK")

    def solve(self, target_poses, q_init, mask=None):
        w, node = self.world, self.controller
        rows = w._rows(mask)
        target, seed = w._array(target_poses)[rows], w._array(q_init)[rows]
        state = w.state(mask=mask)[node.entity]
        target = compose_pose(state[f.ROOT_POSE][:, None], target, w.backend)
        # The solver takes body orientations and target points. A named TCP can
        # have both a translational and a rotational offset from its body.
        inv = self.offsets[:, 3:].clone()
        inv[:, 1:] *= -1
        pure_rotation = torch.cat((torch.zeros_like(self.offsets[:, :3]), inv), dim=-1)
        body_quat = compose_pose(target, pure_rotation, w.backend)[..., 3:]
        grip = node._native_grip
        out = torch.empty_like(seed)
        for binding, selected in w._bindings(node.entity, rows):
            envs = rows[selected]
            if not len(envs):
                continue
            native = binding.native
            links, qs, dofs = self.bindings[binding]
            initial = native.get_qpos(envs_idx=envs).clone()
            initial[:, qs] = seed[selected].clamp(self.lo, self.hi)
            if grip is not None:
                grip_qs = [native.get_joint(j).qs_idx_local[0] for j in node.gripper_joints]
                initial[:, grip_qs] = grip[envs]
            result = native.inverse_kinematics_multilink(
                links, poss=target[selected, :, :3].unbind(1), quats=body_quat[selected].unbind(1),
                local_points=self.offsets[:, :3].unbind(0), init_qpos=initial,
                dofs_idx_local=dofs, envs_idx=envs, max_samples=1, max_solver_iters=50,
                damping=.005, pos_tol=1e-5, rot_tol=1e-4,
            )
            out[selected] = result[:, qs].clamp(self.lo, self.hi)
        return out


class GenesisEEFPoseController(EEFPoseController):
    """Use native Genesis IK; ``solver='portable'`` keeps the portable PyRoki path."""

    def __init__(self, world, *args, solver="native", impl=None, **kwargs):
        self._native_grip = None
        if solver == "native":
            solver = GenesisIK(world, self)
        super().__init__(world, *args, solver=solver, **kwargs)

    def pre_environment_step(self, dt, *, priority=0):
        if self._action is not None and self.gripper_joints and isinstance(self.solver, GenesisIK):
            width = len(self._arm)
            self._native_grip = self._action[:, self._pose_size:].clamp(self._lo[width:], self._hi[width:])
        try:
            super().pre_environment_step(dt, priority=priority)
        finally:
            self._native_grip = None
