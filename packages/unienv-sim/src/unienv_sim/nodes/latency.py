"""Delay physical actuator targets, after action mapping and IK."""
from __future__ import annotations

from collections.abc import Mapping
from copy import deepcopy
from dataclasses import asdict, dataclass
from math import ceil, isfinite
from numbers import Real

import numpy as np
from unienv_interface.world import WorldNode

from ..scene.dist import Uniform
from ..state.arrays import to_numpy
from ..state.fields import ACTUATOR_TARGET_FIELDS
from ..state.layout import resolve_actuator_ids
from ..world._target_schedule import latency_mode


@dataclass(frozen=True)
class _Delay:
    delay_s: float = 0.
    width: int = 0
    group: str = ''
    scope: str = 'shared'


def _override(base, spec, selector):
    if isinstance(spec, Real):
        spec = {'delay_s': spec}
    if not isinstance(spec, Mapping) or set(spec) - {'delay_s', 'jitter', 'scope', 'actuators'}:
        raise ValueError(f'Invalid latency spec for {selector!r}')
    seconds = spec.get('delay_s', base.delay_s)
    if isinstance(seconds, bool) or not isinstance(seconds, Real) or not isfinite(seconds) or seconds < 0:
        raise ValueError('delay_s must be finite and nonnegative')
    width, group, scope = base.width, base.group, base.scope
    if 'jitter' in spec:
        jitter = spec['jitter']
        if not isinstance(jitter, Mapping) or set(jitter) - {'ticks', 'width', 'scope'}:
            raise ValueError('Expected a jitter mapping')
        if jitter.get('ticks') == 'fixed':
            width = 0
            if 'width' in jitter:
                raise ValueError('Fixed jitter has no width')
        elif jitter.get('ticks') == 'uniform':
            width = jitter.get('width')
            if type(width) is not int or width < 0:
                raise ValueError('Expected nonnegative integer jitter width')
        else:
            raise ValueError('jitter.ticks must be fixed or uniform')
        group, scope = str(selector), jitter.get('scope', 'shared')
    scope = spec.get('scope', scope)
    if scope not in ('shared', 'independent'):
        raise ValueError('Expected shared or independent jitter scope')
    return _Delay(float(seconds), width, group, scope)


def _resolve(actuators, embodiment, delays):
    names = {a.name: i for i, a in enumerate(actuators)}

    def index(key):
        if type(key) is int and 0 <= key < len(actuators):
            return key
        if isinstance(key, str) and key in names:
            return names[key]
        raise ValueError(f'Unknown latency actuator {key!r}')

    levels = [{}, {}, {}]
    for key, spec in delays.items():
        role, _, side = str(key).partition('.')
        if isinstance(spec, Mapping) and 'actuators' in spec:
            keys = spec['actuators']
            if not isinstance(keys, (list, tuple)):
                raise ValueError('Expected an actuator list')
            ids = [index(k) for k in keys]
            level = 2
        elif role in ('arms', 'hands') and embodiment is not None:
            profiles = (embodiment.arms if role == 'arms' else
                        {s: e.gripper or e.hand for s, e in embodiment.eefs.items()})
            joints = {j for s, p in profiles.items() if p and (not side or side == s) for j in p.joints}
            ids = [i for i, a in enumerate(actuators) if a.joint in joints]
            level = int(bool(side))
        else:
            ids, level = [index(key)], 2
        if not ids:
            raise ValueError(f'No actuators for {key!r}')
        for i in ids:
            if i in levels[level]:
                raise ValueError(f'Ambiguous latency for {actuators[i].name!r}')
            levels[level][i] = key, spec
    result = [_Delay()] * len(actuators)
    for level in levels:
        for i, (key, spec) in level.items():
            result[i] = _override(result[i], spec, key)
    return result


