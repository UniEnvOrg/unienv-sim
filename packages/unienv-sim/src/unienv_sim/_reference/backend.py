"""Deterministic in-memory joint integrator and link-origin point renderer (not a simulator)."""

from dataclasses import dataclass
from pathlib import Path

import numpy as np

from unienv_interface.space import BoxSpace, DictSpace
from unienv_interface.space.space_utils.metadata_utils import metadata

from ..assets.asset import Asset, AssetHandle
from ..assets.ir import AssetIR
from ..scene.sample import _mask_ids
from ..state import fields as f
from ..state.kinematics import compose_pose, relative_pose
from ..state.spaces import entity_state_space
from ..world import EntityIndex, Renderer, SimWorld
from .spec import BACKEND, CAMERA


@dataclass(frozen=True)
class MemoryHandle(AssetHandle):
    _ir: AssetIR
    _role: str

    @property
    def ir(self):
        return self._ir

    @property
    def role(self):
        return self._role

    @property
    def supplied(self):
        return False

    @property
    def consistency(self):
        return None


@dataclass(frozen=True)
class MemoryAsset(Asset):
    """Canonical authored IR only; bypasses file import/export for local verification."""

    _ir: AssetIR

    @property
    def name(self):
        return self._ir.name

    @property
    def ir(self):
        return self._ir

    @property
    def sources(self):
        return {"*": Path(f"{self.name}.memory")}

    def handle(self, backend, role):
        return MemoryHandle(self._ir, role)


class _Points:
    def _build_points(self, scene, sample, visuals):
        self._cameras = {camera.name: camera for camera in scene.cameras}
        self._camera_pose = {name: sample.values[name]["pose"].copy() for name in self._cameras}
        self._mounts = {}
        self._points = []
        slots = {slot.name for slot in scene.slots}
        for entity in scene.entity_names():
            if entity in slots:
                slot = next(slot for slot in scene.slots if slot.name == entity)
                ir = visuals[f"{entity}/{slot.choices[0].name}"].ir
                if len(ir.links) == 1:
                    self._points.append((entity, 0, entity))
                else:
                    self._points.extend((entity, i, f"{entity}/{link.name}") for i, link in enumerate(ir.links))
            else:
                ir = visuals[entity].ir
                for i, link in enumerate(ir.links):
                    self._points.append((entity, i, f"{entity}/{link.name}"))
        for camera in scene.cameras:
            if isinstance(camera.intrinsics, str):
                raise ValueError("Reference cameras require explicit Intrinsics, not a preset")
            if camera.mount is not None:
                entity, name = camera.mount
                ir = visuals[entity].ir
                links = [link.name for link in ir.links]
                frame = next((frame for frame in ir.frames if frame.name == name), None)
                if frame is None:
                    self._mounts[camera.name] = (entity, links.index(name), None)
                else:
                    offset = np.asarray((*frame.origin.position, *frame.origin.quat))
                    self._mounts[camera.name] = (entity, links.index(frame.link), offset)
        self.render_calls = 0
        self.sync_calls = 0

    def _update_points(self, sample):
        for name in self._cameras:
            if name in sample.values:
                self._camera_pose[name][sample.env_ids] = sample.values[name]["pose"]

    def segmentation_labels(self):
        return {0: "background", **{i: name for i, (_, _, name) in enumerate(self._points, 1)}}

    def _render_points(self, state, requests, ids):
        self.render_calls += 1
        result = {}
        for name, outputs in requests.items():
            camera = self._cameras[name]
            pose = self._camera_pose[name][ids]
            if name in self._mounts:
                entity, index, offset = self._mounts[name]
                parent = state[entity][f.BODY_POSE][:, index]
                if offset is not None:
                    parent = compose_pose(parent, offset)
                pose = compose_pose(parent, pose)
            w, h = camera.resolution
            depth = np.full((len(ids), h, w), np.inf, np.float32)
            seg = np.zeros((len(ids), h, w), np.int32)
            k = camera.intrinsics
            for label, (entity, index, _) in enumerate(self._points, 1):
                body = relative_pose(pose, state[entity][f.BODY_POSE][:, index])
                x, y, z = body[:, :3].T
                for i in np.nonzero((z >= camera.near) & (z <= camera.far))[0]:
                    u = round(k.fx * x[i] / z[i] + k.cx)
                    v = round(k.fy * y[i] / z[i] + k.cy)
                    if 0 <= u < w and 0 <= v < h and z[i] < depth[i, v, u]:
                        depth[i, v, u], seg[i, v, u] = z[i], label
            rgb = np.stack(((seg * 47) % 256, (seg * 71) % 256, (seg * 97) % 256), axis=-1).astype(np.uint8)
            frames = {"depth": depth, "seg": seg, "rgb": rgb}
            result[name] = {key: (np.repeat(((seg > 0) * 255).astype(np.uint8)[..., None], 3, axis=-1)
                                  if key == "rgb" and variant == "flat" else frames[key])
                            for key, variant in outputs.items()}
        return result


