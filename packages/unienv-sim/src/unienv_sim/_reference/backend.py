"""Deterministic in-memory joint integrator and analytic box / link-origin point renderer (not a simulator)."""

from dataclasses import dataclass
from pathlib import Path

import numpy as np
from unienv_interface.backends import NumpyComputeBackend
from unienv_interface.space import BoxSpace, DictSpace

from ..assets.asset import Asset, AssetHandle
from ..assets.ir import AssetIR, Box
from ..scene.sample import mask_ids
from ..state import fields as f
from ..state.arrays import to_numpy
from ..state.kinematics import rotate, compose_pose, relative_pose
from ..state.layout import joint_slices, slot_asset_key, slot_entity, split_slot_assets
from ..state.slots import (assign_active_choices, assign_choice_in_place, set_empty_slot_pose,
                           slot_choice_out_of_range, validate_slot_rows)
from ..state.spaces import entity_state_space, slot_active_space, slot_choice_space
from ..world import EntityIndex, Renderer, SimWorld
from ..world.segmentation import SEG_OUTPUTS
from .spec import BACKEND, CAMERA


@dataclass(frozen=True)
class MemoryHandle(AssetHandle):
    _ir: AssetIR
    _role: str
    _overrides: object

    def prepare(self):
        # This synthetic handle has no external source or target conversion.
        pass

    @property
    def ir(self):
        return self._ir

    @property
    def role(self):
        return self._role

    @property
    def overrides(self):
        return self._overrides

    @property
    def source_path(self):
        return None

    @property
    def supplied(self):
        return False

    @property
    def consistency(self):
        return None


class MemoryAsset(Asset):
    """Canonical authored IR only; bypasses file import/export for local verification."""

    @property
    def sources(self):
        return {"*": Path(f"{self.name}.memory")}

    def handle(self, backend, role):
        return MemoryHandle(self.ir, role, self.overrides)


