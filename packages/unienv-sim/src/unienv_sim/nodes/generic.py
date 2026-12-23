"""Portable observations and joint targets over the SimWorld and render contracts."""

from __future__ import annotations

import re
from functools import partial
from dataclasses import replace
from abc import ABCMeta
from collections.abc import Mapping, Sequence
from numbers import Real
from typing import Literal

import numpy as np
from unienv_interface.space import BoxSpace, DictSpace
from unienv_interface.space.space_utils.metadata_utils import (
    action_metadata,
    depth_metadata,
    image_metadata,
    metadata,
    proprio_metadata,
)
from unienv_interface.world import WorldNode

from ..assets.actuators import joint_actuator_field
from ..assets.ir import SCALAR_JOINT_TYPES, Frame
from ..state import fields as f
from ..state.kinematics import compose_pose, relative_pose
from ..state.layout import joint_slices
from ..world.actuator_binding import ActuatorAdmission, refuse_actuator
from ..world.camera_outputs import camera_output_space
from ..world.segmentation import SEG_OUTPUTS
from ..world.sim_world import ActuatorTargetKind, SimWorld

from ._link_poses import LinkPoseFK
from ._named_actuation import NamedActionBinding, build_named, issue
from ._target_rate import bind_max_joint_speed
from .latency import issue_targets
from .bindings import (ActuatorTargetBinding, JointColumns, JointStateBinding, LinkPoseBinding, NotBoundError,
                       _ActuatorTargetLayout, _map_action, _map_rate_limited_action)


class _NodeKind(ABCMeta):
    def _provider(cls, world, impl, kwargs, *, automatic_fallback=True):
        from ..plugins.registry import configured_implementation, node_override_provider

        kind = cls.__dict__.get("_override_kind")
        backend = getattr(world, "backend_name", None)
        if not kind or not backend or impl == "generic":
            return "generic", cls
        distribution, override = node_override_provider(backend, kind, impl=impl)
        selected = override or cls
        if (automatic_fallback and selected is not cls and impl is None and configured_implementation(f"{backend}:{kind}") is None
                and hasattr(selected, "prefer_portable_sensor") and selected.prefer_portable_sensor(world, **kwargs)):
            return "generic", cls
        return distribution, selected

    def __call__(cls, world, *args, impl=None, **kwargs):
        distribution, selected = cls._provider(world, impl, kwargs)
        node = super().__call__(world, *args, **kwargs) if selected is cls else selected(world, *args, **kwargs)
        if "_sensor_kind" in cls.__dict__:
            world._sensor_choices[node.name]["provider"] = distribution
            nodes = getattr(world, "_composed_sensor_nodes", None)
            if nodes is not None:
                nodes[node.name] = node
        return node


class GenericNode(WorldNode, metaclass=_NodeKind):
    """Base class for portable nodes with optional backend implementations."""

    after_reload_priorities = {0}

    def __init__(self, world, name):
        self.world, self.name = world, name

    def __getattribute__(self, name):
        if name in {"observation_space", "action_space", "context_space"}:
            world = self.world
            if not getattr(world, "scene_frozen", True):
                from ..scene.contributions import SceneOpenError

                raise SceneOpenError(f"Cannot read {self.name}.{name}: the scene is still open; "
                                     "spaces depend on the complete scene")
        return super().__getattribute__(name)

    def _require_binding(self, field):
        if not hasattr(self, field):
            raise NotBoundError(f"Node {self.name!r} needs after_reload before retrieving a binding")

    def _array(self, data, dtype=None):
        return self.backend.asarray(data, dtype=dtype, device=self.device)

    def _checked_action(self, action):
        space = self.action_space
        action = self._array(action, space.dtype)
        if action.shape != space.shape:
            raise ValueError(f"Expected {self.name!r} action shape {space.shape}, got {action.shape}")
        if self.world.debug and not self.backend.all(self.backend.isfinite(action)):
            raise ValueError("Expected finite action values")
        return action

    def _box(self, shape, dtype=None, low=-np.inf, high=np.inf, *, meta):
        dtype = self.backend.default_floating_dtype if dtype is None else dtype
        return BoxSpace(self.backend, low=low, high=high, dtype=dtype, device=self.device,
                        shape=(self.world.batch_size, *shape), metadata={"fallbacks": [], **meta})

    def _dict(self, spaces):
        return DictSpace(self.backend, spaces, device=self.device)


