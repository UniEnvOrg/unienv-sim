"""One lazily captured scheduled step, reused across control intervals."""

import torch
import warp as wp
from unienv_sim.state import fields as f

from . import kernels


class ScheduledStep:
    def __init__(self, world, controls):
        self.controls = controls
        self.clock = torch.empty(2, dtype=torch.long, device=world.device)
        self._clock = wp.from_torch(self.clock)
        self.buffers = []
        self._bindings = []  # retain all storage referenced by the captured graph
        for entity, kind, ids in controls:
            count, idx, parts = world._target_plan(entity, kind, ids)
            shape = world.batch_size, count
            target = torch.empty(shape, dtype=torch.float32, device=world.device)
            switch = torch.empty(shape, dtype=torch.long, device=world.device)
            self.buffers.append((target, switch))
            for part, aid, scale in parts:
                cache = part.values[f.ACTUATOR_TARGET_FIELDS[kind]]
                arrays = (target, switch, idx, part.active, cache, aid, scale)
                args = [wp.from_torch(a) if a is not None else None for a in arrays]
                # Slot aliases address only active rows; a split entity also
                # stores its canonical command while parked, with zero ctrl.
                self._bindings.append((shape, [self._clock, entity in world._slots, part.present,
                                               *args, world._data.ctrl]))
        self.graph = world._capture(lambda: self._step(world))

    def _step(self, world):
        for shape, args in self._bindings:
            wp.launch(kernels.switch_targets, shape, [False, *args])
        world._step_graph()
        wp.launch(kernels.advance_clock, 1, [self._clock])
        for shape, args in self._bindings:
            wp.launch(kernels.switch_targets, shape, [True, *args])

    def upload(self, schedule):
        self.clock.copy_(torch.tensor([0, schedule.ticks], dtype=torch.long), non_blocking=True)
        for (target, switch), (_, values, k) in zip(self.buffers, schedule.pending):
            target.copy_(torch.from_numpy(values), non_blocking=True)
            switch.copy_(torch.from_numpy(k), non_blocking=True)
