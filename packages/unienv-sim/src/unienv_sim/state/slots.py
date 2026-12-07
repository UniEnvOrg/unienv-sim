"""Backend-neutral operations on already packed slot state."""
from .fields import SLOT_CHOICE


def slot_choice_out_of_range(choice, num_choices):
    """Return the invalid-row mask; callers enforce dtype and choose when to reduce."""
    return (choice < 0) | (choice >= num_choices)


def assign_active_choices(choice, active_rows, *, assign, explicit_rows=None, conflict_message=None):
    """Apply (choice index, true-row mask) patches to packed choice rows.

    ``assign(choice, mask, index)`` may mutate or return a new array; callers
    must supply an owned choice buffer if using mutation. Absent masks leave
    rows untouched. Supplying ``explicit_rows`` also rejects conflicting true
    patches at the point of assignment. False-mask and reload-only validation
    remain separate so an adapter can batch its device checks.
    """
    for i, active in active_rows:
        if active is None:
            continue
        if explicit_rows is not None:
            if (explicit_rows & active & (choice != i)).any():
                raise ValueError(conflict_message)
            explicit_rows |= active
        choice = assign(choice, active, i)
    return choice


def assign_choice_in_place(choice, rows, index):
    """Assign packed rows on a mutable array (e.g. NumPy or Torch)."""
    choice[rows] = index
    return choice


def empty_slot_alias(space, zeros):
    """Allocate the ordinary alias fields, excluding the selected choice ID."""
    return {field: zeros(space[field].shape) for field in space.keys() if field != SLOT_CHOICE}


def merge_slot_alias(alias, fields, active, *, where=None):
    """Incorporate native state for the selected rows of a slot variant.

    Without ``where`` this updates mutable arrays via indexed assignment. A
    device adapter can pass elementwise ``where`` to keep full array shapes and
    avoid synchronizing to materialize the selected indices.
    """
    for field, value in alias.items():
        if where is None:
            value[active] = fields[field][active]
        else:
            test = active.reshape((len(active),) + (1,) * (value.ndim - 1))
            alias[field] = where(test, fields[field], value)