def resolve_names(names, selectors):
    """Return sorted unique indices for exact names or full-match regex selectors."""
    if selectors is None:
        return tuple(range(len(names)))
    found = set()
    for query in ([selectors] if isinstance(selectors, str) else selectors):
        matches = [names.index(query)] if query in names else [i for i, name in enumerate(names) if re.fullmatch(query, name)]
        if not matches:
            raise ValueError(f"No names match {query!r}; available: {', '.join(names)}")
        found.update(matches)
    if not found:
        raise ValueError("No joints selected")
    return tuple(sorted(found))


def _subset_metadata(space, ids):
    result = dict(space.metadata)
    for key in ("names", "units"):
        if isinstance(result.get(key), (list, tuple)):
            result[key] = [result[key][i] for i in ids]
    return result


class JointStateNode(GenericNode):
    """Canonical joint position and velocity observations; names or regexes select joints."""

    _override_kind = "JointState"
    interval_fusable = True
    reads_state_after_step = True

    def __init__(self, world: SimWorld, name: str, entity: str, joints: Sequence[str] | None = None):
        super().__init__(world, name)
        self.entity, self.joints = entity, joints

    def binding(self) -> JointStateBinding:
        """Snapshot columns from the current layout. Fetch again after a reload."""
        self._require_binding("_column_layout")
        return self._column_layout

    def after_reload(self, *, priority=0, mask=None):
        entity_space = self.world.state_space[self.entity]
        names = self.world.index[self.entity].joint_names
        selected = [names[i] for i in resolve_names(names, self.joints)]
        if not selected:
            raise ValueError(f"Entity {self.entity!r} has no movable joints")
        slices = entity_space[f.JOINT_POS].metadata["joint_slices"]
        self._fields = {"joint_position": f.JOINT_POS, "joint_velocity": f.JOINT_VEL}
        q_ids, v_ids, subset = [], [], {}
        for name in selected:
            q, nq, v, nv = slices[name]
            subset[name] = (len(q_ids), nq, len(v_ids), nv)
            q_ids.extend(range(q, q + nq))
            v_ids.extend(range(v, v + nv))
        self._ids, self._all, spaces = {}, set(), {}
        for (name, field), ids in zip(self._fields.items(), (q_ids, v_ids)):
            src = entity_space[field]
            self._ids[name] = take = self._array(ids, self.backend.default_index_dtype)
            if ids == list(range(src.shape[-1])):
                self._all.add(name)
            meta = _subset_metadata(src, ids)
            meta.update(joint_names=selected, joint_slices=subset)
            for key in ("joint_frames", "joint_rotation"):
                if key in meta:
                    meta[key] = {j: m for j, m in meta[key].items() if j in subset}
            spaces[name] = self._box((len(ids),), dtype=src.dtype, low=src.low[..., take],
                                     high=src.high[..., take], meta=meta)
        self.observation_space = self._dict(spaces)
        self._column_layout = JointStateBinding(tuple(JointColumns(name, field, tuple(ids))
                                                     for (name, field), ids in zip(self._fields.items(), (q_ids, v_ids))))

    def get_observation(self):
        return self._observation_from_state(self.world.state())

    def read_joint_observations(self, read_field):
        """Read only selected joint leaves through a native state-field reader."""
        return {name: read_field(field)[:, self._ids[name]] for name, field in self._fields.items()}

    def _observation_from_state(self, state, *, outbound=False):
        fields = state[self.entity]
        observations = {}
        for name, key in self._fields.items():
            field = fields[key]
            if name in self._all and getattr(self.world, "_immutable_state_leaves", False):
                # Shared immutable JAX snapshot: callers must not donate it or mutate it via DLPack.
                observations[name] = field
                continue
            # Restrict zero-copy to immutable, owning NumPy snapshots. A
            # renderer/host may otherwise reuse a writable simulator buffer
            # while the wire encoder is attaching it.
            if (outbound and name in self._all and isinstance(field, np.ndarray)
                    and field.flags.owndata and field.flags.c_contiguous and not field.flags.writeable):
                observations[name] = field
            else:
                observations[name] = field[:, self._ids[name]]
        return observations


