"""Portable state spaces, joint coordinates and actuator selectors for the family."""

from collections.abc import Callable, Iterator, Sequence

import numpy as np
from unienv_interface.space import BinarySpace, BoxSpace
from unienv_interface.space.space_utils.metadata_utils import metadata
from unienv_sim.state import fields as f
from unienv_sim.state.layout import joint_slices
from unienv_sim.world import EntityIndex

from .assembly import split_asset_key

TARGET_FIELD_BY_KIND = {"position": f.ACTUATOR_TARGET_POS, "velocity": f.ACTUATOR_TARGET_VEL,
                        "effort": f.ACTUATOR_EFFORT}


def quaternion_slices(ir) -> Iterator[slice]:
    """Return the four quaternion coordinates of each ball or free joint."""
    return (slice(q + n - 4, q + n) for q, n, _, _ in joint_slices(ir).values() if n in (4, 7))



def resolve_actuator_ids(ir, entity: str, kind: str, ids: Sequence[int] | None, backend: str) -> list[int]:
    """Resolve optional actuator IDs, rejecting wrong kinds and duplicates."""
    if ids is None:
        return [i for i, a in enumerate(ir.actuators) if a.kind == kind]
    targets = list(ids)
    if any(not isinstance(i, (int, np.integer)) or not 0 <= i < len(ir.actuators) or ir.actuators[i].kind != kind
           for i in targets) or len(set(targets)) != len(targets):
        raise ValueError(f"{backend}: invalid {kind} actuator IDs for {entity!r}")
    return targets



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
        space[f.SLOT_CHOICE] = BoxSpace(world.backend, low=0, high=len(parts)-1, shape=(world.batch_size,),
            dtype=int_dtype, device=device,
            metadata=metadata("slot_choice", choices=[split_asset_key(p.key)[1] for p in parts]))
        for variant in parts:
            index[variant.key] = variant.index
            if split:
                sp = spaces[variant.entity] = make_space(variant)
                sp[f.ACTIVE] = BinarySpace(world.backend, (world.batch_size,), device=device, metadata=metadata("active"))
                index[variant.entity] = variant.index
        if merge_bounds is not None and not split and f.JOINT_POS in space.keys() and len(parts) > 1:
            old = space[f.JOINT_POS]
            low, high = merge_bounds(parts)
            space[f.JOINT_POS] = BoxSpace(world.backend, low=low, high=high, shape=old.shape, dtype=old.dtype,
                                         device=device, metadata=old.metadata)
    return spaces, index, active

