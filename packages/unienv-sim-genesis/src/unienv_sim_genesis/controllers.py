"""Batched Genesis IK behind the portable EEF action and state contract."""
from collections import Counter

import torch
from unienv_sim.controllers import EEFPoseController
from unienv_sim.controllers.ik_model import IKModel, retry_ik
from unienv_sim.errors import IKUnavailableError
from unienv_sim.state import fields as f
from unienv_sim.state.kinematics import compose_pose
from unienv_sim.state.layout import joint_slices


class GenesisIK:
    uses_gripper_command = True
    name = "genesis-native"
    home_retry_rows = None

    def __init__(self, world, controller):
        self.controller = controller
        self.world = world

    def setup(self, ir, links, joints):
        if self.world.hosted_physics:
            raise IKUnavailableError('Genesis native IK requires a local world; use solver="portable" with hosted physics.')
        # Keep the open-tree guards, using the same lowered IR as portable IK.
        model = IKModel(ir, links, joints)
        self.model = model
        self.bodies = model.bodies
        self.offsets = self.world._array(model.offsets)
        self.home = self.world._array(model.home)
        slices = joint_slices(ir)
        self.grip_columns = [slices[j][0] for j in self.controller.gripper_joints]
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

    def solve(self, target_poses, q_init, mask=None, *, gripper_command=None):
        w, node = self.world, self.controller
        rows = w._rows(mask)
        target, seed = w._array(target_poses)[rows], w._array(q_init)[rows]
        state = w.state(mask=mask)[node.entity]
        self.home_retry_rows = torch.zeros(len(rows), dtype=torch.bool, device=w.device)
        if not len(rows):
            return seed
        fixed = state[f.JOINT_POS].clone()
        grip = None if gripper_command is None else w._array(gripper_command)[rows]
        if grip is not None:
            fixed[:, self.grip_columns] = grip
        fixed = fixed[:, self.model.full_ids]
        world_target = compose_pose(state[f.ROOT_POSE][:, None], target, w.backend)
        # The solver takes body orientations and target points. A named TCP can
        # have both a translational and a rotational offset from its body.
        inv = self.offsets[:, 3:].clone()
        inv[:, 1:] *= -1
        pure_rotation = torch.cat((torch.zeros_like(self.offsets[:, :3]), inv), dim=-1)
        body_quat = compose_pose(world_target, pure_rotation, w.backend)[..., 3:]

        def solve(seed, packed):
            out = torch.empty_like(seed)
            env_ids = rows[packed]
            for binding, selected in w._bindings(node.entity, env_ids):
                envs = env_ids[selected]
                if not len(envs):
                    continue
                requested = packed[selected]
                native = binding.native
                links, qs, dofs = self.bindings[binding]
                initial = native.get_qpos(envs_idx=envs).clone()
                initial[:, qs] = seed[selected]
                if grip is not None:
                    grip_qs = [native.get_joint(j).qs_idx_local[0] for j in node.gripper_joints]
                    initial[:, grip_qs] = grip[requested]
                result = native.inverse_kinematics_multilink(
                    links, poss=world_target[requested, :, :3].unbind(1), quats=body_quat[requested].unbind(1),
                    local_points=self.offsets[:, :3].unbind(0), init_qpos=initial,
                    dofs_idx_local=dofs, envs_idx=envs, max_samples=1, max_solver_iters=50,
                    damping=.005, pos_tol=1e-5, rot_tol=1e-4,
                )
                out[selected] = result[:, qs]
            return out

        def errors(result, packed):
            return self.model.errors(target[packed], result, fixed[packed], backend=w.backend, device=w.device)

        result, self.home_retry_rows = retry_ik(solve, errors, seed, self.home, self.lo, self.hi,
                                               backend=w.backend, device=w.device)
        return result


class GenesisEEFPoseController(EEFPoseController):
    """Use portable IK by default; opt in to native Genesis IK with ``solver='native'``."""

    _default_solver = "portable"
    native_solver_factory = GenesisIK