class LinkPoseNode(GenericNode):
    """Position and wxyz orientation of requested links or IR frames, in world or base coordinates.

    Pass a Frame for an explicit link-local pose; string lookup is body-first.
    """

    _override_kind = "LinkPose"
    interval_fusable = True
    reads_state_after_step = True

    def __init__(self, world: SimWorld, name: str, entity: str, links: str | Frame | Sequence[str | Frame],
                 frame: Literal["world", "base"] = "world"):
        super().__init__(world, name)
        self.entity = entity
        self.links = (links,) if isinstance(links, (str, Frame)) else tuple(links)
        if frame not in {"world", "base"} or not self.links:
            raise ValueError("Links must be non-empty and frame must be 'world' or 'base'")
        self.frame = frame

    def binding(self) -> LinkPoseBinding:
        """Snapshot mount columns and offsets. Fetch again after a reload."""
        self._require_binding("_mount_layout")
        return self._mount_layout

    def after_reload(self, *, priority=0, mask=None):
        names = self.world.index[self.entity].body_names
        frames = ({} if self.entity in self.world.slot_modes else
                  {frame.name: frame for frame in self.world.asset_ir(self.entity).frames})
        ids, local = [], []
        for link in self.links:
            if isinstance(link, Frame):
                ids.append(names.index(link.link))
                local.append((*link.origin.position, *link.origin.quat))
            elif link in names:
                ids.append(names.index(link))
                local.append((0, 0, 0, 1, 0, 0, 0))
            elif link in frames:
                frame = frames[link]
                ids.append(names.index(frame.link))
                local.append((*frame.origin.position, *frame.origin.quat))
            else:
                raise ValueError(f"Entity {self.entity!r} has no link/frame {link!r}")
        space = self.world.state_space[self.entity]
        root = space[f.ROOT_POSE]
        body = space[f.BODY_POSE] if f.BODY_POSE in space.keys() else root
        self._ids = self._array(ids, self.backend.default_index_dtype)
        self._local = self._array(local, body.dtype)
        self._mount_layout = LinkPoseBinding(tuple(ids), tuple(local), self.frame)
        self._fk, self._fk_slice = LinkPoseFK(tuple(ids)), slice(None)
        common = dict(frame=self.frame, body_names=[link.name if isinstance(link, Frame) else link for link in self.links])
        self.observation_space = self._dict({
            "position": self._box((len(ids), 3), dtype=body.dtype, meta=proprio_metadata(units="m", **common)),
            "orientation": self._box((len(ids), 4), dtype=body.dtype,
                                     meta=proprio_metadata(units="1", rotation="quat_wxyz", **common)),
        })

    def get_observation(self):
        return self._observation_from_state(self.world.state())

    def observe_link_poses(self, body_poses, read_base_pose):
        """Observe bound mounts from a packed body table and a lazy base-pose reader."""
        return self._observe_selected(body_poses[:, self._ids], read_base_pose)

    def _observe_selected(self, poses, read_base_pose):
        pose = compose_pose(poses, self._local, self.backend)
        if self.frame == "base":
            pose = relative_pose(read_base_pose()[:, None, :], pose, self.backend)
        return {"position": pose[..., :3], "orientation": pose[..., 3:]}

    def _observation_from_state(self, state):
        fields = state[self.entity]
        if f.BODY_POSE in fields or self.entity in self.world.split_slots:
            return self.observe_link_poses(self.world.body_poses(self.entity, state), lambda: fields[f.ROOT_POSE])
        poses = self._fk.read(self.world, self.entity, fields)
        return self._observe_selected(poses[:, self._fk_slice], lambda: fields[f.ROOT_POSE])


class RootPoseNode(GenericNode):
    """Observation: pose (N, 7) and twist (N, 6) of the entity's root, in the world frame."""

    _override_kind = "RootPose"
    interval_fusable = True
    reads_state_after_step = True

    def __init__(self, world: SimWorld, name: str, entity: str):
        super().__init__(world, name)
        self.entity = entity

    def after_reload(self, *, priority=0, mask=None):
        space = self.world.state_space[self.entity]
        self.observation_space = self._dict({"pose": space[f.ROOT_POSE], "twist": space[f.ROOT_TWIST]})

    def get_observation(self):
        return self._observation_from_state(self.world.state())

    def _observation_from_state(self, state):
        fields = state[self.entity]
        return {"pose": fields[f.ROOT_POSE], "twist": fields[f.ROOT_TWIST]}


