"""Tick-local release schedules and world-owned cross-interval position ramps."""
from __future__ import annotations

import numpy as np

from ..errors import unsupported
from ..scene.fallbacks import COMMAND_LATENCY, TARGET_INTERPOLATION, fallback_choices
from ..state.arrays import to_numpy
from ..state.layout import resolve_actuator_ids
from .build_report import WORLD_RULES


def latency_mode(world, entity):
    if world.capabilities.tick_scheduled_targets:
        mode = 'native'
    else:
        mode = fallback_choices(world.scene.fallback_policy, world.backend_name, COMMAND_LATENCY)[0]
    rule = f'world.command_latency.{mode}'
    scope = dict(consumer=f'{world.backend_name}:physics', role='physics')
    if mode == 'reject':
        raise unsupported(WORLD_RULES, rule, entity,
                          f'{world.backend_name} cannot schedule actuator targets within a control interval', **scope)
    detail = '' if mode == 'native' else f'maximum timing error {world.scene.control_dt / 2:g} s'
    world._parity.add(WORLD_RULES.decide(rule, entity, detail=detail, accepted=(rule,), **scope))
    return mode


def interpolation_plan(world):
    """Resolve policy once per build. Only joint drives have canonical target columns."""
    plan = {}
    backend = world.backend_name

    def decide(subject, reason=None):
        mode = ('native' if reason is None else
                fallback_choices(world.scene.fallback_policy, backend, TARGET_INTERPOLATION)[0])
        rule = f'world.target_interpolation.{mode}'
        scope = dict(consumer=f'{backend}:physics', role='physics')
        if mode == 'reject':
            raise unsupported(WORLD_RULES, rule, subject, reason, **scope)
        world._parity.add(WORLD_RULES.decide(rule, subject, detail=reason or '', accepted=(rule,), **scope))

    for robot in world.scene.robots:
        if robot.target_interpolation is None:
            continue
        entity = robot.name
        ir = world.asset_ir(entity)
        for drive in (*ir.fixed_sum_drives, *ir.spatial_tendon_drives):
            decide(f'{entity}/{drive.name}', f'{entity}: cannot interpolate tendon position drive {drive.name!r}')
        columns = {a.name: i for i, a in enumerate(ir.actuators) if a.command_kind == 'position'}
        if columns:
            if world.capabilities.tick_interpolated_targets:
                decide(entity)
                plan[entity] = columns
            else:
                decide(entity, f'{backend} cannot interpolate joint position targets for {entity!r}')
    return plan


class PositionRamps:
    """Persistent per-row, canonical-column state, independent of the current command grouping."""

    def __init__(self, cache):
        self.start = cache.copy()
        self.target = cache.copy()
        self.step = np.ones(cache.shape, np.int64)
        self.length = np.ones_like(self.step)

    def reset(self, rows, values):
        self.start[rows] = self.target[rows] = values
        self.step[rows] = self.length[rows]

    def release(self, cache, columns, values, switch, tick, ticks):
        rows, local = np.nonzero(switch == tick)
        if rows.size:
            index = rows, np.asarray(columns)[local]
            self.start[index] = cache[index]
            self.target[index] = values[rows, local]
            self.step[index] = 0
            self.length[index] = ticks

    def advance(self, world, entity, cache):
        active = self.step < self.length
        if not active.any():
            return
        self.step += active
        values = self.start + (self.target - self.start) * (self.step / self.length)
        values = np.where(self.step == self.length, self.target, values)
        if active.all():
            world.set_actuator_targets(entity, 'position', values)
        else:
            # Leave rows on hold untouched, and never issue other drive kinds.
            cols = np.flatnonzero(active.any(axis=0))
            values = np.where(active, values, cache)
            world.set_actuator_targets(entity, 'position', values[:, cols], cols)


class TargetSchedule:
    def __init__(self, ticks):
        self.ticks = ticks
        self.tick = 0
        self.device_state = None  # optional backend-owned state, scoped to this interval
        self.pending = []
        self.ramps = []
        self.ramp_events = {}
        self._claimed = set()
        self.events = {}

    def stage(self, world, actuators, values, switch_tick):
        entity, kind, ids = actuators
        columns = tuple(map(int, resolve_actuator_ids(world.asset_ir(entity), entity, kind, ids, world.backend_name)))
        shape = world.batch_size, len(columns)
        target = to_numpy(values).astype(np.float32, copy=True)
        switch = to_numpy(switch_tick)
        if not columns or target.shape != shape or not np.isfinite(target).all():
            raise ValueError(f'Expected non-empty finite targets of shape {shape}')
        if (switch.shape != shape or switch.dtype.kind not in 'ui' or (switch < 0).any()
                or (switch > self.ticks).any()):
            raise ValueError(f'Expected integer switch_tick of shape {shape} in [0, {self.ticks}]')
        keys = {(entity, i) for i in columns}
        if keys & self._claimed:
            raise ValueError(f'Overlapping target writes for {entity!r}')
        switch = switch.astype(np.int64, copy=True)
        if kind == 'position' and entity in world._linear_targets:
            self._claimed.update(keys)
            self.ramps.append(((entity, kind, columns), target, switch))
            return
        group = getattr(world, '_command_latency', {}).get(entity)
        mode = group.mode if group is not None and group.enabled else latency_mode(world, entity)
        self._claimed.update(keys)
        if mode == 'step_quantized':
            switch = np.where(2 * switch >= self.ticks, self.ticks, 0)
        self.pending.append(((entity, kind, columns), target, switch))
        if mode == 'step_quantized' and not world.hosted_physics:
            self.apply(world, 0)

    def apply(self, world, tick):
        # Partition once, not on every tick. Broadcast groups need one setter
        # per distinct event; independent columns still batch across all rows.
        for (entity, kind, columns), target, switch in self.pending:
            for k in np.unique(switch):
                events = self.events.setdefault(int(k), [])
                selected = switch == k
                if selected.all():
                    events.append((entity, kind, target, columns, None))
                else:
                    # Coalesce axes on the same bus into one masked write.
                    groups = {}
                    for j in np.flatnonzero(selected.any(axis=0)):
                        groups.setdefault(selected[:, j].tobytes(), []).append(j)
                    for indices in groups.values():
                        mask = selected[:, indices[0]]
                        ids = tuple(columns[j] for j in indices)
                        events.append((entity, kind, target[np.ix_(mask, indices)], ids, mask))
        self.pending.clear()
        for entity, kind, values, ids, mask in self.events.pop(tick, ()):
            world.set_actuator_targets(entity, kind, values, ids, mask=mask)
        if tick == 0:
            for entry in self.ramps:
                switch = entry[2]
                ticks = np.unique(switch) if switch.any() else (0,)
                for k in ticks:
                    self.ramp_events.setdefault(int(k), []).append(entry)
        for (entity, _, columns), target, switch in self.ramp_events.pop(tick, ()):
            cache = world._position_target_cache(entity)
            if entity not in world._target_ramps:
                world._target_ramps[entity] = world._make_position_ramp(entity, cache)
            world._target_ramps[entity].release(cache, columns, target, switch, tick, self.ticks)
        if tick < self.ticks:
            for entity, state in world._target_ramps.items():
                state.advance(world, entity, world._position_target_cache(entity))