def issue_targets(world, entity, kind, values, ids=None, *, names=None):
    """Stock writers call this after mapping to physical command coordinates."""
    latency = (getattr(world, '_command_latency', None) or {}).get(entity)
    if latency is not None and latency.collecting:
        if names is not None:
            if any(n not in latency.indices for n in names):
                raise ValueError('CommandLatency requires canonical joint actuators, not tendon drives')
            ids = [latency.indices[n] for n in names]
        latency.collect(kind, ids, values)
        if latency.enabled:
            return
    if names is None:
        world.set_actuator_targets(entity, kind, values, ids)
    else:
        world.set_named_actuator_targets(entity, kind, names, values)


class CommandLatency(WorldNode):
    """Passive node for one entity. Delay selectors are actuator names, indices or embodiment roles.

    Specify seconds directly, or ``{'delay_s': .011, 'jitter': {'ticks': 'uniform', 'width': 2}}``.
    A more specific delay inherits its group's jitter unless explicitly overridden.
    """

    interval_fusable = True
    reads_state_after_step = False
    after_reload_priorities = {-1}
    after_reset_priorities = {-1}
    collecting = False

    def __init__(self, world, entity, delays, *, embodiment=None, name=None):
        if not isinstance(delays, Mapping):
            raise ValueError('Expected a mapping of selectors to delays')
        self.world, self.entity, self.name = world, entity, name or f'{entity}_latency'
        self._config, self._embodiment = deepcopy(dict(delays)), embodiment

    def after_reload(self, *, priority=0, mask=None):
        if mask is None:
            self._bind()
        self.after_reset(mask=mask)

    def _bind(self):
        w = self.world
        if any(action is not None for action, _ in getattr(w, '_host_node_spaces', {}).values()):
            raise ValueError('CommandLatency requires client-side controllers, not host-placed actions')
        self.ir = w.asset_ir(self.entity)
        self.indices = {a.name: i for i, a in enumerate(self.ir.actuators)}
        if not self.indices:
            raise ValueError('CommandLatency needs canonical joint actuators')
        self.specs = _resolve(self.ir.actuators, self._embodiment, self._config)
        self.tick_s = w.world_timestep
        self.ticks = round(w.scene.control_dt / self.tick_s)
        self.nominal = np.array([ceil(s.delay_s / self.tick_s) for s in self.specs], dtype=np.int64)
        self.enabled = any(self.nominal) or any(s.width for s in self.specs)
        self.mode = latency_mode(w, self.entity) if self.enabled else 'off'
        self._seconds = np.array([s.delay_s for s in self.specs])
        maximum, _ = self._quantize(np.array([s.width for s in self.specs]))
        self.depth = int(maximum.max() // self.ticks)
        shape = w.batch_size, len(self.specs)
        self._queue = np.empty((self.depth, *shape), np.float32)
        self._rows, self._cols = np.ogrid[:shape[0], :shape[1]]
        self._cursor = 0
        self.command = np.empty(shape, np.float32)
        self._pending = np.empty_like(self.command)
        self.delay_ticks = np.zeros(shape, np.int64)
        self.requested_s = np.zeros(shape, np.float64)
        self.elapsed = np.zeros((shape[0], 1), np.int64)
        self._active = np.zeros(shape[1], bool)
        self._written = np.zeros_like(self._active)
        self._kinds = np.array([a.command_kind for a in self.ir.actuators])

    def _quantize(self, offsets):
        requested = np.maximum(0., self._seconds + offsets * self.tick_s)
        if self.mode == 'step_quantized':
            # Round the request itself, not a delay already rounded up to a
            # tick. On some backends one tick is a whole control interval.
            steps = np.floor(requested / self.world.scene.control_dt + .5).astype(np.int64)
            return steps * self.ticks, requested
        return np.maximum(0, self.nominal + offsets), requested

    def after_reset(self, *, priority=0, mask=None):
        rows = self.world.env_ids(mask)
        paths = {i: ('command_latency', self.entity, 'group', s.group) if s.scope == 'shared' else
                 ('command_latency', self.entity, 'actuator', a.name)
                 for i, (a, s) in enumerate(zip(self.ir.actuators, self.specs)) if s.width}
        draws = self.world.sampler.draw_runtime_values({p: Uniform(0., 1.) for p in paths.values()}, rows, dict)
        offsets = np.zeros((len(rows), len(self.specs)), np.int64)
        for i, path in paths.items():
            width = self.specs[i].width
            offsets[:, i] = (draws[path] * (2 * width + 1)).astype(np.int64) - width
        self.delay_ticks[rows], self.requested_s[rows] = self._quantize(offsets)
        self._fill(rows)

    def _fill(self, rows):
        state = self.world.state()[self.entity]
        for kind in ACTUATOR_TARGET_FIELDS:
            cols = np.flatnonzero(self._kinds == kind)
            if len(cols):
                idx = np.ix_(rows, cols)
                self.command[idx] = to_numpy(state[ACTUATOR_TARGET_FIELDS[kind]])[idx]
        self._queue[:, rows] = self.command[rows]
        self.elapsed[rows] = 0
        if len(rows) == self.world.batch_size:
            self._active.fill(False)

    @property
    def switch_tick(self):
        return self.delay_ticks % self.ticks

    def begin(self):
        self.collecting = True
        self._written.fill(False)

    def collect(self, kind, ids, values):
        ids = resolve_actuator_ids(self.ir, self.entity, kind, ids, self.world.backend_name)
        if self._written[ids].any():
            raise ValueError(f'Overlapping target writes for {self.entity!r}')
        values = to_numpy(values).astype(np.float32, copy=False)
        if values.shape != (self.world.batch_size, len(ids)) or not np.isfinite(values).all():
            raise ValueError('Expected finite batched actuator targets')
        self._pending[:, ids] = values
        self._written[ids] = True

    def flush(self):
        self.collecting = False
        self.command[:, self._written] = self._pending[:, self._written]
        self._active |= self._written
        due = self.command
        if self.depth:
            # Gather before overwriting the oldest slot. Missing commands hold
            # the previous input, so already queued commands still emerge.
            whole = self.delay_ticks // self.ticks
            previous = self._queue[(self._cursor - whole) % self.depth, self._rows, self._cols]
            due = np.where(whole, previous, self.command)
            self._queue[self._cursor] = self.command
            self._cursor = (self._cursor + 1) % self.depth
        if self.enabled:
            for kind in ACTUATOR_TARGET_FIELDS:
                ids = np.flatnonzero(self._active & (self._kinds == kind)).tolist()
                if ids:
                    self.world.stage_targets((self.entity, kind, ids), due[:, ids], switch_tick=self.switch_tick[:, ids])
        self.elapsed += self.ticks

    def report(self):
        realised = self.delay_ticks * self.tick_s
        error = realised - self.requested_s
        step_bound = self.world.scene.control_dt / 2 if self.mode == 'step_quantized' else 0.
        return dict(mode=self.mode, tick_s=self.tick_s, ticks_per_interval=self.ticks,
                    max_abs_delay_error_s=float(np.max(np.abs(error))), max_step_quantization_error_s=step_bound,
                    actuators=[dict(name=n, **asdict(s)) for n, s in zip(self.indices, self.specs)],
                    nominal_ticks=self.nominal.tolist(), delay_ticks=self.delay_ticks.tolist(),
                    requested_delay_s=self.requested_s.tolist(), realised_delay_s=realised.tolist(),
                    error_s=error.tolist())

    def recording(self):
        return dict(target=self.command, delay_ticks=self.delay_ticks, switch_tick=self.switch_tick,
                    effective_tick=self.elapsed - self.ticks + self.delay_ticks)

    def replay(self, record, report, lane):
        ticks = np.asarray(record['delay_ticks'])
        if (report['tick_s'] != self.tick_s or report['ticks_per_interval'] != self.ticks
                or report['mode'] != self.mode or report['actuators'] != self.report()['actuators']
                or ticks.shape != self.nominal.shape or ticks.dtype.kind not in 'iu' or (ticks < 0).any()
                or (ticks // self.ticks > self.depth).any()
                or not np.array_equal(ticks % self.ticks, record['switch_tick'])):
            raise ValueError('Incompatible command latency in recording')
        self.requested_s[0] = report['requested_delay_s'][lane]
        self.delay_ticks[0] = ticks
        self._fill(np.array([0]))
