"""Constrained A8b park search. No synthetic hand hulls or scoring on a pruned reach set."""

from dataclasses import dataclass
import logging

import numpy as np
from scipy.optimize import differential_evolution, minimize

from ._station_clearance import Track

_LOG = logging.getLogger(__name__)
_ARM = .010
_TOOL = .005
_SLACK = .00015


@dataclass(frozen=True)
class Cut:
    model: object
    closed: bool
    t: float
    a: int
    b: int
    margin: float
    other: tuple | None = None


def _violations(model, i, q, closed, count, parked):
    """Separate safety constraints; emit the limiting time and collider pair."""
    j = 1-i
    model.reset(closed)
    path = np.linspace(model.home, q, count)
    trace = Track(model, i, path, check_self=True)
    if trace.contacts:
        g = min(trace.contacts, key=lambda hit: hit.value)
        yield g.value, Cut(model, closed, g.sample/(count-1), g.a, g.b, 0.)
    tools = model.tools[i]
    group = tools or model.arms[i]
    margin = _TOOL if tools else _ARM
    checks = [(group, model.solids), (group, [model.table, model.columns[j]]),
              (tools or model.distal[i], model.base[i] + [model.columns[i]]),
              (group, model.arms[j] + model.tools[j])]
    if tools:
        checks.append((model.arms[i], model.tools[j]))
    for a, b in checks:
        g = trace.closest(a, b, margin)
        if g.value < margin:
            yield g.value, Cut(model, closed, g.sample/(count-1), g.a, g.b, margin)
    model.put(i, q)
    gap, a = min((model.gap(a, model.free, margin), a) for a in group)
    if gap < margin:
        yield gap, Cut(model, closed, 1., a, model.free, margin)
    if parked is not None:
        model.put(j, parked)
        for a, b in checks[3:]:
            gap, x, y = min((model.gap(x, y, margin), x, y) for x in a for y in b)
            if gap < margin:
                yield gap, Cut(model, closed, 1., x, y, margin, tuple(parked))


