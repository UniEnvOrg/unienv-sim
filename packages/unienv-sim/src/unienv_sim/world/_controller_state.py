"""Core-owned L1 state. Backend helpers overlay it without native buffers or device copies."""

import numpy as np
from unienv_interface.space import DictSpace

from ..state.fields import CONTROLLER, NATIVE


class ControllerState:
    def __init__(self, world):
        self.world = world
        self.spaces = {}
        self.values = {}
        self.revision = 0

    def register(self, entity, name, space, value):
        self.revision += 1
        self.spaces.setdefault(entity, {})[name] = space
        self.values.setdefault(entity, {})[name] = value

    def registered(self, entity, name):
        return name in self.spaces.get(entity, ())

    def read(self, entity, name):
        """Return the controller's current full-batch command without copying."""
        return self.values[entity][name]

    def write(self, entity, name, value, *, mask=None, packed=False):
        """Store a validated command directly, or apply a checked packed state update."""
        if not packed:
            self.values[entity][name] = value
        else:
            _, updates = self.stage({entity: {CONTROLLER: {name: value}}}, mask)
            self.commit(updates)

    def space(self, native):
        if not self.spaces:
            return native
        xp, device = self.world.backend, self.world.device
        spaces = dict(native.spaces)
        for entity, controllers in self.spaces.items():
            existing = spaces[entity]
            spaces[entity] = DictSpace(xp, {**existing.spaces, CONTROLLER: DictSpace(xp, controllers, device=device)},
                                       device=device, metadata=existing.metadata)
        return DictSpace(xp, spaces, device=device, metadata=native.metadata)

    def state(self, native, mask):
        # Backends may cache this tree for the whole tick. Detach its mapping
        # shells, not the array leaves (which may be large or on a GPU).
        result = {entity: dict(fields) for entity, fields in native.items()}
        if not self.values:
            return result
        ids = None if mask is None else self.world.env_ids(mask)
        for entity, controllers in self.values.items():
            values = {name: arr[:] if ids is None else arr[ids] for name, arr in controllers.items()}
            for arr in values.values():
                if isinstance(arr, np.ndarray):
                    arr.flags.writeable = False
            result[entity][CONTROLLER] = values
        return result

    def stage(self, fields, mask, *, native=False):
        """Validate and split a partial write; return native fields and a deferred L1 update."""
        updates = {}
        if not any(CONTROLLER in values for entity, values in fields.items() if entity != NATIVE):
            return fields, updates
        ids = self.world.env_ids(mask)
        xp, device = self.world.backend, self.world.device
        remaining = {}
        for entity, values in fields.items():
            if entity == NATIVE or CONTROLLER not in values:
                remaining[entity] = values
                continue
            leaves = {k: v for k, v in values.items() if k != CONTROLLER}
            if leaves:
                remaining[entity] = leaves
            for name, value in values[CONTROLLER].items():
                # Optional state from a source that had a different controller stack.
                if name not in self.spaces.get(entity, {}):
                    continue
                old = self.values[entity][name]
                arr = xp.asarray(value, dtype=old.dtype, device=device)
                if arr.shape != (len(ids), *old.shape[1:]):
                    raise ValueError(f"Invalid shape {arr.shape} for {entity}.{CONTROLLER}.{name}")
                if not native and not bool(xp.all(xp.isfinite(arr))):
                    raise ValueError(f"Non-finite state for {entity}.{CONTROLLER}.{name}")
                if len(ids) == self.world.batch_size:
                    updates[entity, name] = xp.asarray(arr, copy=True)
                elif len(ids):
                    # Stage an independent value; older state snapshots and failed
                    # native writes must not see this scatter.
                    rows = xp.asarray(ids, dtype=xp.default_index_dtype, device=device)
                    updates[entity, name] = xp.at(old)[rows].set(arr, copy=True)
        return remaining, updates

    def commit(self, updates):
        for (entity, name), value in updates.items():
            self.values[entity][name] = value