class _Points:
    def _build_points(self, scene, sample, visuals):
        self._cameras = self.render_cameras(scene)
        sample = self.render_sample(sample)
        self._camera_pose = {name: sample.values[name]["pose"].copy() for name in self._cameras}
        self._mounts = {}
        self._points = []
        slots = {slot.name: slot for slot in scene.slots}
        split = split_slot_assets(scene, visuals)
        body_assets = {}
        for entity in scene.entity_names():
            if entity in slots:
                slot = slots[entity]
                for choice, obj in enumerate(slot.choices):
                    key = slot_asset_key(entity, obj.name)
                    ir = visuals[key].ir
                    state_name = slot_entity(entity, obj.name) if entity in split else entity
                    body_assets.setdefault(state_name, ir)
                    self._points.extend((state_name, i, key, link, entity, choice)
                                        for i, link in enumerate(ir.links))
            else:
                ir = visuals[entity].ir
                body_assets[entity] = ir
                self._points.extend((entity, i, entity, link, None, None) for i, link in enumerate(ir.links))
        self._boxes = [tuple(g for g in point[3].visuals if isinstance(g.geometry, Box)) for point in self._points]
        for camera in self._cameras.values():
            if isinstance(camera.intrinsics, str):
                raise ValueError("Reference cameras require explicit Intrinsics, not a preset")
            if camera.mount is not None:
                entity, name = camera.mount
                ir = body_assets[entity]
                links = [link.name for link in ir.links]
                frame = next((frame for frame in ir.frames if frame.name == name), None)
                if frame is None:
                    self._mounts[camera.name] = (entity, links.index(name), None)
                else:
                    offset = np.asarray((*frame.origin.position, *frame.origin.quat))
                    self._mounts[camera.name] = (entity, links.index(frame.link), offset)
        self.render_calls = 0
        self.sync_calls = 0

    def update_scene(self, sample, mask=None):
        sample = self.render_sample(sample)
        for name in self._cameras:
            if name in sample.values:
                self._camera_pose[name][sample.env_ids] = sample.values[name]["pose"]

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
            for label, (entity, index, _, _, slot, choice) in enumerate(self._points, 1):
                body = relative_pose(pose, state[entity][f.BODY_POSE][:, index])
                x, y, z = body[:, :3].T
                active = state[entity].get(f.ACTIVE, np.ones(len(ids), dtype=bool))
                if slot is not None:
                    active = active & (state[slot][f.SLOT_CHOICE] == choice)
                boxes = self._boxes[label - 1]
                if boxes:
                    u, v = np.meshgrid(np.arange(w), np.arange(h))
                    rays = np.stack(((u - k.cx) / k.fx, (v - k.cy) / k.fy, np.ones((h, w))), axis=-1)
                    for box in boxes:
                        offset = np.asarray((*box.origin.position, *box.origin.quat))
                        geometry = compose_pose(state[entity][f.BODY_POSE][:, index], offset)
                        local = relative_pose(geometry, pose)
                        half = np.asarray(box.geometry.size) / 2
                        for i in np.flatnonzero(active):
                            origin = local[i, :3]
                            direction = rotate(local[i, 3:], rays, NumpyComputeBackend)
                            parallel = np.abs(direction) < 1e-12
                            inv = np.divide(1., direction, out=np.zeros_like(direction), where=~parallel)
                            a, b = (-half - origin) * inv, (half - origin) * inv
                            entry = np.where(parallel, -np.inf, np.minimum(a, b)).max(axis=-1)
                            exit = np.where(parallel, np.inf, np.maximum(a, b)).min(axis=-1)
                            z_hit = np.where(entry >= camera.near, entry, exit)
                            hit = (entry <= exit) & ~(parallel & (np.abs(origin) > half)).any(axis=-1)
                            hit &= (z_hit >= camera.near) & (z_hit <= camera.far) & (z_hit < depth[i])
                            depth[i][hit], seg[i][hit] = z_hit[hit], label
                    continue
                for i in np.nonzero(active & (z >= camera.near) & (z <= camera.far))[0]:
                    u = round(k.fx * x[i] / z[i] + k.cx)
                    v = round(k.fy * y[i] / z[i] + k.cy)
                    if 0 <= u < w and 0 <= v < h and z[i] < depth[i, v, u]:
                        depth[i, v, u], seg[i, v, u] = z[i], label
            rgb = np.stack(((seg * 47) % 256, (seg * 71) % 256, (seg * 97) % 256), axis=-1).astype(np.uint8)
            frames = {"depth": depth, "rgb": rgb}
            for key in outputs.keys() & SEG_OUTPUTS:
                palette = np.array([0, *(self.segmentation.geom_id(key[4:], asset, link.name)
                                         for _, _, asset, link, _, _ in self._points)], dtype=np.int32)
                frames[key] = palette[seg]
            result[name] = {key: (np.repeat(((seg > 0) * 255).astype(np.uint8)[..., None], 3, axis=-1)
                                  if key == "rgb" and variant == "flat" else frames[key])
                            for key, variant in outputs.items()}
        return result


def _host(value):
    if value is None or not hasattr(value, "__dlpack__") or isinstance(value, np.ndarray):
        return value
    return to_numpy(value)


