"""Generic observation and joint-target nodes for end-to-end JAX rollouts."""
from types import SimpleNamespace
from typing import NamedTuple

from ._jax import jnp  # isort: skip

from unienv_interface.world import FuncWorldNode
from unienv_sim.nodes import ActuatorTargetNode, JointStateNode, LinkPoseNode, RootPoseNode
from unienv_sim.state import fields as f
from unienv_sim.state.kinematics import compose_pose, relative_pose


class _Node(FuncWorldNode):
    def __init__(self, world, name, entity, **config):
        self.world, self.name, self.entity = world, name, entity
        # Bind once to this functional world's static topology, not to a live simulator.
        layout = SimpleNamespace(backend=world.backend, device=world.device, batch_size=world.batch_size,
                                 state_space=world.state_space, index=world.index, scene=world,
                                 slot_modes=dict.fromkeys(world.slot_choice, "reload"), asset_ir=world.asset_ir)
        spec = self._generic(layout, name, entity, **config)
        spec.after_reload()
        self.observation_space, self.action_space = spec.observation_space, spec.action_space
        if self._generic is not RootPoseNode:
            self._binding = spec.binding()
            self._attach_binding()

    def _attach_binding(self):
        pass

    def initial(self, world_state, **kwargs):
        return world_state, None

    def reset(self, world_state, node_state, **kwargs):
        return world_state, None

    def _read(self, state, *fields):
        return self.world.state(state, fields=tuple((self.entity, k) for k in fields))[self.entity]


class FuncJointStateNode(_Node):
    """Canonical joint positions and velocities; same joint selection as JointStateNode."""

    _generic = JointStateNode

    def _attach_binding(self):
        self._columns = tuple((name, key, self.backend.asarray(ids, dtype=self.backend.default_index_dtype,
                                                               device=self.world.device))
                              for name, key, ids in self._binding.fields)

    def get_observation(self, world_state, node_state=None):
        fields = self._columns
        state = self._read(world_state, *(key for _, key, _ in fields))
        return {name: state[key][:, ids] for name, key, ids in fields}


class FuncLinkPoseNode(_Node):
    """World/base link and site poses in canonical wxyz convention."""

    _generic = LinkPoseNode

    def _attach_binding(self):
        self._column_ids = self.backend.asarray(self._binding.columns, dtype=self.backend.default_index_dtype,
                                               device=self.world.device)
        space = self.world.state_space[self.entity]
        dtype = space[f.BODY_POSE].dtype if f.BODY_POSE in space.keys() else space[f.ROOT_POSE].dtype
        self._local_poses = self.backend.asarray(self._binding.local_poses, dtype=dtype, device=self.world.device)

    def get_observation(self, world_state, node_state=None):
        binding = self._binding
        keys = (f.BODY_POSE, f.ROOT_POSE) if binding.frame == "base" else (f.BODY_POSE,)
        state = self._read(world_state, *keys)
        pose = compose_pose(state[f.BODY_POSE][:, self._column_ids], self._local_poses, self.backend)
        if binding.frame == "base":
            pose = relative_pose(state[f.ROOT_POSE][:, None], pose, self.backend)
        return {"position": pose[..., :3], "orientation": pose[..., 3:]}


class FuncRootPoseNode(_Node):
    """World-frame root pose and twist."""

    _generic = RootPoseNode

    def get_observation(self, world_state, node_state=None):
        state = self._read(world_state, f.ROOT_POSE, f.ROOT_TWIST)
        return {"pose": state[f.ROOT_POSE], "twist": state[f.ROOT_TWIST]}


