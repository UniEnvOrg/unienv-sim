"""Translate sampled rows into the canonical state packet for a build or reset."""
import numpy as np

from ..state import fields as f
from ..state.kinematics import compose_pose
from ..state.layout import (
    joint_reference_position,
    joint_slices,
    slot_asset_key,
    slot_entity,
)


def _joint_defaults(self, key, ir, selected_ids, values):
    linear = {joint.name for joint in ir.movable_joints if joint.type == "prismatic"}
    scale = self._built_asset_scales.get(key, 1.)
    overrides = {binding.target: binding.value(values["overrides"]) * (scale if binding.target in linear else 1.)
                 for binding in self.physics_plan.override_bindings.get(key, ()) if binding.field == "default_position"}
    overrides.update(values.get("initial_joint_positions", {}))
    slices = joint_slices(ir)
    unknown = overrides.keys() - slices.keys()
    if unknown:
        raise ValueError(f"Unknown initial joints on {ir.name!r}: {sorted(unknown)}")
    coords = []
    for j in ir.movable_joints:
        _, width, _, _ = slices[j.name]
        m = len(selected_ids)
        if j.name in overrides:
            q = np.asarray(overrides[j.name][selected_ids], dtype=float)
            if width == 1 and q.shape == (m,):
                q = q[:, None]
            if q.shape != (m, width):
                raise ValueError(f"Initial {j.name!r} must supply {width} coordinates per row")
        else:
            q = np.broadcast_to(joint_reference_position(j), (m, width))
        if j.type in ("spherical", "floating"):
            q = q.copy()
            norm = np.linalg.norm(q[:, -4:], axis=1, keepdims=True)
            if not np.all(np.isfinite(norm) & (norm > 0)):
                raise ValueError(f"Initial {j.name!r} quaternion must be finite and nonzero")
            q[:, -4:] /= norm
        coords.append(q)
    return np.concatenate(coords, axis=1) if coords else np.empty((len(selected_ids), 0))


def _rigid_fields(space, pose, ir, q, choices=None, active=None):
    n = len(pose)
    data = {f.ROOT_POSE: pose, f.ROOT_TWIST: np.zeros((n, 6))}
    if choices is not None:
        data[f.SLOT_CHOICE] = choices
    if active is not None:
        data[f.ACTIVE] = active
    if ir is not None and q is not None:
        if f.JOINT_POS in space.keys():
            data[f.JOINT_POS] = q
            data[f.JOINT_VEL] = np.zeros((n, space[f.JOINT_VEL].shape[1]))
        if f.COUPLING_ACTIVE in space.keys():
            data[f.COUPLING_ACTIVE] = np.ones((n, len(ir.couplings)), dtype=bool)
        if ir.actuators:
            targets = np.zeros((n, len(ir.actuators)))
            slices = joint_slices(ir)
            for i, actuator in enumerate(ir.actuators):
                start, width, _, _ = slices[actuator.joint]
                if actuator.command_kind == "position" and width == 1:
                    targets[:, i] = q[:, start]
            data.update({f.ACTUATOR_TARGET_POS: targets, f.ACTUATOR_TARGET_VEL: np.zeros_like(targets),
                         f.ACTUATOR_EFFORT: np.zeros_like(targets)})
    return data


def sampled_slot_fields(world, slot, obj, space):
    """Defaults for a shared choice reactivated from empty, using this episode's samples."""
    values = world._scene_values[slot.name]
    choice = values["choices"][obj.name]
    pose = compose_pose(values["pose"], choice["pose"])
    key = slot_asset_key(slot.name, obj.name)
    ir = world.asset_ir(key)
    q = _joint_defaults(world, key, ir, np.arange(world.batch_size), choice)
    return _rigid_fields(space, pose, ir, q)


def write_initial_state(self, ids, mask):
    fields = {}
    n = len(ids)

    def initial(entity, pose, ir=None, q=None, choices=None, active=None):
        space = self.state_space[entity]
        data = _rigid_fields(space, pose, ir, q, choices, active)
        fields[entity] = {key: self.convert_initial_state_array(value, space[key])
                          for key, value in data.items() if key in space.keys()}

    for entity in (*self.scene.robots, *self.scene.objects):
        values = self._scene_values[entity.name]
        pose = values["base_pose" if "base_pose" in values else "pose"][ids]
        ir = self.asset_ir(entity.name)
        initial(entity.name, pose, ir, _joint_defaults(self, entity.name, ir, ids, values))

    for slot in self.scene.slots:
        values = self._scene_values[slot.name]
        indices = values["choice"][ids]
        split = slot.name in self.split_slots
        representative = None if split else self.asset_ir(slot.name)
        local = np.empty((n, 7))
        q = None if split else np.empty((n, sum(v[1] for v in joint_slices(representative).values())))
        for i, obj in enumerate(slot.choices):
            selected = indices == i
            local_pose = values["choices"][obj.name]["pose"][ids]
            local[selected] = local_pose[selected]
            key = slot_asset_key(slot.name, obj.name)
            variant = self.asset_ir(key)
            choice_values = values["choices"][obj.name]
            if split:
                initial(slot_entity(slot.name, obj.name), compose_pose(values["pose"][ids], local_pose),
                        variant, _joint_defaults(self, key, variant, ids, choice_values), active=selected)
            else:
                q[selected] = _joint_defaults(self, key, variant, ids[selected], choice_values)
        initial(slot.name, compose_pose(values["pose"][ids], local), representative, q, choices=indices)
    for spec in self.scene.deformables:
        from ..assets.deformables import initial_deformable_state

        fields[spec.name] = initial_deformable_state(spec, self.rest_geometry(spec.name),
                                                     self._scene_values[spec.name]["pose"][ids])
    if fields:
        self.write_state(fields, mask=mask)
    if any(spec.attachments for spec in self.scene.deformables):
        self.bind_deformable_attachments(mask=mask)

    for slot in self.scene.slots:
        if self.slot_modes[slot.name] != "park":
            continue
        indices = self._scene_values[slot.name]["choice"][ids]
        for choice in range(len(slot.choices)):
            inactive = ids[indices != choice]
            if len(inactive):
                selection = np.zeros(self.batch_size, dtype=bool)
                selection[inactive] = True
                self.park_slot_choice(slot.name, choice, self.slot_parking_pose(slot.name, choice, len(inactive)),
                                      selection)