class ReferenceRenderer(_Points, Renderer):
    capabilities = CAMERA.render.capabilities

    def build(self, scene, sample, physics_assets, visual_assets, roles):
        self._build_points(scene, sample, visual_assets)

    def sync(self, state, mask=None):
        self.sync_calls += 1
        self.snapshot = {entity: {key: _host(value) for key, value in data.items()} for entity, data in state.items()}
        self._synced_ids = mask_ids(_host(mask), self.batch_size)

    def render(self, requests, mask=None):
        ids = mask_ids(_host(mask), self.batch_size)
        state = self.snapshot
        if not np.array_equal(ids, self._synced_ids):
            # A synced snapshot is packed in mask order. Smaller render
            # requests (e.g. hosted frame chunks) can reuse its selected rows.
            rows = np.searchsorted(self._synced_ids, ids)
            if np.any(rows >= len(self._synced_ids)) or not np.array_equal(self._synced_ids[rows], ids):
                raise ValueError("Reference renderer needs a synced snapshot for the requested envs")
            state = {name: {key: value[rows] for key, value in fields.items()} for name, fields in state.items()}
        return self._render_points(state, requests, ids)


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
        rigid = dict(self._irs)
        for slot in self._slots.values():
            if slot.name in self.split_slots:
                rigid[slot.name] = None
                for obj in slot.choices:
                    entity = slot_entity(slot.name, obj.name)
                    rigid[entity] = self.asset_ir(entity)
            else:
                rigid[slot.name] = self.asset_ir(slot.name)
        spaces = {entity: entity_state_space(ir, self.batch_size, backend=xp, dtype=xp.float32)
                  for entity, ir in rigid.items()}
        self._variant_owner = {}
        for name, slot in self._slots.items():
            spaces[name][f.SLOT_CHOICE] = slot_choice_space((c.name for c in slot.choices), self.batch_size,
                                                              backend=xp, allow_empty=slot.allow_empty)
            if name in self.split_slots:
                for obj in slot.choices:
                    entity = slot_entity(name, obj.name)
                    self._variant_owner[entity] = name
                    spaces[entity][f.ACTIVE] = slot_active_space(self.batch_size, backend=xp)
            elif len(slot.choices) > 1 and f.JOINT_POS in spaces[name].keys():
                old = spaces[name][f.JOINT_POS]
                variants = [entity_state_space(self.asset_ir(slot_asset_key(name, c.name)), self.batch_size,
                                               backend=xp, dtype=xp.float32)[f.JOINT_POS] for c in slot.choices]
                spaces[name][f.JOINT_POS] = BoxSpace(xp, low=np.minimum.reduce([s.low for s in variants]),
                                                     high=np.maximum.reduce([s.high for s in variants]),
                                                     shape=old.shape, dtype=old.dtype, metadata=old.metadata)
        self._space = DictSpace(xp, spaces)
        self._fields = {entity: {key: np.zeros(space[key].shape, dtype=space[key].dtype) for key in space.keys()}
                        for entity, space in spaces.items()}
        self._index = {}
        for entity, ir in rigid.items():
            joints = () if ir is None else tuple(j.name for j in ir.movable_joints)
            bodies = ((entity,) if ir is None or (entity in self._slots and len(ir.links) == 1) else
                      tuple(link.name for link in ir.links))
            self._index[entity] = EntityIndex(joints, bodies, tuple(range(len(joints))), tuple(range(len(bodies))))
        self._cached = None

    def reload_envs(self, sample, mask):
        self.lifecycle.append("reload_envs")
        self.apply_reset_sample(sample, mask)

    def reset_envs(self, mask=None):
        self.lifecycle.append("reset_envs")

    def apply_reset_sample(self, sample, mask=None):
        if "render" in self.roles:
            self.update_scene(sample, mask)

    def park_slot_choice(self, slot, choice, pose, mask):
        ids = self.env_ids(mask)
        self._variants[slot][ids, choice] = pose
        self._visible[slot][ids, choice] = False

    @property
    def state_space(self):
        return self.overlay_controller_space(self._space)

    @property
    def index(self):
        return self._index

    @property
    def native(self):
        return self

    def state(self, mask=None):
        if mask is None and self._cached is not None:
            return self.overlay_controller_state(self._cached)
        rows = slice(None) if mask is None else self.env_ids(mask)
        result = {}
        for entity, fields in self._fields.items():
            result[entity] = {k: arr[rows].copy() if mask is None else arr[rows] for k, arr in fields.items()}
            if (slot := self._slots.get(entity)) is not None and slot.allow_empty:
                row = result[entity][f.SLOT_CHOICE] == -1
                empty = {key: np.zeros_like(value[row]) for key, value in result[entity].items() if key != f.SLOT_CHOICE}
                set_empty_slot_pose(empty, self.asset_ir(entity) if entity not in self.split_slots else None)
                for key, value in empty.items():
                    result[entity][key][row] = value
            for value in result[entity].values():
                value.flags.writeable = False
        if mask is None:
            self._cached = result
        return self.overlay_controller_state(result, mask)

    def write_state(self, fields, mask=None):
        fields, commit_controller = self.stage_controller_write(fields, mask)
        ids = self.env_ids(mask)
        patches = {}
        slots = set()
        for entity, values in fields.items():
            target = self._fields[entity]
            if entity in self._slots:
                slots.add(entity)
            elif entity in self._variant_owner:
                slots.add(self._variant_owner[entity])
            for key, value in values.items():
                if key in (f.BODY_POSE, f.BODY_TWIST):
                    continue  # derived
                array = np.asarray(value)
                shape = (len(ids), *target[key].shape[1:])
                if key in (f.SLOT_CHOICE, f.ACTIVE):
                    validate_slot_rows(array, shape, backend=NumpyComputeBackend, name=entity, activity=key == f.ACTIVE)
                elif array.shape != shape:
                    raise ValueError(f"Unexpected shape {array.shape} for {entity}.{key}")
                if key == f.SLOT_CHOICE and slot_choice_out_of_range(
                        array, len(self._slots[entity].choices), allow_empty=self._slots[entity].allow_empty).any():
                    raise ValueError(f"Invalid choice for {entity!r}")
                array = array.astype(target[key].dtype, copy=False)
                patches.setdefault(entity, {})[key] = array

        self.complete_slot_writes(fields, patches, ids, mask)
        writes = {(entity, key): v for entity, data in patches.items() for key, v in data.items()}
        choices = {}
        for name in slots:
            old = self._fields[name][f.SLOT_CHOICE][ids]
            choice = writes.get((name, f.SLOT_CHOICE), old).copy()
            if name in self.split_slots:
                explicit = np.full(len(ids), (name, f.SLOT_CHOICE) in writes, dtype=bool)
                choice = assign_active_choices(choice, ((i, writes.get((slot_entity(name, obj.name), f.ACTIVE)))
                                                         for i, obj in enumerate(self._slots[name].choices)),
                                               assign=assign_choice_in_place, explicit_rows=explicit,
                                               conflict_message=f"Conflicting active choices for {name!r}")
                for i, obj in enumerate(self._slots[name].choices):
                    enabled = writes.get((slot_entity(name, obj.name), f.ACTIVE))
                    if enabled is not None and not np.array_equal(enabled, choice == i):
                        raise ValueError(f"{name!r} must have exactly one active choice per environment")
            if self.slot_modes[name] == "reload" and not np.array_equal(choice, self._scene_values[name]["choice"][ids]):
                raise ValueError(f"Slot {name!r} requires a full reload to change choices")
            choices[name] = choice

        for (entity, key), array in writes.items():
            self._fields[entity][key][ids] = array
        for name, choice in choices.items():
            root = self._fields[name]
            root[f.SLOT_CHOICE][ids] = choice
            self._visible[name][ids] = False
            visible = choice >= 0 if self._slots[name].allow_empty else slice(None)
            self._visible[name][ids[visible], choice[visible]] = True
            for i, obj in enumerate(self._slots[name].choices):
                active = ids[choice == i]
                if name in self.split_slots:
                    variant = self._fields[slot_entity(name, obj.name)]
                    variant[f.ACTIVE][ids] = choice == i
                    for key in (f.ROOT_POSE, f.ROOT_TWIST):
                        if (name, key) in writes:
                            variant[key][active] = root[key][active]
                        else:
                            root[key][active] = variant[key][active]
                self._variants[name][active, i] = root[f.ROOT_POSE][active]
                if self.slot_modes[name] == "park":
                    inactive = ids[choice != i]
                    self._variants[name][inactive, i] = self.slot_parking_pose(name, i, len(inactive))
        self._cached = None
        commit_controller()

    def set_actuator_targets(self, entity, kind, values, actuator_ids=None, mask=None):
        ids = self.env_ids(mask)
        ir = self.asset_ir(entity)
        key = f.ACTUATOR_TARGET_FIELDS[kind]
        actuator_ids = ([i for i, a in enumerate(ir.actuators) if a.kind == kind] if actuator_ids is None else
                        list(actuator_ids))
        slices = joint_slices(ir)
        for i in actuator_ids:
            if not 0 <= i < len(ir.actuators) or ir.actuators[i].kind != kind:
                raise ValueError(f"Invalid {kind} actuator ID {i}")
            if slices[ir.actuators[i].joint][1] != 1:
                raise ValueError("Reference actuation requires a scalar joint transmission")
        values = np.asarray(values)
        if values.shape != (len(ids), len(actuator_ids)):
            raise ValueError("Joint target rows must match the selected environments and actuators")
        if actuator_ids:
            self._fields[entity][key][np.ix_(ids, actuator_ids)] = values
            self._cached = None

    def step(self):
        dt = self.world_timestep

        def advance(fields, ir, ids):
            q, v = fields[f.JOINT_POS][ids], fields[f.JOINT_VEL][ids]
            target = q.copy()
            slices = joint_slices(ir)
            for i, a in enumerate(ir.actuators):
                j, width, k, _ = slices[a.joint]
                if width != 1:
                    continue
                if a.kind == "position":
                    target[:, j] = fields[f.ACTUATOR_TARGET_POS][ids, i]
                elif a.kind == "velocity":
                    target[:, j] += dt * fields[f.ACTUATOR_TARGET_VEL][ids, i]
                elif a.kind == "effort":
                    target[:, j] += dt * (v[:, k] + dt * fields[f.ACTUATOR_EFFORT][ids, i])
            for joint in ir.movable_joints:
                j, width, _, _ = slices[joint.name]
                if width == 1 and joint.limits:
                    target[:, j] = np.clip(target[:, j], joint.limits.lower, joint.limits.upper)
            position_servos = {a.joint for a in ir.actuators if a.kind == "position"}
            limits = {joint.name: joint.limits for joint in ir.movable_joints if joint.limits is not None}
            for coupling in ir.couplings:
                follower, n, _, _ = slices[coupling.follower]
                if n != 1:
                    continue
                if coupling.leader is None:
                    target[:, follower] = coupling.offset
                    continue
                leader, m, _, _ = slices[coupling.leader]
                if m != 1:
                    continue
                # An affine equality does not tell us which side is actuated (e.g. ALOHA).
                # When only the follower has a position servo, drive the passive side from it.
                if (coupling.multiplier != 0 and coupling.follower in position_servos
                        and coupling.leader not in position_servos):
                    passive = (target[:, follower] - coupling.offset) / coupling.multiplier
                    bound = limits.get(coupling.leader)
                    target[:, leader] = np.clip(passive, bound.lower, bound.upper) if bound else passive
                target[:, follower] = coupling.multiplier * target[:, leader] + coupling.offset
            for j, width, k, _ in slices.values():
                if width == 1:
                    v[:, k] = (target[:, j] - q[:, j]) / dt
            fields[f.JOINT_VEL][ids] = v
            fields[f.JOINT_POS][ids] = target

        for entity, fields in self._fields.items():
            if f.JOINT_POS not in fields:
                continue
            if entity in self._slots:
                for i, obj in enumerate(self._slots[entity].choices):
                    ids = np.flatnonzero(fields[f.SLOT_CHOICE] == i)
                    advance(fields, self.asset_ir(slot_asset_key(entity, obj.name)), ids)
            else:
                ids = np.flatnonzero(fields[f.ACTIVE]) if f.ACTIVE in fields else slice(None)
                advance(fields, self.asset_ir(entity), ids)
        self._cached = None
        return dt

    def sync(self, state, mask=None):
        self.sync_calls += 1  # should never be needed on a fused world

    def render(self, requests, mask=None):
        state = self.state(mask)
        with_poses = {key: {**values, f.BODY_POSE: self.body_poses(key, state)} for key, values in state.items()}
        return self._render_points(with_poses, requests, self.env_ids(mask))
