"""Portable observations and joint targets over the SimWorld and render contracts."""

from __future__ import annotations

import re
from functools import partial
from abc import ABCMeta
from collections.abc import Sequence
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

from ..state import fields as f
from ..state.kinematics import compose_pose, relative_pose
from ..state.layout import joint_slices
from ..world.camera_outputs import camera_output_space
from ..world.segmentation import SEG_OUTPUTS
from ..world.sim_world import ActuatorTargetKind, SimWorld

from .bindings import ActuatorTargetBinding, JointColumns, JointStateBinding, LinkPoseBinding, NotBoundError, _map_action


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
                and hasattr(selected, "_automatic_fallback") and selected._automatic_fallback(world, **kwargs)):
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
    """Position and wxyz orientation of requested links or IR frames, in world or base coordinates."""

    _override_kind = "LinkPose"
    interval_fusable = True
    reads_state_after_step = True

    def __init__(self, world: SimWorld, name: str, entity: str, links: Sequence[str],
                 frame: Literal["world", "base"] = "world"):
        super().__init__(world, name)
        self.entity = entity
        self.links = (links,) if isinstance(links, str) else tuple(links)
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
            if link in names:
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
        common = dict(frame=self.frame, body_names=list(self.links))
        self.observation_space = self._dict({
            "position": self._box((len(ids), 3), dtype=body.dtype, meta=proprio_metadata(units="m", **common)),
            "orientation": self._box((len(ids), 4), dtype=body.dtype,
                                     meta=proprio_metadata(units="1", rotation="quat_wxyz", **common)),
        })

    def get_observation(self):
        return self._observation_from_state(self.world.state())

    def observe_link_poses(self, body_poses, read_base_pose):
        """Observe bound mounts from a packed body table and a lazy base-pose reader."""
        pose = compose_pose(body_poses[:, self._ids], self._local, self.backend)
        if self.frame == "base":
            pose = relative_pose(read_base_pose()[:, None, :], pose, self.backend)
        return {"position": pose[..., :3], "orientation": pose[..., 3:]}

    def _observation_from_state(self, state):
        return self.observe_link_poses(self.world.body_poses(self.entity, state),
                                       lambda: state[self.entity][f.ROOT_POSE])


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
    """Joint-target actions. Deltas are relative to current positions/velocities or commanded effort.

    Normalized absolute actions linearly map [-1, 1] to finite target limits;
    normalized deltas map symmetrically over ± the physical target span.
    """

    _override_kind = "ActuatorTarget"
    interval_fusable = True
    pre_environment_step_priorities = {0}
    reset_priorities = {0}

    def __init__(self, world: SimWorld, name: str, entity: str, joints: Sequence[str] | None = None,
                 kind: ActuatorTargetKind = "position", mode: Literal["absolute", "delta"] = "absolute",
                 normalized: bool = False):
        super().__init__(world, name)
        if kind not in {"position", "velocity", "effort"} or mode not in {"absolute", "delta"}:
            raise ValueError(f"Unknown joint action kind/mode: {kind!r}/{mode!r}")
        self.entity, self.joints = entity, joints
        self.kind, self.mode, self.normalized = kind, mode, normalized
        self.control_timestep = world.scene.control_dt
        self._action = None

    @property
    def reads_state_after_step(self):
        return self.mode == "delta"

    def after_reload(self, *, priority=0, mask=None):
        ir = self.world.asset_ir(self.entity)
        matching = tuple(dict.fromkeys(a.joint for a in ir.actuators if a.kind == self.kind))
        joints = {matching[i] for i in resolve_names(matching, self.joints)}
        self._actuator_ids = ids = tuple(i for i, a in enumerate(ir.actuators)
                                         if a.kind == self.kind and a.joint in joints)
        if not ids:
            raise ValueError(f"Entity {self.entity!r} has no matching {self.kind} actuators")
        self._command_field = f.ACTUATOR_TARGET_FIELDS[self.kind]
        actuator_space = self.world.state_space[self.entity][self._command_field]
        self._reference = {"position": f.JOINT_POS, "velocity": f.JOINT_VEL, "effort": f.ACTUATOR_EFFORT}[self.kind]
        self._command_ids = self._array(ids, self.backend.default_index_dtype)
        layout = joint_slices(ir)
        by_name = {j.name: j for j in ir.movable_joints}
        low, high, reference_ids, scalar = [], [], [], []
        for i in ids:
            actuator = ir.actuators[i]
            joint = by_name[actuator.joint]
            q, nq, v, nv = layout[joint.name]
            scalar.append(nq == 1)
            reference_ids.append({"position": q, "velocity": v, "effort": i}[self.kind])
            limits = joint.limits
            lo, hi = -np.inf, np.inf
            if limits and nq == 1:
                if self.kind == "position":
                    lo, hi = limits.lower, limits.upper
                else:
                    bound = limits.velocity if self.kind == "velocity" else limits.effort
                    if bound is not None:
                        lo, hi = -bound, bound
            if self.kind != "position":
                bound = actuator.velocity_limit if self.kind == "velocity" else actuator.effort_limit
                if bound is not None:
                    lo, hi = max(lo, -bound), min(hi, bound)
            if actuator.ctrl_range is not None:
                lo, hi = max(lo, actuator.ctrl_range[0]), min(hi, actuator.ctrl_range[1])
            if lo > hi:
                raise ValueError(f"Conflicting limits for actuator {actuator.name!r}")
            low.append(lo)
            high.append(hi)
        if self.mode == "delta" and self.kind != "effort" and not all(scalar):
            raise ValueError("Delta position/velocity targets need a scalar joint transmission")
        self._reference_ids = self._array(reference_ids, self.backend.default_index_dtype)
        self._scalar = self._array(scalar, self.backend.default_boolean_dtype)
        dtype = actuator_space.dtype
        self._low, self._high = self._array(low, dtype), self._array(high, dtype)
        if self.mode == "delta":
            span = [hi - lo for lo, hi in zip(low, high)]
            low, high = [-x for x in span], span
        if self.normalized and not np.isfinite([low, high]).all():
            raise ValueError(f"Normalized {self.kind} actions require finite limits for all selected actuators")
        self._act_low, self._act_high = self._array(low, dtype), self._array(high, dtype)
        semantic = _subset_metadata(actuator_space, ids)
        self.action_space = self._box((len(ids),), dtype=dtype,
                                      low=-1.0 if self.normalized else self._act_low,
                                      high=1.0 if self.normalized else self._act_high,
                                      meta=action_metadata(control="joint", mode=self.mode, target=self.kind,
                                                           names=semantic.get("names"), normalized=self.normalized,
                                                           units=semantic.get("units"),
                                                           actuator_names=[ir.actuators[i].name for i in ids],
                                                           actuator_joints=[ir.actuators[i].joint for i in ids],
                                                           range=[low, high] if self.normalized else None))
        self._action = None

    def reset(self, *, priority=0, seed=None, mask=None, **kwargs):
        self._action = None

    def set_next_action(self, action):
        if action is not None:
            action = self._array(action, self.action_space.dtype)
            if action.shape != self.action_space.shape:
                raise ValueError(f"Expected {self.name!r} action shape {self.action_space.shape}, got {action.shape}")
        self._action = action

    def pre_environment_step(self, dt, *, priority=0):
        action, self._action = self._action, None
        target = self._physical_target(action, lambda: self.world.state()[self.entity])
        self.world.set_actuator_targets(self.entity, self.kind, target, self._actuator_ids)

    def binding(self) -> ActuatorTargetBinding:
        """Snapshot target columns and the pure mapper. Fetch again after a reload."""
        self._require_binding("_actuator_ids")
        xp = self.backend

        def copy(value):
            return xp.asarray(value, copy=True, device=self.device)

        space = self.action_space
        mapper = partial(_map_action, backend=xp, device=self.device, kind=self.kind, mode=self.mode,
                         reference=self._reference, command_field=self._command_field, normalized=self.normalized,
                         space=BoxSpace(xp, low=copy(space.low), high=copy(space.high), shape=space.shape,
                                        dtype=space.dtype, device=self.device),
                         scalar=copy(self._scalar), reference_ids=copy(self._reference_ids),
                         command_ids=copy(self._command_ids), act_low=copy(self._act_low),
                         act_high=copy(self._act_high), low=copy(self._low), high=copy(self._high))
        return ActuatorTargetBinding(self.kind, self._actuator_ids, self._command_field, self._reference, mapper)

    def _physical_target(self, action, read_state):
        return _map_action(action, read_state, backend=self.backend, space=self.action_space, device=self.device,
                           kind=self.kind, mode=self.mode, reference=self._reference, command_field=self._command_field,
                           normalized=self.normalized, scalar=self._scalar, reference_ids=self._reference_ids,
                           command_ids=self._command_ids, act_low=self._act_low, act_high=self._act_high,
                           low=self._low, high=self._high)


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
        spaces = {}
        for key in self.outputs:
            common = dict(source=camera.name, fps=1 / self._period, intrinsics=intrinsics,
                          camera_frame="opencv", **pipeline.output_metadata(camera.name, key, include_runtime=False))
            shape, dtype = camera_output_space(camera, key, self.backend)
            if key in {"rgb", "rgb_debug"}:
                spaces[key] = self._box(shape, dtype, 0, 255, meta=image_metadata(**common))
            elif key == "depth":
                spaces[key] = self._box(shape, dtype, 0, np.inf,
                                        meta=depth_metadata(geometry="visual", **common))
            elif key in SEG_OUTPUTS:
                labels = common["labels"]
                # UniEnv SpaceMetadata requires string keys, including nested maps.
                common["labels"] = {str(index): label for index, label in labels.items()}
                spaces[key] = self._box(shape, dtype, -1, max(labels),
                                        meta=metadata("segmentation", layout="HW", **common))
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
