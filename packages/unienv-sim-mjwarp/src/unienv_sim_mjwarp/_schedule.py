"""One lazily captured scheduled step, reused across control intervals."""

import torch
import warp as wp
from unienv_sim.state import fields as f

from . import kernels


class PositionRamps:
    """Persistent device state; a graph recapture must not interrupt a ramp."""

    def __init__(self, cache):
        self.start = cache.clone()
        self.target = cache.clone()
        self.step = torch.zeros_like(cache, dtype=torch.long)
        self.length = torch.zeros_like(self.step)

    def reset(self, rows, values):
        self.start[rows] = self.target[rows] = values
        self.step[rows] = self.length[rows]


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
        # Use canonical-column uploads for ramps. Actuator subsets and write
        # order may vary between periods; even unwritten drives must advance.
        self._ramps = {}
        self._ramp_bindings = []
        for entity, columns in world._linear_targets.items():
            count, idx, parts = world._target_plan(entity, 'position', tuple(columns.values()))
            for part, aid, scale in parts:
                cache = part.values[f.ACTUATOR_TARGET_POS]
                if entity not in world._target_ramps:
                    world._target_ramps[entity] = PositionRamps(cache)
                ramp = world._target_ramps[entity]
                command = torch.empty_like(cache)
                switch = torch.empty_like(ramp.step)
                self._ramps[entity] = command, switch
                arrays = (command, switch, idx, part.active, cache, aid, scale)
                args = [wp.from_torch(a) if a is not None else None for a in arrays]
                state = [wp.from_torch(a) for a in (ramp.start, ramp.target, ramp.step, ramp.length)]
                self._ramp_bindings.append(((world.batch_size, count), [self._clock, entity in world._slots,
                                            part.present, *args, world._data.ctrl, *state]))
        self.graph = world._capture(lambda: self._step(world))

    def _step(self, world):
        for shape, args in self._bindings:
            wp.launch(kernels.switch_targets, shape, [False, *args])
        for shape, args in self._ramp_bindings:
            wp.launch(kernels.ramp_targets, shape, [False, *args])
        world._step_graph()
        wp.launch(kernels.advance_clock, 1, [self._clock])
        for shape, args in self._bindings:
            wp.launch(kernels.switch_targets, shape, [True, *args])
        for shape, args in self._ramp_bindings:
            wp.launch(kernels.ramp_targets, shape, [True, *args])

    def upload(self, world, schedule):
        self.clock.copy_(torch.tensor([0, schedule.ticks], dtype=torch.long), non_blocking=True)
        for (target, switch), (_, values, k) in zip(self.buffers, schedule.pending):
            target.copy_(torch.from_numpy(values), non_blocking=True)
            switch.copy_(torch.from_numpy(k), non_blocking=True)
        for _, switch in self._ramps.values():
            switch.fill_(-1)
        for (entity, _, columns), values, k in schedule.ramps:
            command, switch = self._ramps[entity]
            for dest, src in ((command, values), (switch, k)):
                if columns == tuple(range(dest.shape[1])):
                    dest.copy_(torch.from_numpy(src), non_blocking=True)
                else:
                    _, idx, _ = world._target_plan(entity, 'position', columns)
                    dest.index_copy_(1, idx, torch.from_numpy(src).to(dest.device, non_blocking=True))
