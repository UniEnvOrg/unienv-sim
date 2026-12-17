"""A single control interval's target writes. No cross-interval history here."""
from __future__ import annotations

import numpy as np

from ..errors import unsupported
from ..scene.fallbacks import COMMAND_LATENCY, fallback_choices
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


class TargetSchedule:
    def __init__(self, ticks):
        self.ticks = ticks
        self.tick = 0
        self.pending = []
        self._claimed = set()
        self.events = {}

    def stage(self, world, actuators, values, switch_tick):
        if self.tick:
            raise RuntimeError('Stage targets before the first physics tick')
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
        node = getattr(world, '_command_latency', {}).get(entity)
        mode = node.mode if node is not None and node.enabled else latency_mode(world, entity)
        self._claimed.update(keys)
        switch = switch.astype(np.int64, copy=True)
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
