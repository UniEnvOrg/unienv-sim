"""Generic observation and joint-target nodes for end-to-end JAX rollouts."""
from types import SimpleNamespace

import jax.numpy as jnp

from unienv_interface.world import FuncWorldNode
from unienv_sim.nodes import ActuatorTargetNode, JointStateNode, LinkPoseNode, RootPoseNode
from unienv_sim.state import fields as f
from unienv_sim.state.kinematics import compose_pose, relative_pose


class _Node(FuncWorldNode):
    def __init__(self, world, name, entity, **config):
        self.world, self.name, self.entity = world, name, entity
        # Run the same schema/index binding as the portable node, once on the host.
        # The binder has no access to dynamic state; observation/action execution
        # below takes all its numeric inputs from the functional state.
        layout = SimpleNamespace(backend=world.backend, device=world.device, batch_size=world.batch_size,
                                 state_space=world.state_space, index=world.index, slot_modes=world.slot_choice,
                                 scene=SimpleNamespace(control_dt=world.control_dt), asset_ir=world.asset_ir)
        self._spec = self._generic(layout, name, entity, **config)
        self._spec.after_reload()
        self.observation_space = self._spec.observation_space
        self.action_space = self._spec.action_space

    def initial(self, world_state, **kwargs):
        return world_state, None

    def reset(self, world_state, node_state, **kwargs):
        return world_state, None

    def _read(self, state, *fields):
        return self.world.state(state, fields=tuple((self.entity, k) for k in fields))[self.entity]


class FuncJointStateNode(_Node):
    """Canonical joint positions and velocities; same joint selection as JointStateNode."""

    _generic = JointStateNode

    def get_observation(self, world_state, node_state=None):
        spec = self._spec
        state = self._read(world_state, *spec._fields.values())
        return {name: state[key][:, spec._ids[name]] for name, key in spec._fields.items()}


class FuncLinkPoseNode(_Node):
    """World/base link and site poses in canonical wxyz convention."""

    _generic = LinkPoseNode

    def get_observation(self, world_state, node_state=None):
        spec = self._spec
        keys = (f.BODY_POSE, f.ROOT_POSE) if spec.frame == "base" else (f.BODY_POSE,)
        state = self._read(world_state, *keys)
        pose = compose_pose(state[f.BODY_POSE][:, spec._ids], spec._local, self.backend)
        if spec.frame == "base":
            pose = relative_pose(state[f.ROOT_POSE][:, None], pose, self.backend)
        return {"position": pose[..., :3], "orientation": pose[..., 3:]}


class FuncRootPoseNode(_Node):
    """World-frame root pose and twist."""

    _generic = RootPoseNode

    def get_observation(self, world_state, node_state=None):
        state = self._read(world_state, f.ROOT_POSE, f.ROOT_TWIST)
        return {"pose": state[f.ROOT_POSE], "twist": state[f.ROOT_TWIST]}


class FuncActuatorTargetNode(_Node):
    """Position, velocity or effort actions, including delta and normalized mapping.

    ``apply`` is the direct rollout API. The UniEnv hooks also support
    FuncWorldEnv and FuncWorldNodeBasedNode when attaching to an existing topology.
    """

    _generic = ActuatorTargetNode
    pre_environment_step_priorities = {0}
    reset_priorities = {0}

    def __init__(self, world, name, entity, **config):
        super().__init__(world, name, entity, **config)
        self.control_timestep = world.control_dt

    def apply(self, world_state, action, mask=None):
        spec = self._spec

        def read():
            keys = ((f.JOINT_POS, spec._command_field) if action is None else (spec._reference,))
            return self._read(world_state, *keys)

        if action is not None:
            action = jnp.asarray(action, dtype=self.action_space.dtype)
            if action.shape != self.action_space.shape:
                raise ValueError(f"mjx: expected {self.name!r} action shape {self.action_space.shape}, got {action.shape}")
        target = spec._physical_target(action, read)
        return self.world.set_actuator_targets(world_state, self.entity, spec.kind, target, spec._actuator_ids, mask)

    def set_next_action(self, world_state, node_state, action):
        return world_state, action

    def pre_environment_step(self, world_state, node_state, dt, *, priority=0):
        return self.apply(world_state, node_state), None
