"""Isaac-side state leaf validation and batched slot packing/planning."""
import torch

from unienv_sim.state import fields as f
from unienv_sim.state.arrays import host_array
from unienv_sim.state.layout import quaternion_slices, slot_asset_key, slot_entity
from unienv_sim.state.slots import (
    assign_active_choices, empty_slot_alias, merge_slot_alias, slot_choice_out_of_range, validate_slot_rows,
)


def checked_state(world, fields, rows):
    updates = {}
    for name, data in fields.items():
        space = world._space[name]
        patch = updates[name] = {}
        for key, value in data.items():
            if key in f.OPTIONAL_FIELDS:
                continue
            leaf = space[key]
            # Keep CPU tensors in Torch (including dtypes NumPy cannot represent).
            if isinstance(value, torch.Tensor):
                host = value if value.device.type == "cpu" else None
            else:
                host = host_array(value)
            array = torch.as_tensor(host) if host is not None else world.backend.asarray(value, device=world.device)
            shape = (len(rows), *leaf.shape[1:])
            if key in (f.SLOT_CHOICE, f.ACTIVE):
                validate_slot_rows(array, shape, backend=world.backend, name=name, activity=key == f.ACTIVE)
            elif array.shape != shape:
                raise ValueError(f"Invalid packed shape for {name}.{key}: {tuple(array.shape)}")
            norms = [slice(3, 7)] if key == f.ROOT_POSE else []
            if key == f.JOINT_POS:
                norms.extend(quaternion_slices(world.asset_ir(name)))
            if host is not None:
                if key == f.SLOT_CHOICE:
                    slot = world.slot_specs[name]
                    # NumPy compares unsigned choices without wrapping -1 and
                    # supports all unsigned widths. Compare before narrowing.
                    choices = world.backend.to_numpy(array)
                    if slot_choice_out_of_range(choices, len(slot.choices), allow_empty=slot.allow_empty).any():
                        raise ValueError(f"Invalid slot choice for {name!r}")
                array = array.to(dtype=leaf.dtype)
                if array.is_floating_point() and not array.isfinite().all():
                    raise ValueError(f"Nonfinite state for {name}.{key}")
                if (key == f.ROOT_TWIST and name not in world._choices and name not in world._variant_names
                        and world._rigids[name].fixed and array.any()):
                    raise ValueError(f"Cannot set nonzero twist on fixed entity {name!r}")
                if any((array[:, coords].norm(dim=-1) == 0).any() for coords in norms):
                    raise ValueError(f"Zero quaternion for {name}.{key}")
            array = world.backend.asarray(array, dtype=leaf.dtype, device=world.device, copy=True)
            for coords in norms:
                array[:, coords] /= array[:, coords].norm(dim=-1, keepdim=True)
            patch[key] = array
    return updates


def pack_slots(world, rows, cache):
    for name, choices in world._choices.items():
        space = world._space[name]
        slot = world.slot_specs[name]
        alias = empty_slot_alias(space, lambda shape: world._zeros(*shape), allow_empty=slot.allow_empty,
                                 ir=world.asset_ir(name) if slot.allow_empty and name not in world.split_slots else None)
        if name in world._rigid_slots and not world._raw_assets:
            world._rigid_slots[name].read(alias)
            cache[name] = {**alias, f.SLOT_CHOICE: choices.clone()}
            continue
        for i, obj in enumerate(slot.choices):
            key = slot_asset_key(name, obj.name)
            active = choices == i
            bind = world._rigids.get(key)
            fields = bind.read(rows) if bind is not None else world._unloaded.get(key)
            if fields is not None:
                merge_slot_alias(alias, fields, active, where=torch.where)
                if name in world.split_slots:
                    cache[slot_entity(name, obj.name)] = {**fields, f.ACTIVE: active}
        cache[name] = {**alias, f.SLOT_CHOICE: choices.clone()}


def plan_slot_writes(world, rows, updates):
    changes, actions = {}, []
    for name, patch in updates.items():
        if name not in world._choices and name not in world._variant_names:
            actions.append((name, rows, patch, None))
    for name, slot in world.slot_specs.items():
        variants = [updates.get(slot_entity(name, obj.name), {}) for obj in slot.choices]
        if name not in updates and not any(variants):
            continue
        alias = updates.get(name, {})
        previous = world._choices[name][rows]
        # Reload choices are topology, not writable L0 state. Snapshots may echo them.
        chosen = previous
        if world.slot_modes[name] != "reload":
            chosen = alias.get(f.SLOT_CHOICE)
            if chosen is None:
                chosen = assign_active_choices(previous, ((i, fields.get(f.ACTIVE)) for i, fields in enumerate(variants)),
                                               assign=lambda choice, flag, i: torch.where(flag, i, choice))
        changes[name] = chosen
        if name in world._rigid_slots and not world._raw_assets:
            continue
        for i, (obj, fields) in enumerate(zip(slot.choices, variants, strict=True)):
            active = chosen == i
            key = slot_asset_key(name, obj.name)
            actual = {k: v for k, v in fields.items() if k != f.ACTIVE}
            packed = {k: v[active] for k, v in alias.items() if k != f.SLOT_CHOICE}
            if obj.fixed:
                actual.pop(f.ROOT_TWIST, None)
                packed.pop(f.ROOT_TWIST, None)
            actions.append((key, rows, actual, active))
            actions.append((key, rows[active], packed, None))
    return changes, actions