class Search:
    def __init__(self, models, i, active, parked, rng):
        self.models = models
        self.arm = arm = models[0]
        self.i = i
        self.parked = parked
        self.rng = rng
        self.home = arm.home
        self.bounds = list(zip(np.maximum(arm.low, self.home-np.pi), np.minimum(arm.high, self.home+np.pi)))
        self.shipped = np.asarray(arm.spec.mounts[i].park_q)
        self.cuts = {}
        self.best_attempt = (-np.inf, None, None, None)
        self.coarse = {}
        arm.reset()
        self.active = Track(arm, 1-i, np.vstack([self.home, active]))

    def score(self, q):
        # Closest moving geom at the limiting sweep sample vs stationary park.
        m = self.arm
        m.put(self.i, q)
        g = self.active.closest(m.arms[1-self.i], m.arms[self.i])
        cut = Cut(m, False, 1., g.b, g.a, 0., tuple(self.active.path[g.sample]))
        self.cuts[cut] = True
        return g.value

    def separate(self, q, count, score):
        worst = (np.inf, None)
        active = {}
        for model in self.models:
            for closed in ((False, True) if model.hand else (False,)):
                for value, cut in _violations(model, self.i, q, closed, count, self.parked):
                    # Retain one witness per obstacle and sample, not every
                    # EEF that violates the very same half-space.
                    key = (bool(model.hand), cut.t, cut.b == model.free, cut.b in model.solids, cut.other)
                    if key not in active or active[key][0] > value:
                        active[key] = value, cut
                    if value-cut.margin < worst[0]:
                        worst = value-cut.margin, cut
        for _, cut in active.values():
            self.cuts[cut] = False
        if worst[1] is not None:
            _LOG.info('worst violation %.5f %s', worst[0], worst[1])
        # Compare failed candidates by their worst margin deficit, including
        # otherwise collision-free poses that block the opposite reach sweep.
        deficit, cut = worst
        if score - _ARM < deficit:
            deficit, cut = score - _ARM, None
        if cut is None and deficit >= 0 and count == 21:
            if all(lo <= x <= hi for x, (lo, hi) in zip(q, self.bounds, strict=True)):
                self.coarse[tuple(q)] = score
        elif (worst[1] is not None or deficit < 0) and deficit > self.best_attempt[0]:
            self.best_attempt = deficit, q, cut, count
        return worst[1] is None

    def constraints(self, x):
        q, score = x[:-1], x[-1]
        values = []
        for cut, objective in self.cuts.items():
            m = cut.model
            m.d.qpos[:] = m.closed if cut.closed else m.open
            m.d.qpos[m.joints[1-self.i]] = self.home if cut.other is None else cut.other
            m.put(self.i, self.home + cut.t * (q-self.home))
            gap = m.gap(cut.a, cut.b)
            values.append(gap - (score if objective else cut.margin + _SLACK))
        return np.array(values)

    def refine(self, seed, threshold=None):
        q = seed

        def objective(x):
            length = np.sum((x[:-1]-self.home)**2)
            return length if threshold is not None else -x[-1] + .00003*np.sqrt(length)

        for _ in range(16):
            score = self.score(q)
            valid = self.separate(q, 21, score)
            lower = _ARM + _SLACK if threshold is None else threshold
            result = minimize(objective, np.r_[q, max(score, lower)], method='SLSQP',
                              bounds=[*self.bounds, (lower, .35)],
                              constraints={'type': 'ineq', 'fun': self.constraints},
                              options={'maxiter': 80, 'ftol': 1e-9, 'eps': 1e-6})
            trial = np.round(result.x[:-1], 6)
            trial = np.clip(trial, *np.transpose(self.bounds))
            if np.array_equal(q, trial) and not valid:
                break
            q = trial
            actual = self.score(q)
            _LOG.info('park %s: %s score %.5f goal %.5f cuts %d', self.i, q, actual, result.x[-1], len(self.cuts))
            if (actual >= max(_ARM, result.x[-1]-.00001)
                    and self.separate(q, 21, actual) and self.separate(q, 601, actual)):
                return actual, q
        return None

    def run(self):
        # Start with the shipped solution and add violated path and full-sweep
        # constraints. The stochastic phase uses A8b's seeded MT19937 stream.
        candidates = []
        initial = self.refine(self.shipped)
        if initial is not None:
            candidates.append(initial)

        def penalty(q):
            safety = self.constraints(np.r_[q, 0.])
            objective = np.fromiter(self.cuts.values(), bool)
            return (-min(safety[objective]) + 2*np.maximum(0., -safety[~objective]).sum()
                    + .00003*np.linalg.norm(q-self.home))

        de = differential_evolution(penalty, self.bounds, maxiter=26, popsize=5,
                                    seed=self.rng, polish=False, atol=1e-6, tol=1e-4)
        axis = np.eye(len(self.home))[0]
        for seed in [de.x, self.home, self.home+axis, self.home-axis, *de.population[1:10]]:
            if len(candidates) >= 2:
                break
            solution = self.refine(seed)
            if solution is not None:
                candidates.append(solution)
        if not candidates:
            # A stalled optimizer can miss its score target while visiting
            # a feasible point. Never accept one on its coarse check alone.
            for q, score in sorted(self.coarse.items(), key=lambda row: -row[1]):
                trial = np.asarray(q)
                if self.separate(trial, 601, score):
                    candidates.append((score, trial))
                    break
        if not candidates:
            deficit, q, cut, count = self.best_attempt
            if cut is None:
                raise ValueError(f'No park for side {self.i}; best candidate {q}, '
                                 f'worst sweep clearance {deficit + _ARM:.6f} m')
            raise ValueError(f'No park for side {self.i}; best candidate {q}, worst clearance '
                             f'{deficit + cut.margin:.6f} m ({cut.model.hand or "arm"}, t={cut.t:.5f}, {count} samples)')
        score, best = max(candidates, key=lambda pair: pair[0])
        threshold = max(_ARM + _SLACK, score - .00485)
        shorter = self.refine(best, threshold)
        if shorter is not None and np.linalg.norm(shorter[1]-self.home) < np.linalg.norm(best-self.home):
            return shorter[1]
        return best