class ActuatorTargetNode(GenericNode):
    """Joint or named actuator targets, bound once the world is compiled.

    ``actuators=`` selects exact names in policy order and uses one absolute
    action per drive. Fixed-sum drives use the actuator coordinate, not a
    joint angle; on an absent action they leave the existing command intact.
    ``joints=`` retains the legacy joint target, delta, and speed semantics.
    Deltas are relative to current positions/velocities or commanded effort.

    Normalized absolute actions linearly map [-1, 1] to finite target limits;
    normalized deltas map symmetrically over ± the physical target span.
    For position targets, ``max_joint_speed`` limits the change from the last
    commanded target each control step, in rad/s or m/s. A map caps only the
    named joints. ``None`` leaves targets unchanged by the rate limiter.

    ``gravity_compensation`` adds this fraction of the current gravity load
    before effort clipping, once per control interval. Zero (default) leaves
    the drive unchanged. Requires direct scalar position or velocity servos.
    """

    _override_kind = "ActuatorTarget"
    pre_environment_step_priorities = {0}
    reset_priorities = {0}

    def __init__(self, world: SimWorld, name: str, entity: str, joints: Sequence[str] | None = None,
                 kind: ActuatorTargetKind = "position", mode: Literal["absolute", "delta"] = "absolute",
                 normalized: bool = False, *, actuators: Sequence[str] | None = None,
                 max_joint_speed: float | Mapping[str, float] | None = None, gravity_compensation: float = 0.):
        super().__init__(world, name)
        if kind not in {"position", "velocity", "effort"} or mode not in {"absolute", "delta"}:
            raise ValueError(f"Unknown joint action kind/mode: {kind!r}/{mode!r}")
        if max_joint_speed is not None and kind != "position":
            raise ValueError("max_joint_speed requires kind='position'")
        if actuators is not None:
            if joints is not None:
                raise ValueError('Specify actuators= or joints=, not both')
            if mode != 'absolute' or max_joint_speed is not None:
                raise ValueError('Named actuator actions currently require absolute mode and no joint speed limiter')
            actuators = (actuators,) if isinstance(actuators, str) else tuple(actuators)
            if (not actuators or any(not isinstance(name,str) or not name for name in actuators)
                    or len(set(actuators)) != len(actuators)):
                raise ValueError('Expected unique nonempty exact actuator names')
        self.entity, self.joints, self.actuators = entity, joints, actuators
        self.kind, self.mode, self.normalized = kind, mode, normalized
        if not isinstance(gravity_compensation, Real) or not np.isfinite(gravity_compensation) or gravity_compensation < 0:
            raise ValueError("gravity_compensation must be finite and nonnegative")
        self.gravity_compensation = float(gravity_compensation)
        self._feedforward = None
        if self.gravity_compensation:
            if actuators is not None or kind == "effort":
                refuse_actuator(world, entity, name, "gravity_compensation requires joint position or velocity targets")
            if getattr(world, "scene_frozen", True):
                self._declare_feedforward(world)
            else:
                world.bind_on_freeze(self._declare_feedforward)
        self.max_joint_speed = max_joint_speed
        self.control_timestep = world.scene.control_dt
        self._action = None
        self._target_layout = None
        self._action_fields = ()
        self._binding_report = ()

    def _declare_feedforward(self, world):
        if not hasattr(world, "bind_gravity_feedforward"):
            refuse_actuator(world, self.entity, self.name, "This adapter does not support gravity_compensation")
        # Reserve per-environment actuator parameters before native compilation.
        world._needs_gravity_feedforward = True

    def _bind_feedforward(self, ir, ids, by_name):
        entity = self.entity
        spec = next((s for s in (*self.world.scene.robots, *self.world.scene.objects) if s.name == entity), None)
        if spec is None or spec.disable_gravity or any(link.gravity_compensation for link in ir.links):
            refuse_actuator(self.world, entity, self.name,
                            "gravity_compensation requires a non-slot entity without body gravity cancellation")
        for i in ids:
            drive = ir.actuators[i]
            if (drive.kind != self.kind or drive.tendon is not None or by_name[drive.joint].type not in SCALAR_JOINT_TYPES
                    or sum(a.joint == drive.joint for a in ir.actuators) != 1):
                refuse_actuator(self.world, entity, drive.name,
                                "gravity_compensation requires one direct scalar servo per selected joint")
        return self.world.bind_gravity_feedforward(entity, ids)

    @property
    def action_space(self):
        layout = self._target_layout
        return None if layout is None else layout.space

    @property
    def action_fields(self):
        """Compiled action-column descriptions in policy order."""
        self._bound_target()
        return self._action_fields

    @property
    def binding_report(self):
        """Per-column implementation and documented limitations."""
        self._bound_target()
        return self._binding_report

    @property
    def reads_state_after_step(self):
        return self.mode == "delta" or self.max_joint_speed is not None or self.actuators is not None

    @property
    def interval_fusable(self):
        return self.actuators is None and not self.gravity_compensation

    def after_reload(self, *, priority=0, mask=None):
        entity, kind, mode, normalized = self.entity, self.kind, self.mode, self.normalized
        ir = self.world.asset_ir(entity)
        if self.actuators is not None:
            self._target_layout = None
            self._target_layout = layout = build_named(self, ir, self.actuators)
            self._action_fields, self._binding_report = layout.fields, layout.admission
            self._action = None
            return
        matching = tuple(dict.fromkeys(a.joint for a in ir.actuators if a.command_kind == kind))
        joints = {matching[i] for i in resolve_names(matching, self.joints)}
        ids = tuple(i for i, a in enumerate(ir.actuators)
                    if a.command_kind == kind and a.joint in joints)
        if not ids:
            raise ValueError(f"Entity {entity!r} has no matching {kind} actuators")
        command_field = f.ACTUATOR_TARGET_FIELDS[kind]
        actuator_space = self.world.state_space[entity][command_field]
        reference = {"position": f.JOINT_POS, "velocity": f.JOINT_VEL, "effort": f.ACTUATOR_EFFORT}[kind]
        command_ids = self._array(ids, self.backend.default_index_dtype)
        layout = joint_slices(ir)
        by_name = {j.name: j for j in ir.movable_joints}
        low, high, reference_ids, scalar = [], [], [], []
        for i in ids:
            actuator = ir.actuators[i]
            joint = by_name[actuator.joint]
            q, nq, v, nv = layout[joint.name]
            scalar.append(nq == 1)
            reference_ids.append({"position": q, "velocity": v, "effort": i}[kind])
            limits = joint.limits
            lo, hi = -np.inf, np.inf
            if limits and nq == 1:
                if kind == "position":
                    lo, hi = limits.lower, limits.upper
                else:
                    bound = limits.velocity if kind == "velocity" else limits.effort
                    if bound is not None:
                        lo, hi = -bound, bound
            if kind != "position":
                bound = actuator.velocity_limit if kind == "velocity" else actuator.effort_limit
                if bound is not None:
                    lo, hi = max(lo, -bound), min(hi, bound)
            if actuator.ctrl_range is not None:
                lo, hi = max(lo, actuator.ctrl_range[0]), min(hi, actuator.ctrl_range[1])
            if lo > hi:
                raise ValueError(f"Conflicting limits for actuator {actuator.name!r}")
            low.append(lo)
            high.append(hi)
        physical = tuple(zip(low, high))
        if mode == "delta" and kind != "effort" and not all(scalar):
            raise ValueError("Delta position/velocity targets need a scalar joint transmission")
        reference_ids = self._array(reference_ids, self.backend.default_index_dtype)
        scalar = self._array(scalar, self.backend.default_boolean_dtype)
        dtype = actuator_space.dtype
        target_low, target_high = self._array(low, dtype), self._array(high, dtype)
        if mode == "delta":
            span = [hi - lo for lo, hi in zip(low, high)]
            low, high = [-x for x in span], span
        if normalized and not np.isfinite([low, high]).all():
            raise ValueError(f"Normalized {kind} actions require finite limits for all selected actuators")
        act_low, act_high = self._array(low, dtype), self._array(high, dtype)
        semantic = _subset_metadata(actuator_space, ids)
        joint_names = tuple(ir.actuators[i].joint for i in ids)
        max_change, speed_metadata = bind_max_joint_speed(self.max_joint_speed, joint_names, self.control_timestep,
                                                         backend=self.backend, dtype=dtype, device=self.device)
        space = self._box((len(ids),), dtype=dtype,
                          low=-1.0 if normalized else act_low, high=1.0 if normalized else act_high,
                          meta=action_metadata(control="joint", mode=mode, target=kind,
                                               names=semantic.get("names"), normalized=normalized,
                                               units=semantic.get("units"),
                                               gravity_compensation=self.gravity_compensation or None,
                                               actuator_names=[ir.actuators[i].name for i in ids],
                                               actuator_joints=list(joint_names), max_joint_speed=speed_metadata,
                                               range=[low, high] if normalized else None))
        mapper = partial(_map_action, backend=self.backend, device=self.device, space=space,
                         kind=kind, mode=mode, reference=reference, command_field=command_field,
                         normalized=normalized, scalar=scalar, reference_ids=reference_ids, command_ids=command_ids,
                         act_low=act_low, act_high=act_high, low=target_low, high=target_high)
        if max_change is not None:
            mapper = partial(_map_rate_limited_action, max_change=max_change, **mapper.keywords)
        if self.gravity_compensation:
            self._feedforward = self._bind_feedforward(ir, ids, by_name)
            if mask is not None:
                self._feedforward(0., mask)
        self._target_layout = _ActuatorTargetLayout(entity, kind, ids, space, mapper)
        self._action_fields = tuple(replace(joint_actuator_field(ir.actuators[i], by_name[ir.actuators[i].joint],
                                                source_range=physical[col]),
                                            policy_range=(-1.,1.) if normalized else (low[col],high[col]))
                                    for col,i in enumerate(ids))
        self._binding_report = tuple(ActuatorAdmission(field, 'legacy_joint_targets') for field in self._action_fields)
        self._action = None

    def reset(self, *, priority=0, seed=None, mask=None, **kwargs):
        self._action = None
        if self._feedforward is not None:
            self._feedforward(0., mask)

    def set_next_action(self, action):
        self._action = None if action is None else self._checked_action(action)

    def pre_environment_step(self, dt, *, priority=0):
        action, self._action = self._action, None
        layout = self._bound_target()
        if isinstance(layout, NamedActionBinding):
            issue(self, layout, action)
            return
        target = layout.mapper(action, lambda: self.world.state()[layout.entity])
        issue_targets(self.world, layout.entity, layout.kind, target, layout.columns)
        if self._feedforward is not None:
            self._feedforward(self.gravity_compensation)

    def _bound_target(self):
        layout = self._target_layout
        if layout is None:
            raise NotBoundError(f"Node {self.name!r} needs after_reload before retrieving a binding")
        return layout

    def binding(self) -> ActuatorTargetBinding | NamedActionBinding:
        """Snapshot the last successful layout. Fetch again after a successful reload."""
        layout = self._bound_target()
        return layout if isinstance(layout, NamedActionBinding) else layout.snapshot()

    def _physical_target(self, action, read_state):
        layout = self._bound_target()
        if isinstance(layout, NamedActionBinding):
            if action is None:
                raise ValueError('Named targets need an action for a dense physical-target vector')
            return layout.target(action, self.backend)
        return layout.mapper(action, read_state)


