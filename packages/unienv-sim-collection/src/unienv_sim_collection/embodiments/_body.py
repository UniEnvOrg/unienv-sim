"""Position controls for non-arm joints on an embodiment."""
from unienv_interface.space.space_utils.metadata_utils import action_metadata
from unienv_sim.nodes import ActuatorTargetNode
from unienv_sim.nodes.generic import GenericNode


class BodyTargetNode(GenericNode):
    """Hold the last target (initially home) on absent actions.

    Coupled groups have identical coordinate limits and speed caps. They
    broadcast one command; the underlying node still applies the ordinary
    target slew limit at each drive.
    """
    pre_environment_step_priorities = {0}
    reset_priorities = {0}
    reads_state_after_step = True

    def __init__(self, world, name, entity, joints, *, coupled=False, max_joint_speed=None):
        super().__init__(world, name)
        self.joints, self.coupled = joints, coupled
        self._pending = False
        self.target = ActuatorTargetNode(world, name, entity, joints, max_joint_speed=max_joint_speed)

    def after_reload(self, *, priority=0, mask=None):
        self.target.after_reload(priority=priority, mask=mask)
        space = self.target.action_space
        self._pending = False
        if not self.coupled:
            self.action_space = space
            return
        self.action_space = self._box((1,), space.dtype, low=space.low[:, :1], high=space.high[:, :1],
                                      meta=action_metadata(control="joint", mode="absolute", target="position",
                                                           names=[self.joints[0]], normalized=False,
                                                           actuator_joints=list(self.joints)))
        self._scale = self._array([1.] * len(self.joints), space.dtype)

    def reset(self, **kwargs):
        self._pending = False
        self.target.reset(**kwargs)

    def set_next_action(self, action):
        self._pending = action is not None
        if self._pending and self.coupled:
            action = self._array(action, self.action_space.dtype)
            if action.shape != self.action_space.shape:
                raise ValueError(f"Expected {self.name!r} action shape {self.action_space.shape}, got {action.shape}")
            action = action * self._scale
        self.target.set_next_action(action)

    def pre_environment_step(self, dt, *, priority=0):
        if self._pending:
            self.target.pre_environment_step(dt, priority=priority)
            self._pending = False
