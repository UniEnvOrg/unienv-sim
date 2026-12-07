"""Core-owned L1 state. Backend helpers overlay it without native buffers or device copies."""

import numpy as np

from unienv_interface.space import DictSpace

from ..state.fields import CONTROLLER, NATIVE


class ControllerState:
    def __init__(self, world):
        self.world = world
        self.spaces = {}
        self.values = {}

    def register(self, entity, name, space, value):
        self.spaces.setdefault(entity, {})[name] = space
        self.values.setdefault(entity, {})[name] = value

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
        if not self.values:
            return native
        ids = None if mask is None else self.world._ids(mask)
        result = dict(native)
        for entity, controllers in self.values.items():
            values = {name: arr[:] if ids is None else arr[ids] for name, arr in controllers.items()}
            for arr in values.values():
                if isinstance(arr, np.ndarray):
                    arr.flags.writeable = False
            result[entity] = {**result[entity], CONTROLLER: values}
        return result

    def stage(self, fields, mask):
        """Validate and split a partial write; return native fields and a deferred L1 update."""
        updates = {}
        if not any(CONTROLLER in values for entity, values in fields.items() if entity != NATIVE):
            return fields, updates
        ids = self.world._ids(mask)
        xp, device = self.world.backend, self.world.device
        native = {}
        for entity, values in fields.items():
            if entity == NATIVE or CONTROLLER not in values:
                native[entity] = values
                continue
            leaves = {k: v for k, v in values.items() if k != CONTROLLER}
            if leaves:
                native[entity] = leaves
            for name, value in values[CONTROLLER].items():
                # Optional state from a source that had a different controller stack.
                if name not in self.spaces.get(entity, {}):
                    continue
                old = self.values[entity][name]
                arr = xp.asarray(value, dtype=old.dtype, device=device)
                if arr.shape != (len(ids), *old.shape[1:]):
                    raise ValueError(f"Invalid shape {arr.shape} for {entity}.{CONTROLLER}.{name}")
                if not bool(xp.all(xp.isfinite(arr))):
                    raise ValueError(f"Non-finite state for {entity}.{CONTROLLER}.{name}")
                if len(ids) == self.world.batch_size:
                    updates[entity, name] = arr + xp.zeros_like(arr)
                elif len(ids):
                    # Functional scatter also works on immutable compute backends.
                    gather = np.zeros(self.world.batch_size, dtype=int)
                    gather[ids] = np.arange(len(ids)) + 1
                    gather = xp.asarray(gather, dtype=xp.default_index_dtype, device=device)
                    updates[entity, name] = xp.where((gather > 0)[:, None], arr[xp.maximum(gather - 1, 0)], old)
        return native, updates

    def commit(self, updates):
        for (entity, name), value in updates.items():
            self.values[entity][name] = value