class CameraNode(GenericNode):
    """Batched camera outputs at the requested period; due cameras are rendered together."""

    after_reload_priorities = {-50}
    after_reset_priorities = {-50}
    post_environment_step_priorities = {-50}

    def __init__(self, world: SimWorld, name: str, camera: str, outputs: Sequence[str] | None = None):
        super().__init__(world, name)
        self._camera_name = camera
        self._requested_outputs = None if outputs is None else tuple(outputs)
        self.control_timestep = world.scene.control_dt
        self._elapsed = 0.0

    def stream_codec_options(self, *, key_interval: int = 60) -> dict:
        """Lossless, per-camera defaults for UniEnv's ``RemoteClient(stream_codecs=...)``.

        Call after building the env. Passing this offer opts this camera's RGB
        and metric depth leaves into ``rgb-delta`` and ``depth-xor``. Other
        cameras and segmentation stay stateless. This is for a hosted
        ``RemoteEnv``; it does not change split-renderer or simulator RPCs.
        """
        if type(key_interval) is not int or not 1 <= key_interval <= 10000:
            raise ValueError("key_interval must be an integer from 1 to 10000")
        if not hasattr(self, "outputs"):
            raise NotBoundError(f"Camera {self.name!r} needs after_reload before selecting codecs")
        codecs = {}
        for kind, codec, outputs in (("image", "rgb-delta", ("rgb", "rgb_debug")),
                                     ("depth", "depth-xor", ("depth", "range"))):
            if any(output in self.outputs for output in outputs):
                codecs[kind] = dict(codec=codec, key_interval=key_interval, sources=[self.camera.name])
        return codecs

    def after_reload(self, *, priority=0, mask=None):
        camera = next((spec for spec in self.world.scene.cameras if spec.name == self._camera_name), None)
        if camera is None:
            raise ValueError(f"No camera {self._camera_name!r} in scene")
        self.camera = camera
        self.outputs = tuple(camera.outputs if self._requested_outputs is None else self._requested_outputs)
        if not self.outputs or any(key not in camera.outputs for key in self.outputs):
            raise ValueError(f"Camera {camera.name!r} does not provide requested outputs {self.outputs}")
        self._period = camera.period or self.control_timestep
        k = camera.intrinsics
        intrinsics = [[k.fx, 0, k.cx], [0, k.fy, k.cy], [0, 0, 1]]
        pipeline = self.world.render_pipeline
        # Space metadata is JSON data negotiated once, never a per-frame observation.
        lens = camera.distortion
        masks = {}
        calibration = {}
        spaces = {}
        for key in self.outputs:
            if not lens.is_default:
                from ..cameras.lens import rays

                effective = pipeline.output_camera(camera.name, key)
                route_lens = effective.distortion
                # A stereo-resolution boolean list is large. Reuse it across
                # outputs of the same route rather than expanding it per plane.
                if id(route_lens) not in masks:
                    _, valid = rays(camera.resolution, k, route_lens)
                    masks[id(route_lens)] = valid.tolist()
                calibration = dict(distortion=dict(model=lens.model, coefficients=lens.coefficients,
                                                    max_angle=lens.max_angle), valid=masks[id(route_lens)])
            common = dict(source=camera.name, fps=1 / self._period, intrinsics=intrinsics,
                          camera_frame="opencv", **calibration, **pipeline.output_metadata(camera.name, key, include_runtime=False))
            shape, dtype = camera_output_space(camera, key, self.backend)
            if key in {"rgb", "rgb_debug"}:
                spaces[key] = self._box(shape, dtype, 0, 255, meta=image_metadata(**common))
            elif key in ("depth", "range"):
                spaces[key] = self._box(shape, dtype, 0, np.inf,
                                        meta=depth_metadata(geometry="visual", **common))
            elif key in SEG_OUTPUTS:
                labels = common["labels"]
                spaces[key] = self._box(shape, dtype, -1, max(labels),
                                        meta=metadata("segmentation", layout="HW", **common))
            elif key == "position":
                spaces[key] = self._box(shape, dtype, meta=metadata("position", layout="HWC", **common))
            elif key == "normals":
                spaces[key] = self._box(shape, dtype, -1, 1,
                                        meta=metadata("normals", layout="HWC", **common))
            else:
                raise ValueError(f"No observation schema for camera output {key!r}")
        self.observation_space = self._dict(spaces)
        self.after_reset(priority=priority, mask=mask)

    def after_reset(self, *, priority=0, mask=None):
        if mask is None or bool(self.backend.all(self._array(mask))):
            self._elapsed = 0.0
        self.world.render_pipeline.schedule(self.camera.name, self.outputs, mask)

    def post_environment_step(self, dt, *, priority=0):
        self._elapsed += float(dt)
        if self._elapsed + 1e-9 * self._period >= self._period:
            self._elapsed = max(0, self._elapsed - self._period)
            self.world.render_pipeline.schedule(self.camera.name, self.outputs, None)

    def get_observation(self):
        return self.world.render_pipeline.observation(self.camera.name, self.outputs)
