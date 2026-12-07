"""Isaac-side state leaf validation and batched slot packing/planning.

Native reads and mutations are kept in the bindings and world. Device checks
are staged before any mutation so one fence validates the CUDA write.
"""
import numpy as np
import torch

from unienv_sim.state import fields as f
from unienv_sim.state.layout import joint_slices, slot_asset_key, slot_entity


def _require(host, checks, failed, message):
    if host:
        if failed:
            raise ValueError(message)
    else:
        checks.append((failed, message))


def validate_device_checks(checks):
    if checks:
        flags = torch.stack([flag for flag, _ in checks]).tolist()
        for failed, (_, message) in zip(flags, checks, strict=True):
            if failed:
                raise ValueError(message)


def checked_state(world, fields, rows, checks):
    updates = {}
    for name, data in fields.items():
        space = world._space[name]
        patch = updates[name] = {}
        for key, value in data.items():
            if key in f.OPTIONAL_FIELDS:
                continue
            leaf = space[key]
            # For CPU replay/initial-state arrays, validate without moving
            # scalar checks to CUDA and back. GPU inputs share one fence.
            host = isinstance(value, np.ndarray) or (isinstance(value, torch.Tensor) and value.device.type == "cpu")
            array = torch.as_tensor(value) if host else world.backend.asarray(value, device=world.device)

            message = f"Invalid shape or nonfinite state for {name}.{key}"
            if array.shape != (len(rows), *leaf.shape[1:]):
                raise ValueError(message)
            _require(host, checks, ~torch.isfinite(array).all(), message)
            if key == f.ACTIVE and array.dtype != torch.bool:
                raise ValueError(f"{name}.active must be boolean")
            if key == f.SLOT_CHOICE:
                _require(host, checks, ((array != array.to(torch.int32)) | (array < 0) |
                         (array >= len(world._slots_by_name[name].choices))).any(),
                        f"Invalid slot choice for {name!r}")
            if (key == f.ROOT_TWIST and name not in world._choices and name not in world._variant_names
                    and world._rigids[name].fixed):
                _require(host, checks, array.to(leaf.dtype).any(), f"Cannot set nonzero twist on fixed entity {name!r}")
            array = array.to(dtype=leaf.dtype, copy=True)
            norms = [slice(3, 7)] if key == f.ROOT_POSE else []
            if key == f.JOINT_POS:
                norms.extend(slice(p+n-4, p+n) for p, n, _, _ in joint_slices(world.asset_ir(name)).values() if n in (4, 7))
            for coords in norms:
                length = array[:, coords].norm(dim=-1, keepdim=True)
                _require(host, checks, (length == 0).any(), f"Zero quaternion for {name}.{key}")
                if host:
                    # Keep arithmetic on the device (including normalization)
                    # to match the canonical write path for both input types.
                    continue
                array[:, coords] /= length
            if host:
                array = array.to(world.device)
                for coords in norms:
                    array[:, coords] /= array[:, coords].norm(dim=-1, keepdim=True)
            patch[key] = array
    return updates


def pack_slots(world, rows, cache):
    for name, choices in world._choices.items():
        space = world._space[name]
        alias = {field: world._zeros(*space[field].shape) for field in space.keys() if field != f.SLOT_CHOICE}
        for i, obj in enumerate(world._slots_by_name[name].choices):
            key = slot_asset_key(name, obj.name)
            active = choices == i
            bind = world._rigids.get(key)
            fields = bind.read(rows) if bind is not None else world._unloaded.get(key)
            if fields is not None:
                for field in alias:
                    where = active.reshape((len(rows),) + (1,) * (alias[field].ndim - 1))
                    alias[field] = torch.where(where, fields[field], alias[field])
                if name in world.split_slots:
                    cache[slot_entity(name, obj.name)] = {**fields, f.ACTIVE: active}
        cache[name] = {**alias, f.SLOT_CHOICE: choices.clone()}


def plan_slot_writes(world, rows, updates):
    changes, actions = {}, []
    for name, patch in updates.items():
        if name not in world._choices and name not in world._variant_names:
            actions.append((name, rows, patch, None))
    for name, slot in world._slots_by_name.items():
        variants = [updates.get(slot_entity(name, obj.name), {}) for obj in slot.choices]
        if name not in updates and not any(variants):
            continue
        alias = updates.get(name, {})
        chosen = alias.get(f.SLOT_CHOICE, world._choices[name][rows]).clone()
        assigned = torch.full_like(chosen, f.SLOT_CHOICE in alias, dtype=torch.bool)
        for i, fields in enumerate(variants):
            active = fields.get(f.ACTIVE)
            if active is not None:
                if (assigned & active & (chosen != i)).any():
                    raise ValueError(f"Conflicting active choices in slot {name!r}")
                chosen[active] = i
                assigned |= active
        if world.slot_modes[name] == "reload" and (chosen != world._choices[name][rows]).any():
            raise ValueError(f"Slot {name!r} requires a full reload to change choice")
        changes[name] = chosen
        for i, (obj, fields) in enumerate(zip(slot.choices, variants, strict=True)):
            active = chosen == i
            if f.ACTIVE in fields and not torch.equal(active, fields[f.ACTIVE]):
                raise ValueError(f"Slot {name!r} needs exactly one active choice per environment")
            key = slot_asset_key(name, obj.name)
            actual = {k: v for k, v in fields.items() if k != f.ACTIVE}
            packed = {k: v[active] for k, v in alias.items() if k != f.SLOT_CHOICE}
            if obj.fixed:
                for patch in (actual, packed):
                    if f.ROOT_TWIST in patch and patch[f.ROOT_TWIST].any():
                        raise ValueError(f"Cannot set nonzero twist on fixed entity {key!r}")
            actions.append((key, rows, actual, active))
            actions.append((key, rows[active], packed, None))
    return changes, actions