class ActuatorCommand(NamedTuple):
    """Fixed-shape staged command, with independent validity for each environment."""
    action: object
    enabled: object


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
        binding = self._binding

        def read():
            keys = ((f.JOINT_POS, binding.command_field) if action is None else (binding.reference_field,))
            if binding.rate_limited and action is not None:
                keys = (*keys, binding.command_field)
            return self._read(world_state, *keys)

        if action is not None:
            action = jnp.asarray(action, dtype=self.action_space.dtype)
            if action.shape != self.action_space.shape:
                raise ValueError(f"mjx: expected {self.name!r} action shape {self.action_space.shape}, got {action.shape}")
        target = binding.physical_target(action, read)
        return self.world.set_actuator_targets(world_state, self.entity, binding.kind, target, binding.columns, mask)

    def initial(self, world_state, **kwargs):
        action = jnp.zeros(self.action_space.shape, dtype=self.action_space.dtype, device=self.world.device)
        return world_state, ActuatorCommand(action, jnp.zeros((self.world.batch_size,), dtype=bool, device=self.world.device))

    def reset(self, world_state, node_state, *, mask=None, **kwargs):
        if node_state is None or mask is None:
            return self.initial(world_state)
        return world_state, ActuatorCommand(node_state.action, node_state.enabled & ~self.world._mask(mask))

    def stage(self, world_state, command, action, mask=None):
        """Stage selected full-batch rows for the next step; ``None`` stages hold/zero."""
        command = self.initial(world_state)[1] if command is None else command
        mask = jnp.ones_like(command.enabled) if mask is None else self.world._mask(mask)
        if action is None:
            return ActuatorCommand(command.action, command.enabled & ~mask)
        value = jnp.asarray(action, dtype=self.action_space.dtype)
        if value.shape != self.action_space.shape:
            raise ValueError(f"mjx: expected {self.name!r} action shape {self.action_space.shape}, got {value.shape}")
        return ActuatorCommand(jnp.where(mask[:, None], value, command.action), command.enabled | mask)

    def set_next_action(self, world_state, node_state, action):
        return world_state, self.stage(world_state, node_state, action)

    def pre_environment_step(self, world_state, node_state, dt, *, priority=0):
        command = self.initial(world_state)[1] if node_state is None else node_state
        # Compute hold/zero on unstaged rows and apply the staged command only on
        # enabled rows, without changing the pytree structure through scan/reset.
        held = self.apply(world_state, None, ~command.enabled)
        applied = self.apply(held, command.action, command.enabled)
        return applied, ActuatorCommand(command.action, jnp.zeros_like(command.enabled))


class FuncSensorNode(FuncWorldNode):
    """Jittable readout of a native sensor contributed before the MJX build.

    Bind from a built stateful native sensor once on the host. The reader only
    retains static channel addresses and output spaces, never the adapter's
    current world state or host-side observation buffers.
    """

    def __init__(self, sensor):
        from unienv_sim_mujoco import sensors as native
        from .world import MjxWorld

        world = sensor.world
        if not isinstance(world, MjxWorld) or not world.is_built or sensor.computed != "native":
            raise ValueError("FuncSensorNode requires a built native MJX sensor")
        self.world, self.name = world.func_world, sensor.name
        self.observation_space = sensor.observation_space
        self.action_space = None
        self._limit = float(sensor.max_range) if isinstance(sensor, native.Range) else None
        if not isinstance(sensor, (native.IMU, native.ForceTorque, native.JointTorque, native.Range)):
            raise ValueError(f"Unsupported functional sensor {type(sensor).__name__}")
        self._channels = {key: tuple(col if isinstance(col, slice) else jnp.asarray(col, dtype=jnp.int32)
                                    for col in cols) for key, cols in sensor.channels.items()}

    def initial(self, world_state, **kwargs):
        return world_state, None

    def reset(self, world_state, node_state, **kwargs):
        return world_state, None

    def get_observation(self, world_state, node_state=None):
        data = world_state.data.sensordata
        result = {k: jnp.concatenate(tuple(data[:, col] for col in cols), axis=-1).astype(self.observation_space[k].dtype)
                  for k, cols in self._channels.items()}
        if self._limit is not None:
            z = result["range"]
            result["range"] = jnp.where((z >= 0) & (z <= self._limit), z, jnp.inf)
        return result
