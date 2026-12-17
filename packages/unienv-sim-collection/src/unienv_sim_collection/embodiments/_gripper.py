"""The normalized position actuator contract for parallel grippers."""
from unienv_interface.space.space_utils.metadata_utils import action_metadata

from unienv_sim.assets.ir import SCALAR_JOINT_TYPES
from unienv_sim.nodes.generic import GenericNode
from unienv_sim.nodes.latency import issue_targets
from unienv_sim.state import fields

from ._profiles import GripperProfile


class GripperActionNode(GenericNode):
    """One scalar per environment, mapped to all of a gripper's position drives."""

    pre_environment_step_priorities = {0}
    reset_priorities = {0}

    def __init__(self, world, name, entity, gripper: GripperProfile):
        super().__init__(world, name)
        self.entity, self.gripper = entity, gripper
        self._action = None

    def after_reload(self, *, priority=0, mask=None):
        profile = self.gripper
        ir = self.world.asset_ir(self.entity)
        scalar = {joint.name for joint in ir.movable_joints if joint.type in SCALAR_JOINT_TYPES}
        command = dict(zip(profile.joints, zip(profile.scale, profile.offset)))
        drives = [(i, a.joint) for i, a in enumerate(ir.actuators)
                  if a.kind == "position" and a.joint in command]
        if not set(command) <= scalar or set(command) != {j for _, j in drives}:
            raise ValueError(f"{self.name}: each gripper joint needs a scalar position drive")
        self._drives = tuple(i for i, _ in drives)
        dtype = self.world.state_space[self.entity][fields.ACTUATOR_TARGET_POS].dtype
        self._scale, self._offset = (self._array([command[j][i] for _, j in drives], dtype) for i in (0, 1))
        self.action_space = self._box((1,), dtype, low=profile.open, high=profile.close,
                                      meta=action_metadata(control="gripper", mode="absolute", normalized=True,
                                                           names=["gripper"], units="1"))
        self._action = None

    def reset(self, *, priority=0, seed=None, mask=None, **kwargs):
        self._action = None

    def set_next_action(self, action):
        self._action = None if action is None else self._array(action, self.action_space.dtype)

    def pre_environment_step(self, dt, *, priority=0):
        action, self._action = self._action, None
        if action is not None:
            action = self.backend.clip(action, self.gripper.open, self.gripper.close)
            issue_targets(self.world, self.entity, "position", action * self._scale + self._offset, self._drives)
