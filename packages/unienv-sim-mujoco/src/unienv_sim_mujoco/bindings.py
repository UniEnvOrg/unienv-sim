"""Portable state spaces, joint coordinates and actuator selectors for the family."""

from collections.abc import Callable

from unienv_interface.space import BoxSpace
from unienv_sim.state import fields as f
from unienv_sim.state.spaces import slot_active_space, slot_choice_space
from unienv_sim.state.layout import split_asset_key
from unienv_sim.world import EntityIndex


def build_state_spaces(world, make_space: Callable, *, int_dtype, device=None, merge_bounds: Callable | None = None,
                       index: dict | None = None) -> tuple[dict, dict, dict]:
    """Build the common entity/slot spaces; MJX keeps only active-variant bounds."""
    spaces = {}
    index = {} if index is None else index
    active = {}
    for name, part in world._ordinary.items():
        spaces[name], index[name] = make_space(part), part.index
    for name, parts in world._slots.items():
        split = name in world.split_slots
        part = active[name] = next(p for p in parts if p.present)
        space = spaces[name] = make_space(None if split else part)
        index[name] = EntityIndex((), (), (), ()) if split else part.index
        space[f.SLOT_CHOICE] = slot_choice_space((split_asset_key(p.key)[1] for p in parts), world.batch_size,
                                                 backend=world.backend, device=device, dtype=int_dtype,
                                                 allow_empty=world.slot_specs[name].allow_empty)
        for variant in parts:
            index[variant.key] = variant.index
            if split:
                sp = spaces[variant.entity] = make_space(variant)
                sp[f.ACTIVE] = slot_active_space(world.batch_size, backend=world.backend, device=device)
                index[variant.entity] = variant.index
        if merge_bounds is not None and not split and f.JOINT_POS in space.keys() and len(parts) > 1:
            old = space[f.JOINT_POS]
            low, high = merge_bounds(parts)
            space[f.JOINT_POS] = BoxSpace(world.backend, low=low, high=high, shape=old.shape, dtype=old.dtype,
                                         device=device, metadata=old.metadata)
    return spaces, index, active