class ReferenceRenderer(_Points, Renderer):
    capabilities = CAMERA.render.capabilities

    def build(self, scene, sample, physics_assets, visual_assets, roles):
        self.roles = roles
        self._build_points(scene, sample, visual_assets)

    def update_scene(self, sample, mask=None):
        self._update_points(sample)

    def sync(self, state, mask=None):
        self.sync_calls += 1
        self.snapshot = state
        self._synced_ids = _mask_ids(mask, self.batch_size)

    def render(self, requests, mask=None):
        ids = _mask_ids(mask, self.batch_size)
        if not np.array_equal(ids, self._synced_ids):
            raise ValueError("Reference renderer needs a synced snapshot for the requested envs")
        return self._render_points(self.snapshot, requests, ids)


class ReferenceWorld(SimWorld, _Points, Renderer):
    capabilities = BACKEND.physics.capabilities
    render_capabilities = BACKEND.render.capabilities

    def __init__(self, scene, *, num_envs, device=None, seed=None, options=None):
        super().__init__(scene, num_envs=num_envs, device=device, seed=seed, options=options)
        time = float(self.options.get("timestep", scene.control_dt))
        if set(self.options) - {"timestep"} or not np.isfinite(time) or time <= 0:
            raise ValueError(f"Invalid reference physics options: {self.options}")
        self.world_timestep = self.world_subtimestep = time

    def build(self, scene, sample, physics_assets, visual_assets, roles):
        self.lifecycle = ["build"]
        self._irs = {entity.name: physics_assets[entity.name].ir for entity in (*scene.robots, *scene.objects)}
        self._slots = {s.name: s for s in scene.slots}
        self._variants = {slot.name: np.empty((self.batch_size, len(slot.choices), 7), dtype=np.float32)
                          for slot in scene.slots}
        self._visible = {name: np.zeros(poses.shape[:2], dtype=bool) for name, poses in self._variants.items()}
        if "render" in roles:
            self._build_points(scene, sample, visual_assets)

    def prepare(self, mask=None):
        self.lifecycle.append("prepare")

    def compile(self):
        self.lifecycle.append("compile")
        xp = self.backend
        slots = {name: self.asset_ir(f"{name}/{slot.choices[0].name}") for name, slot in self._slots.items()}
        spaces = {entity: entity_state_space(ir, self.batch_size, backend=xp, dtype=xp.float32)
                  for entity, ir in {**self._irs, **slots}.items()}
        for name, slot in self._slots.items():
            spaces[name][f.SLOT_CHOICE] = BoxSpace(xp, low=0, high=len(slot.choices) - 1,
                                                   shape=(self.batch_size,), dtype=xp.int32,
                                                   metadata=metadata("slot_choice", choices=[c.name for c in slot.choices]))
        self._space = DictSpace(xp, spaces)
        self._fields = {entity: {key: np.zeros(space[key].shape, dtype=space[key].dtype) for key in space.keys()}
                        for entity, space in spaces.items()}
        self._index = {}
        for entity, ir in {**self._irs, **slots}.items():
            joints = tuple(j.name for j in ir.movable_joints)
            bodies = (entity,) if entity in slots and len(ir.links) == 1 else tuple(link.name for link in ir.links)
            self._index[entity] = EntityIndex(joints, bodies, tuple(range(len(joints))), tuple(range(len(bodies))))
        self._cached = None

    def reload_envs(self, sample, mask):
        self.lifecycle.append("reload_envs")
        self.apply_reset_sample(sample, mask)

    def reset_envs(self, mask=None):
        self.lifecycle.append("reset_envs")

    def apply_reset_sample(self, sample, mask=None):
        if "render" in self.roles:
            self._update_points(sample)

    def park_slot_choice(self, slot, choice, pose, mask):
        ids = self._ids(mask)
        self._variants[slot][ids, choice] = pose
        self._visible[slot][ids, choice] = False

    @property
    def state_space(self):
        return self._space

    @property
    def index(self):
        return self._index

    @property
    def native(self):
        return self

    def state(self, mask=None):
        if mask is None and self._cached is not None:
            return self._cached
        rows = slice(None) if mask is None else self._ids(mask)
        result = {}
        for entity, fields in self._fields.items():
            result[entity] = {k: arr[rows].copy() if mask is None else arr[rows] for k, arr in fields.items()}
            for value in result[entity].values():
                value.flags.writeable = False
        if mask is None:
            self._cached = result
        return result

    def write_state(self, fields, mask=None):
        ids = self._ids(mask)
        writes = []
        for entity, values in fields.items():
            target = self._fields[entity]
            for key, value in values.items():
                if key in (f.BODY_POSE, f.BODY_TWIST):
                    continue  # derived, not writable in the point renderer
                array = np.asarray(value, dtype=target[key].dtype)
                if array.shape != (len(ids), *target[key].shape[1:]):
                    raise ValueError(f"Unexpected shape {array.shape} for {entity}.{key}")
                if key == f.SLOT_CHOICE:
                    if (not np.equal(array, value).all() or
                            ((array < 0) | (array >= len(self._slots[entity].choices))).any()):
                        raise ValueError(f"Invalid choice for {entity!r}")
                    if self.slot_modes[entity] == "reload" and not np.array_equal(array, self._scene_values[entity]["choice"][ids]):
                        raise ValueError(f"Slot {entity!r} requires a full reload to change choices")
                writes.append((target[key], array))
        for target, array in writes:
            target[ids] = array
        for entity in fields.keys() & self._slots.keys():
            choice = self._fields[entity][f.SLOT_CHOICE][ids]
            self._visible[entity][ids] = False
            self._visible[entity][ids, choice] = True
            self._variants[entity][ids, choice] = self._fields[entity][f.ROOT_POSE][ids]
            if self.slot_modes[entity] == "park" and f.SLOT_CHOICE in fields[entity]:
                for index in range(len(self._slots[entity].choices)):
                    inactive = ids[choice != index]
                    self._variants[entity][inactive, index] = self._park_pose(entity, index, len(inactive))
        self._cached = None

    def set_joint_targets(self, entity, kind, values, joint_ids=None, mask=None):
        ids = self._ids(mask)
        fields = self._fields[entity]
        joint_ids = np.arange(fields[f.JOINT_POS].shape[1]) if joint_ids is None else np.asarray(joint_ids)
        where = np.ix_(ids, joint_ids)
        values = np.asarray(values)
        if values.shape != (len(ids), len(joint_ids)):
            raise ValueError("Joint target rows must match the selected environments and joints")
        if kind not in {"position", "velocity", "effort"}:
            raise ValueError(f"Unknown joint target kind {kind!r}")
        fields[f.JOINT_TARGET_POS][where] = values if kind == "position" else fields[f.JOINT_POS][where]
        fields[f.JOINT_TARGET_VEL][where] = values if kind == "velocity" else 0
        fields[f.JOINT_EFFORT][where] = values if kind == "effort" else 0
        self._cached = None

    def step(self):
        dt = self.world_timestep
        for entity, fields in self._fields.items():
            if f.JOINT_POS not in fields:
                continue
            ir = self.asset_ir(entity)
            q, v = fields[f.JOINT_POS], fields[f.JOINT_VEL]
            cmd, vel, effort = (fields[f.JOINT_TARGET_POS], fields[f.JOINT_TARGET_VEL], fields[f.JOINT_EFFORT])
            # Position tracks immediately; velocity integrates; effort is a unit-inertia proxy.
            target = cmd + dt * (vel + np.where(effort != 0, v + dt * effort, 0))
            space = self._space[entity][f.JOINT_POS]
            target = np.clip(target, space.low, space.high)
            names = {j.name: i for i, j in enumerate(ir.movable_joints)}
            for coupling in ir.couplings:
                target[:, names[coupling.follower]] = coupling.multiplier * target[:, names[coupling.leader]] + coupling.offset
            v[:] = (target - q) / dt
            q[:] = target
            cmd[:] = np.where((vel != 0) | (effort != 0), target, cmd)
        self._cached = None
        return dt

    def sync(self, state, mask=None):
        self.sync_calls += 1  # should never be needed on a fused world

    def render(self, requests, mask=None):
        state = self.state(mask)
        with_poses = {key: {**values, f.BODY_POSE: self.body_poses(key, state)} for key, values in state.items()}
        return self._render_points(with_poses, requests, self._ids(mask))
