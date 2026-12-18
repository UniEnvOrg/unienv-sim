"""Reference pair reducer. Copy each row before the batched MjData scratch is reused."""
from dataclasses import dataclass

import mujoco as mj
import numpy as np
from unienv_sim.world.contact_pairs import ContactPairs, ContactPairsReading, PairReader

from ._identity import geom_identity


@dataclass
class _Pair:
    dist: float
    normal: np.ndarray
    force: float
    points: int


def _snapshot(model, data, indices):
    result = {}
    skipped = 0
    force = np.empty(6)
    for i in range(data.ncon):
        contact = data.contact[i]
        if contact.efc_address < 0:
            continue
        first, second = contact.geom
        if first < 0 or second < 0:
            skipped += 1
            continue
        a, b = indices[first], indices[second]
        if a < 0 or b < 0:
            raise RuntimeError('Unexpected solved contact on a visual-only geom')
        if a == b:
            continue  # Internal to one canonical collider.
        key = (a, b) if a < b else (b, a)
        pair = result.get(key)
        if pair is None:
            pair = result[key] = _Pair(np.inf, None, 0., 0)
        if contact.dist < pair.dist:
            pair.dist = contact.dist
            pair.normal = contact.frame[:3] * (1 if a < b else -1)
        mj.mj_contactForce(model, data, i, force)
        pair.force += abs(force[0])
        pair.points += 1
    return result, skipped


def _merge(union, snapshot):
    for key, current in snapshot.items():
        previous = union.get(key)
        deepest = previous if previous is not None and previous.dist <= current.dist else current
        union[key] = _Pair(deepest.dist, deepest.normal,
                           max(previous.force, current.force) if previous else current.force, deepest.points)


def _pack(rows, skipped, capacity):
    n = len(rows)
    a = np.full((n, capacity), -1, np.int32)
    b = a.copy()
    dist = np.full(a.shape, np.nan)
    normal = np.full((*a.shape, 3), np.nan)
    force = np.zeros_like(dist)
    points = np.zeros_like(a)
    sizes = np.array(list(map(len, rows)), np.int32)
    for i, row in enumerate(rows):
        for j, key in enumerate(sorted(row)[:capacity]):
            pair = row[key]
            a[i, j], b[i, j] = key
            dist[i, j], normal[i, j] = pair.dist, pair.normal
            force[i, j], points[i, j] = pair.force, pair.points
    return ContactPairs(np.minimum(sizes, capacity), np.maximum(sizes - capacity, 0), a, b, dist, normal,
                        force, points, skipped.copy(), np.zeros(n, bool))


class CpuPairs(PairReader):
    def __init__(self, world):
        table = geom_identity(world._host, world._parts)
        super().__init__(world.scene.contact_pairs, tuple(sorted(set(table) - {None})))
        indices = {key: i for i, key in enumerate(self.names)}
        self.indices = [indices.get(key, -1) for key in table]
        n = world.batch_size
        self.snapshot = [{} for _ in range(n)]
        self.union = [{} for _ in range(n)]
        self.steps = np.zeros(n, np.int32)
        self.skipped = np.zeros_like(self.steps)
        self.total_skipped = np.zeros_like(self.steps)
        self.valid = np.zeros(n, bool)

    def invalidate(self, rows):
        self.valid[rows] = False
        self.steps[rows] = self.skipped[rows] = self.total_skipped[rows] = 0
        for row in rows:
            self.snapshot[row].clear()
            self.union[row].clear()

    def accumulate(self, world):
        for row in range(world.batch_size):
            model = world._host if world.native_batch is not None else world._sim.model_at(row)
            data = world._sim.snapshot(row)
            current, skipped = _snapshot(model, data, self.indices)
            self.snapshot[row], self.skipped[row] = current, skipped
            if self.spec.union:
                _merge(self.union[row], current)
                self.total_skipped[row] += skipped
        self.steps += 1
        self.valid.fill(True)

    def read(self, clear_union):
        snapshot = _pack(self.snapshot, self.skipped, self.spec.capacity)
        union = steps = None
        if self.spec.union:
            union = _pack(self.union, self.total_skipped, self.spec.capacity)
            steps = self.steps.copy()
            if clear_union:
                for row in self.union:
                    row.clear()
                self.steps.fill(0)
                self.total_skipped.fill(0)
        return self.checked(ContactPairsReading(**vars(snapshot), valid=self.valid.copy(), union=union, union_steps=steps))
