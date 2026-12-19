"""Delay physical actuator targets, after action mapping and IK."""
from __future__ import annotations

from collections import Counter
from collections.abc import Mapping
from copy import deepcopy
from dataclasses import asdict, dataclass
from math import isfinite
from numbers import Real

import numpy as np
from unienv_interface.world import WorldNode

from ..scene.dist import Uniform
from ..state.arrays import to_numpy
from ..state.fields import ACTUATOR_TARGET_FIELDS
from ..state.layout import resolve_actuator_ids
from ..world._target_schedule import latency_mode


def _roundoff_s(seconds, tick_s):
    # A few float64 rounding units, capped well below one tick. Scale with
    # the request so a tiny positive delay still takes at least one tick.
    return np.minimum(4 * np.finfo(float).eps * np.abs(seconds), 1e-9 * tick_s)


def _ceil_ticks(seconds, tick_s):
    # Even an exact multiple like .035 / .005 can divide to 7.000000000000001.
    corrected = seconds - _roundoff_s(seconds, tick_s)
    return np.ceil(np.maximum(0., corrected) / tick_s).astype(np.int64)


@dataclass(frozen=True)
class _Delay:
    delay_s: float = 0.
    width: int = 0
    group: str = ''
    scope: str = 'shared'
    width_s: float = 0.

    def report(self):
        # Replay compares these records. Keep the old layout for tick jitter.
        record = asdict(self)
        del record['width' if self.width_s else 'width_s']
        return record


def _jitter_widths(jitter):
    if not isinstance(jitter, Mapping):
        raise ValueError('Expected a jitter mapping')
    seconds = 'kind' in jitter
    kind, width = ('kind', 'width_s') if seconds else ('ticks', 'width')
    if set(jitter) - {kind, width, 'scope'}:
        raise ValueError('Use either kind/width_s or ticks/width for jitter')
    if jitter.get(kind) == 'fixed':
        if width in jitter:
            raise ValueError('Fixed jitter has no width')
        return 0, 0.
    if jitter.get(kind) != 'uniform':
        raise ValueError(f'jitter.{kind} must be fixed or uniform')
    value = jitter.get(width)
    if seconds:
        if isinstance(value, bool) or not isinstance(value, Real) or not isfinite(value) or value < 0:
            raise ValueError('jitter.width_s must be finite and nonnegative')
        return 0, float(value)
    if type(value) is not int or value < 0:
        raise ValueError('Expected nonnegative integer jitter width')
    return value, 0.


def _override(base, spec, selector):
    if isinstance(spec, Real):
        spec = {'delay_s': spec}
    if not isinstance(spec, Mapping) or set(spec) - {'delay_s', 'jitter', 'scope', 'actuators'}:
        raise ValueError(f'Invalid latency spec for {selector!r}')
    seconds = spec.get('delay_s', base.delay_s)
    if isinstance(seconds, bool) or not isinstance(seconds, Real) or not isfinite(seconds) or seconds < 0:
        raise ValueError('delay_s must be finite and nonnegative')
    width, width_s, group, scope = base.width, base.width_s, base.group, base.scope
    if 'jitter' in spec:
        jitter = spec['jitter']
        width, width_s = _jitter_widths(jitter)
        group, scope = str(selector), jitter.get('scope', 'shared')
    scope = spec.get('scope', scope)
    if scope not in ('shared', 'independent'):
        raise ValueError('Expected shared or independent jitter scope')
    return _Delay(float(seconds), width, group, scope, width_s)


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
    result = {}
    for level in levels:
        for i, (key, spec) in level.items():
            result[i] = _override(result.get(i, _Delay()), spec, key)
    return dict(sorted(result.items()))  # claimed columns, in canonical actuator order


