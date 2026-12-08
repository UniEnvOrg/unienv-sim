"""Genesis slot/state packing and native state binding."""

from __future__ import annotations

from collections.abc import Sequence
from operator import index as integer_index

import genesis as gs
import numpy as np
import torch
from unienv_interface.space import BoxSpace, DictSpace
from unienv_sim.state import fields as f
from unienv_sim.state.fields import StateDict
from unienv_sim.state.kinematics import body_poses_from_joints
from unienv_sim.state.layout import resolve_actuator_ids, slot_asset_key, slot_entity
from unienv_sim.state.slots import (
    assign_active_choices, assign_choice_in_place, empty_slot_alias, merge_slot_alias, slot_choice_out_of_range, validate_slot_rows,
)
from unienv_sim.state.spaces import deformable_state_space, entity_state_space, slot_active_space, slot_choice_space
from unienv_sim.world import EntityIndex
from unienv_sim.world.sim_world import ActuatorTargetKind

from ._park import _PARK_ENVELOPE
from ._soft import read_mpm_native, stage_mpm_native
from ._upstream import batch_checkpoint, checkpoint_layout, checkpoint_packet, restore_batch_checkpoint

Mask = torch.Tensor | np.ndarray | list[bool] | None


class StatePacking:
    """Pack portable state using a Genesis world as the host.

    The host supplies the scene, device/array helpers, built rigid and soft
    bindings, choices, park plan and unloaded choice state. This mixin owns
    state/index schemas, cached target columns and the assembled snapshot;
    mutation goes through the host's ``_park`` and ``_state_changed`` hooks.
    Slot layouts, staged writes and controller layers come from ``SimWorld``.
    """

    def _schemas(self):
        xp = self.backend

        def schema(ir):
            return entity_state_space(ir, self.batch_size, backend=xp, device=self.device, dtype=gs.tc_float,
                                      body_pose=ir is not None)

        spaces, index = {}, {}
        for entity in (*self.scene.robots, *self.scene.objects):
            bind = self._rigids[entity.name]
            spaces[entity.name], index[entity.name] = schema(bind.ir), bind.index
        for slot in self.scene.slots:
            name = slot.name
            split = name in self.split_slots
            representative = self.asset_ir(slot_asset_key(name, slot.choices[0].name))
            spaces[name] = schema(None if split else representative)
            spaces[name][f.SLOT_CHOICE] = slot_choice_space((c.name for c in slot.choices), self.batch_size,
                                                            backend=xp, device=self.device, dtype=torch.int32)
            index[name] = EntityIndex((), (name,), (), ())
            for i, obj in enumerate(slot.choices):
                key = slot_asset_key(name, obj.name)
                bind = self._rigids.get(key)
                if split:
                    sub = slot_entity(name, obj.name)
                    spaces[sub] = schema(self.asset_ir(key))
                    spaces[sub][f.ACTIVE] = slot_active_space(self.batch_size, backend=xp, device=self.device)
                    if bind is not None:
                        index[sub] = bind.index
                    else:
                        ir = self.asset_ir(key)
                        index[sub] = EntityIndex(tuple(j.name for j in ir.movable_joints), tuple(l.name for l in ir.links), (), ())
                        self._unloaded[sub] = {field: self._zeros(spaces[sub][field].shape) for field in spaces[sub]
                                               if field not in (f.ACTIVE, f.BODY_POSE)}
                elif bind is not None and (i == 0 or not index[name].native_body_ids):
                    index[name] = bind.index
            if not split and f.JOINT_POS in spaces[name]:
                variants = [schema(self.asset_ir(slot_asset_key(name, obj.name)))[f.JOINT_POS] for obj in slot.choices]
                base = variants[0]
                spaces[name][f.JOINT_POS] = BoxSpace(xp, low=torch.stack([s.low for s in variants]).amin(0),
                    high=torch.stack([s.high for s in variants]).amax(0), shape=base.shape, dtype=base.dtype,
                    device=self.device, metadata=base.metadata)
        for name, bind in self._soft.items():
            spaces[name] = deformable_state_space(bind.spec, bind.rest, self.batch_size, backend=xp,
                                                  device=self.device, dtype=gs.tc_float)
            index[name] = EntityIndex((), ("surface",), (), ())
        return DictSpace(xp, spaces, device=self.device), index

    def _bindings(self, entity, rows):
        """Yield physical variants and their packed-row selector in canonical row order."""
        if entity in self.slot_specs:
            for i, obj in enumerate(self.slot_specs[entity].choices):
                bind = self._rigids.get(slot_asset_key(entity, obj.name))
                if bind is not None:
                    yield bind, self._choices[entity][rows] == i
        else:
            key = self._owner[entity][1] if entity in self._owner else entity
            bind = self._rigids.get(key)
            if bind is None:
                raise ValueError(f"Genesis entity {entity!r} is not loaded")
            yield bind, torch.ones(len(rows), dtype=torch.bool, device=self.device)

    def state(self, mask: Mask = None, *, include_native: bool = False) -> StateDict:
        if self._cache is None:
            rows = self._rows(None)
            state = {name: bind.read(None) for name, bind in self._rigids.items() if "/" not in name or name in self.scene.entity_names()}
            for name, slot in self.slot_specs.items():
                self._pack_slot(state, name, slot)
            state.update({name: bind.read(rows) for name, bind in self._soft.items()})
            self._cache = state
        rows = self._rows(mask)
        packed = self._cache if mask is None else {
            entity: {key: value[rows] for key, value in data.items()} for entity, data in self._cache.items()}
        state = self.overlay_controller_state(packed, mask)
        if include_native:
            payload = {}
            if not self._scene.sim.mpm_solver.is_active:
                self._require_batch_checkpoint(mask)
                if self._checkpoint_layout is None:
                    snapshot = batch_checkpoint(self._scene, quiet=False)
                    self._checkpoint_layout = checkpoint_layout(snapshot)
                else:
                    snapshot = batch_checkpoint(self._scene, quiet=True)
                payload["batch"] = {
                    "scene": checkpoint_packet(snapshot, self._checkpoint_ticket),
                    "targets": {name: {key: value.clone() for key, value in bind.targets.items()}
                                for name, bind in self._rigids.items() if bind.targets},
                    "drives": {name: {f"{index}:{field}": value.clone()
                                      for (index, field), value in bind.drive_overrides.items()}
                               for name, bind in self._rigids.items() if bind.drive_overrides},
                    "controllers": {name: {key: value.clone() for key, value in data.get(f.CONTROLLER, {}).items()}
                                    for name, data in state.items() if f.CONTROLLER in data},
                }
            if self._scene.sim.mpm_solver.is_active:
                payload["mpm"] = read_mpm_native(self._scene, rows)
            if payload:
                return {**state, f.NATIVE: {"genesis": payload}}
        return state

    def _pack_slot(self, state, name, slot):
        """Pack loaded choice rows and synthesize unloaded split-variant leaves."""
        space = self._space[name]
        alias = empty_slot_alias(space, self._zeros)
        split = name in self.split_slots
        for i, choice in enumerate(slot.choices):
            key = slot_asset_key(name, choice.name)
            active = self._choices[name] == i
            bind = self._rigids.get(key)
            if bind is not None:
                fields = bind.read(None)
                merge_slot_alias(alias, fields, active)
            elif split:
                sub = slot_entity(name, choice.name)
                fields = {key: value.clone() for key, value in self._unloaded[sub].items()}
                fields[f.BODY_POSE] = body_poses_from_joints(self.asset_ir(sub), fields[f.ROOT_POSE],
                    fields.get(f.JOINT_POS), backend=self.backend, device=self.device)
            if split:
                state[slot_entity(name, choice.name)] = {**fields, f.ACTIVE: active}
        state[name] = {**alias, f.SLOT_CHOICE: self._choices[name].clone()}

    def _checked(self, fields, rows):
        checked = {}
        for name, data in fields.items():
            space = self._space[name]
            out = checked[name] = {}
            for key, value in data.items():
                if key in (f.BODY_POSE, f.BODY_TWIST):
                    continue  # derived
                leaf = space[key]
                value = self.backend.asarray(value, device=self.device)
                shape = (len(rows), *leaf.shape[1:])
                if key in (f.SLOT_CHOICE, f.ACTIVE):
                    validate_slot_rows(value, shape, backend=self.backend, name=name, activity=key == f.ACTIVE)
                elif value.shape != shape:
                    raise ValueError(f"Invalid packed shape for {name}.{key}: {tuple(value.shape)}")
                if key == f.SLOT_CHOICE and slot_choice_out_of_range(value, len(self.slot_specs[name].choices)).any():
                    raise ValueError(f"Invalid Genesis slot choice for {name!r}")
                if name in self._soft and not torch.isfinite(value).all():
                    raise ValueError(f"Non-finite Genesis state for {name}.{key}")
                if (key == f.ROOT_POSE and self._parking.bounds is not None and
                        not bool((value[:, :3].abs() < _PARK_ENVELOPE).all())):
                    raise ValueError(f"Genesis park root {name!r} leaves the {_PARK_ENVELOPE:g} m safety envelope; use reload")
                out[key] = value.to(leaf.dtype)
        return checked

    def save_native_checkpoint(self, path):
        """Write a Genesis .gstraj snapshot (native scene only, not adapter state)."""
        self._scene.save_checkpoint(path)

    def _require_batch_checkpoint(self, mask):
        from unienv_sim.errors import unsupported
        from unienv_sim.world.build_report import WORLD_RULES

        if mask is not None and len(self._rows(mask)) != self.batch_size:
            detail = "requires all rows: Genesis 1.4.6 Scene.__setstate__ has no environment selector"
        elif self.scene.slots or self._soft:
            detail = "requires a rigid scene without slots: Genesis 1.4.6 cannot export soft entities or restore adapter slot metadata"
        else:
            return
        raise unsupported(WORLD_RULES, "world.native.batch_checkpoint", "physics/native_batch_checkpoint",
                          f"genesis: native batch checkpoint {detail}", consumer="genesis:physics", role="physics")

    def _write_batch_checkpoint(self, mask, packet):
        self._require_batch_checkpoint(mask)
        rows = self._rows(mask)
        if set(packet) != {"scene", "targets", "drives", "controllers"}:
            raise ValueError("genesis: invalid checkpoint sections")
        controller_keys = {name: fields[f.CONTROLLER].spaces.keys() for name, fields in self.state_space.spaces.items()
                           if f.CONTROLLER in fields.spaces}
        if {name: data.keys() for name, data in packet["controllers"].items()} != controller_keys:
            raise ValueError("genesis: checkpoint controller layout does not match the live world")
        _, commit_controller = self.stage_controller_write({name: {f.CONTROLLER: data}
                                                              for name, data in packet["controllers"].items()}, mask)
        targets = self._checked(packet["targets"], rows)
        expected = {name: bind.targets.keys() for name, bind in self._rigids.items() if bind.targets}
        if {name: values.keys() for name, values in targets.items()} != expected:
            raise ValueError("genesis: checkpoint actuator targets do not match compiled model")
        overrides = {name: {f"{i}:{field}": value for (i, field), value in bind.drive_overrides.items()}
                     for name, bind in self._rigids.items() if bind.drive_overrides}
        if packet["drives"].keys() != overrides.keys():
            raise ValueError("genesis: invalid checkpoint drive configuration")
        staged = []
        for name, buffers in overrides.items():
            saved = packet["drives"][name]
            if saved.keys() != buffers.keys():
                raise ValueError("genesis: checkpoint drive names do not match compiled model")
            for key, dest in buffers.items():
                value = torch.as_tensor(saved[key], device=dest.device)
                if value.shape != dest.shape or value.dtype != dest.dtype:
                    raise ValueError("genesis: incompatible checkpoint drive array shape or dtype")
                staged.append((dest, value))
        if self._checkpoint_layout is None:
            raise ValueError("genesis: checkpoint belongs to a different compiled model")
        restore_batch_checkpoint(self._scene, packet["scene"], self._checkpoint_ticket, self._checkpoint_layout)
        for dest, value in staged:
            dest.copy_(value)
        for name, values in targets.items():
            for key, value in values.items():
                self._rigids[name].targets[key].copy_(value)
        self._state_changed(rows)
        commit_controller()

    def write_state(self, fields: StateDict, mask: Mask = None) -> None:
        write_native = None
        if f.NATIVE in fields:
            native = fields[f.NATIVE]
            if set(native) == {"genesis"} and "batch" in native["genesis"]:
                self._write_batch_checkpoint(mask, native["genesis"]["batch"])
                return
            if set(native) != {"genesis"} or set(native["genesis"]) != {"mpm"}:
                raise ValueError("genesis: expected an MPM _native payload")
            write_native = stage_mpm_native(self._scene, self._rows(mask), native["genesis"]["mpm"])
            fields = {key: value for key, value in fields.items() if key != f.NATIVE}
        fields, commit_controller = self.stage_controller_write(fields, mask)
        rows = self._rows(mask)
        updates = self._checked(fields, rows)
        for name in self._soft.keys() & updates.keys():
            self._soft[name].validate_write(rows, updates[name])
        if not len(rows) or not updates:
            if write_native:
                write_native()
            commit_controller()
            return
        changes = self._resolve_slot_changes(updates, rows)
        self._check_fixed_twists(updates, changes)
        self._apply_updates(updates, changes, rows, mask)
        if write_native:
            write_native()
        self._state_changed(rows, updates=updates)
        commit_controller()

    def _resolve_slot_changes(self, updates, rows):
        changes = {}
        for name, slot in self.slot_specs.items():
            if name not in updates and not any(slot_entity(name, o.name) in updates for o in slot.choices):
                continue
            alias = updates.get(name, {})
            chosen = alias.get(f.SLOT_CHOICE, self._choices[name][rows]).clone()
            explicit = torch.full_like(chosen, f.SLOT_CHOICE in alias, dtype=torch.bool)
            chosen = assign_active_choices(chosen, ((i, updates.get(slot_entity(name, obj.name), {}).get(f.ACTIVE))
                                                     for i, obj in enumerate(slot.choices)),
                                           assign=assign_choice_in_place, explicit_rows=explicit,
                                           conflict_message=f"Conflicting active choices for {name!r}")
            for i, obj in enumerate(slot.choices):
                active = updates.get(slot_entity(name, obj.name), {}).get(f.ACTIVE)
                if active is not None and not torch.equal(active, chosen == i):
                    raise ValueError(f"Genesis slot {name!r} needs exactly one active choice per environment")
            if self.slot_modes[name] == "reload" and not torch.equal(chosen, self._choices[name][rows]):
                raise ValueError(f"Genesis slot {name!r} requires a full reload to change choices")
            changes[name] = chosen
        return changes

    def _check_fixed_twists(self, updates, changes):
        # Validate all roots before writing anything. A slot alias targets only
        # the newly selected variant, whereas a qualified write targets that
        # variant directly, even when it is currently parked.
        fixed_twists = []
        for name, data in updates.items():
            twist = data.get(f.ROOT_TWIST)
            if twist is None:
                continue
            if name in self.slot_specs:
                for i, obj in enumerate(self.slot_specs[name].choices):
                    if obj.fixed:
                        fixed_twists.append((name, twist[changes[name] == i]))
            elif name in self._owner:
                slot_name, asset_key = self._owner[name]
                if any(obj.fixed and slot_asset_key(slot_name, obj.name) == asset_key
                       for obj in self.slot_specs[slot_name].choices):
                    fixed_twists.append((name, twist))
            elif name in self._rigids and not len(self._rigids[name].root_dofs):
                fixed_twists.append((name, twist))
        if fixed_twists:
            invalid = torch.stack([(twist != 0).any() for _, twist in fixed_twists])
            if invalid.any():
                name = fixed_twists[int(invalid.to(torch.int32).argmax())][0]
                raise ValueError(f"Genesis: cannot set nonzero twist on fixed root {name!r}")
    def _apply_updates(self, updates, changes, rows, mask):
        for name, data in updates.items():
            if name not in self.slot_specs and name not in self._owner:
                if name in self._rigids:
                    self._rigids[name].write(None if mask is None else rows, data)
                elif name in self._soft:
                    self._soft[name].write(rows, data)
                elif f.ACTIVE not in data or torch.any(data[f.ACTIVE]):
                    raise ValueError(f"Genesis entity {name!r} is not loaded")
        for name, chosen in changes.items():
            self._choices[name][rows] = chosen
            self._parking.invalidate(name)
            alias = updates.get(name, {})
            for i, obj in enumerate(self.slot_specs[name].choices):
                bind = self._rigids.get(slot_asset_key(name, obj.name))
                sub = slot_entity(name, obj.name)
                actual = {k: v for k, v in updates.get(sub, {}).items() if k != f.ACTIVE}
                if bind is None:
                    for field, value in actual.items():
                        self._unloaded[sub][field][rows] = value
                    continue
                active = chosen == i
                bind.unpark(rows)
                bind.write(rows, actual)
                bind.write(rows[active], {k: v[active] for k, v in alias.items() if k != f.SLOT_CHOICE})
                if self.slot_modes[name] == "park":
                    self._park(bind, name, i, rows[~active], capture=True)

    def set_actuator_targets(self, entity: str, kind: ActuatorTargetKind,
                             values: torch.Tensor | np.ndarray | Sequence[Sequence[float]],
                             actuator_ids: Sequence[int] | None = None, mask: Mask = None) -> None:
        key = f.ACTUATOR_TARGET_FIELDS[kind]
        rows = self._rows(mask)
        ir = self.asset_ir(entity)
        ids = resolve_actuator_ids(
            ir, entity, kind, None if actuator_ids is None else [integer_index(i) for i in actuator_ids],
            backend_name="genesis", on_invalid=lambda ids: ValueError(f"Invalid {kind} actuator IDs {ids} for {entity!r}"))
        values = self._array(values)
        if values.shape != (len(rows), len(ids)):
            raise ValueError(f"Invalid packed actuator target shape: {tuple(values.shape)}")
        if not ids or not len(rows):
            return
        plan_key = (entity, kind, tuple(ids))
        columns = self._target_columns.get(plan_key)
        if columns is None:
            columns = self._target_columns[plan_key] = torch.tensor(ids, device=self.device)
        if entity in self._rigids and mask is None:
            bind = self._rigids[entity]
            bind.targets[key][:, columns] = values
            bind.apply_targets(None, kind=kind)
            self._cache = None
            return
        for binding, selected in self._bindings(entity, rows):
            chosen = rows[selected]
            if not len(chosen):
                continue
            binding.targets[key][chosen[:, None], columns] = values[selected]
            if binding.saved is not None:
                binding.saved[key][chosen[:, None], columns] = values[selected]
            binding.apply_targets(chosen, kind=kind)
        self._cache = None