def issue_targets(world, entity, kind, values, ids=None, *, names=None):
    """Stock writers call this after mapping to physical command coordinates."""
    linear = kind == 'position' and entity in getattr(world, '_linear_targets', ()) and world._staging_ticks
    if linear and names is not None:
        columns = world._linear_targets[entity]
        # Named tendon drives admitted with step_hold have no joint columns.
        stepped = [i for i, name in enumerate(names) if name not in columns]
        if stepped:
            world.set_named_actuator_targets(entity, kind, [names[i] for i in stepped], values[:, stepped])
            joint = [i for i, name in enumerate(names) if name in columns]
            if not joint:
                return
            values, names = values[:, joint], [names[i] for i in joint]
        ids, names = [columns[name] for name in names], None
    latency = (getattr(world, '_command_latency', None) or {}).get(entity)
    if latency is not None and latency.collecting:
        if names is not None:
            if any(n not in latency.indices for n in names):
                raise ValueError('CommandLatency requires canonical joint actuators, not tendon drives')
            ids = [latency.indices[n] for n in names]
        latency.collect(kind, ids, values)
        if latency.enabled:
            return
    if linear:
        world.stage_targets((entity, kind, ids), values, switch_tick=np.zeros(values.shape, dtype=np.int64))
    elif names is None:
        world.set_actuator_targets(entity, kind, values, ids)
    else:
        world.set_named_actuator_targets(entity, kind, names, values)


class _LatencyGroup:
    """One write mask and one merged schedule per entity; histories belong to nodes."""

    collecting = False

    def __init__(self, world, entity, nodes):
        self.world, self.entity, self.nodes = world, entity, nodes

    def bind(self):
        w = self.world
        if any(action is not None for action, _ in getattr(w, '_host_node_spaces', {}).values()):
            raise ValueError('CommandLatency requires client-side controllers, not host-placed actions')
        self.ir = w.asset_ir(self.entity)
        self.indices = {a.name: i for i, a in enumerate(self.ir.actuators)}
        if not self.indices:
            raise ValueError('CommandLatency needs canonical joint actuators')
        owners = {}
        labels = Counter()
        for node in self.nodes:
            node._resolve_scope(self.ir)
            for name in node.indices:
                if name in owners:
                    other = owners[name]
                    overlap = sorted(node.indices.keys() & other.indices.keys())
                    raise ValueError(f'CommandLatency nodes {other.name!r} and {node.name!r} both claim '
                                     f'actuators {overlap} on {self.entity!r}')
                owners[name] = node
            labels.update({s.group for s in node.specs if s.scope == 'shared' and (s.width or s.width_s)})
        self.enabled = any(node.enabled for node in self.nodes)
        self.mode = latency_mode(w, self.entity) if self.enabled else 'off'
        for node in self.nodes:
            node._bind(self.mode, labels)
        shape = w.batch_size, len(self.indices)
        self._pending = np.empty(shape, np.float32)
        self._switch = np.zeros(shape, np.int64)
        self._written = np.zeros(shape[1], bool)
        self._kinds = np.array([a.command_kind for a in self.ir.actuators])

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
        # Collect in canonical columns so even reordered and partial writes
        # split along the same ownership map. Unclaimed writes stay at k=0.
        due = self._pending
        active = self._written.copy()
        for node in self.nodes:
            # Disjoint scopes let us overwrite the input columns in place.
            ids = node._ids
            due[:, ids], self._switch[:, ids] = node._advance(self._pending, self._written)
            active[ids] = node._active
        if self.enabled:
            for kind in ACTUATOR_TARGET_FIELDS:
                ids = np.flatnonzero(active & (self._kinds == kind)).tolist()
                if ids:
                    self.world.stage_targets((self.entity, kind, ids), due[:, ids], switch_tick=self._switch[:, ids])


class CommandLatency(WorldNode):
    """Passive node for one entity. Delay selectors are actuator names, indices or embodiment roles.

    Specify seconds directly, or ``{'delay_s': .011, 'jitter': {'kind': 'uniform', 'width_s': .002}}``.
    The offset is drawn on reset, before rounding the requested delay up to ticks.
    A more specific delay inherits its group's jitter unless explicitly overridden.
    Nodes on the same entity need distinct names and disjoint actuator scopes.
    Reusing a shared jitter label on disjoint lists adds each node's name to
    that stream's RNG key. Adding or removing a collision changes those draws.
    """

    interval_fusable = True
    reads_state_after_step = False
    after_reload_priorities = {-1}
    after_reset_priorities = {-1}

    def __init__(self, world, entity, delays, *, embodiment=None, name=None):
        if not isinstance(delays, Mapping):
            raise ValueError('Expected a mapping of selectors to delays')
        self.world, self.entity, self.name = world, entity, name or f'{entity}_latency'
        self._config, self._embodiment = deepcopy(dict(delays)), embodiment

    def after_reload(self, *, priority=0, mask=None):
        self.after_reset(mask=mask)

    def _resolve_scope(self, ir):
        selected = _resolve(ir.actuators, self._embodiment, self._config)
        self._ids = np.array(list(selected), dtype=np.intp)
        self.indices = {ir.actuators[i].name: i for i in selected}
        self._kinds = np.array([ir.actuators[i].command_kind for i in selected], dtype=str)
        self.specs = tuple(selected.values())
        self.tick_s = self.world.world_timestep
        self.ticks = round(self.world.scene.control_dt / self.tick_s)
        self._seconds = np.array([s.delay_s for s in self.specs])
        self.nominal = _ceil_ticks(self._seconds, self.tick_s)
        self.enabled = any(self.nominal) or any(s.width or s.width_s for s in self.specs)

    def _bind(self, mode, labels):
        self.mode = mode
        self._paths = {}
        for i, (name, spec) in enumerate(zip(self.indices, self.specs)):
            if not (spec.width or spec.width_s):
                continue
            if spec.scope == 'shared':
                path = ('command_latency', self.entity, 'group', spec.group)
                if labels[spec.group] > 1:
                    path += (self.name,)
            else:
                path = ('command_latency', self.entity, 'actuator', name)
            self._paths[i] = path
        maximum, _ = self._quantize(np.array([s.width for s in self.specs]),
                                    np.array([s.width_s for s in self.specs]))
        self.depth = int(maximum.max(initial=0) // self.ticks)
        shape = self.world.batch_size, len(self.specs)
        self._queue = np.empty((self.depth, *shape), np.float32)
        self._rows, self._cols = np.ogrid[:shape[0], :shape[1]]
        self._cursor = 0
        self.command = np.empty(shape, np.float32)
        self.delay_ticks = np.zeros(shape, np.int64)
        self.requested_s = np.zeros(shape, np.float64)
        self.elapsed = np.zeros((shape[0], 1), np.int64)
        self._active = np.zeros(shape[1], bool)

    def _quantize(self, tick_offsets, second_offsets):
        seconds = self._seconds + second_offsets
        requested = np.maximum(0., seconds + tick_offsets * self.tick_s)
        if self.mode == 'step_quantized':
            # Round the request itself, not a delay already rounded up to a
            # tick. On some backends one tick is a whole control interval.
            steps = np.floor(requested / self.world.scene.control_dt + .5).astype(np.int64)
            return steps * self.ticks, requested
        # Continuous jitter changes the request *before* rounding. Add whole
        # ticks afterwards to avoid floating-point drift at exact multiples.
        ticks = _ceil_ticks(seconds, self.tick_s)
        return np.maximum(0, ticks + tick_offsets), requested

    def after_reset(self, *, priority=0, mask=None):
        rows = self.world.env_ids(mask)
        paths = self._paths
        draws = self.world.sampler.draw_runtime_values({p: Uniform(0., 1.) for p in paths.values()}, rows, dict)
        tick_offsets = np.zeros((len(rows), len(self.specs)), np.int64)
        second_offsets = np.zeros_like(tick_offsets, dtype=np.float64)
        for i, path in paths.items():
            spec = self.specs[i]
            if spec.width_s:
                second_offsets[:, i] = (2 * draws[path] - 1) * spec.width_s
            else:
                tick_offsets[:, i] = (draws[path] * (2 * spec.width + 1)).astype(np.int64) - spec.width
        self.delay_ticks[rows], self.requested_s[rows] = self._quantize(tick_offsets, second_offsets)
        self._fill(rows)

    def _fill(self, rows):
        state = self.world.state()[self.entity]
        for kind in ACTUATOR_TARGET_FIELDS:
            cols = np.flatnonzero(self._kinds == kind)
            if len(cols):
                source = to_numpy(state[ACTUATOR_TARGET_FIELDS[kind]])
                self.command[np.ix_(rows, cols)] = source[np.ix_(rows, self._ids[cols])]
        self._queue[:, rows] = self.command[rows]
        self.elapsed[rows] = 0
        if len(rows) == self.world.batch_size:
            self._active.fill(False)

    @property
    def switch_tick(self):
        return self.delay_ticks % self.ticks

    def _advance(self, pending, written):
        changed = written[self._ids]
        self._active |= changed
        self.command[:, changed] = pending[:, self._ids[changed]]
        due = self.command
        if self.depth:
            # Gather before overwriting the oldest slot. Missing commands hold
            # the previous input, so already queued commands still emerge.
            whole = self.delay_ticks // self.ticks
            previous = self._queue[(self._cursor - whole) % self.depth, self._rows, self._cols]
            due = np.where(whole, previous, self.command)
            self._queue[self._cursor] = self.command
            self._cursor = (self._cursor + 1) % self.depth
        self.elapsed += self.ticks
        return due, self.switch_tick

    def report(self):
        realised = self.delay_ticks * self.tick_s
        # Suppress only representation noise in the reverse conversion, too.
        exact = np.abs(realised - self.requested_s) <= _roundoff_s(self.requested_s, self.tick_s)
        realised = np.where(exact, self.requested_s, realised)
        error = realised - self.requested_s
        low, high = realised.min(axis=0), realised.max(axis=0)
        step_bound = self.world.scene.control_dt / 2 if self.mode == 'step_quantized' else 0.
        return dict(entity=self.entity, mode=self.mode, tick_s=self.tick_s, ticks_per_interval=self.ticks,
                    max_abs_delay_error_s=float(np.abs(error).max(initial=0.)), max_step_quantization_error_s=step_bound,
                    min_realised_delay_s=float(low.min()) if low.size else 0.,
                    max_realised_delay_s=float(high.max()) if high.size else 0.,
                    actuator_min_realised_delay_s=low.tolist(), actuator_max_realised_delay_s=high.tolist(),
                    actuators=[dict(name=n, **s.report()) for n, s in zip(self.indices, self.specs)],
                    nominal_ticks=self.nominal.tolist(), delay_ticks=self.delay_ticks.tolist(),
                    requested_delay_s=self.requested_s.tolist(), realised_delay_s=realised.tolist(),
                    error_s=error.tolist())

    def recording(self):
        return dict(target=self.command, delay_ticks=self.delay_ticks, switch_tick=self.switch_tick,
                    effective_tick=self.elapsed - self.ticks + self.delay_ticks)

    def replay(self, record, report, lane):
        ticks = np.asarray(record['delay_ticks'])
        requested = np.asarray(report['requested_delay_s'][lane])
        columns = slice(None)
        if 'entity' not in report:
            # Legacy recordings described the entire entity, including unclaimed
            # zero-delay columns. Validate the full layout before projecting it.
            layout = dict(zip(self.indices, self.specs))
            expected = [dict(name=name, **layout.get(name, _Delay()).report())
                        for name in self.world._command_latency[self.entity].indices]
            columns = self._ids
        else:
            expected = self.report()['actuators']
        if (report.get('entity', self.entity) != self.entity or report['tick_s'] != self.tick_s
                or report['ticks_per_interval'] != self.ticks or report['mode'] != self.mode
                or report['actuators'] != expected or ticks.shape != (len(expected),) or requested.shape != ticks.shape
                or ticks.dtype.kind not in 'iu' or (ticks < 0).any() or (ticks // self.ticks > self.depth).any()
                or not np.array_equal(ticks % self.ticks, record['switch_tick'])):
            raise ValueError('Incompatible command latency in recording')
        self.requested_s[0] = requested[columns]
        self.delay_ticks[0] = ticks[columns]
        self._fill(np.array([0]))
