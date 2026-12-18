"""Vectorized CPU contact readback. Own point arrays before MjData is reused."""
from dataclasses import dataclass

import mujoco as mj
import numpy as np
from unienv_sim.world.contact_pairs import ContactPairs, ContactPairsReading, PairReader

from ._identity import contact_identity


_CHUNK = 128
_PYRAMID = mj.mjtCone.mjCONE_PYRAMIDAL


def _normal_force(efc_force, address, dim):
    """The normal component of mj_contactForce on active contacts, in native order."""
    if dim is None:  # Elliptic
        return np.abs(efc_force[address])
    # A frictionless contact is a single unilateral row, not a zero-edge pyramid.
    width = np.maximum(1, 2 * (dim - 1))
    offsets = np.arange(10)  # condim <= 6
    valid = offsets < width[:, None]
    edges = efc_force[np.where(valid, address[:, None] + offsets, 0)]
    return np.abs(np.add.accumulate(np.where(valid, edges, 0.), axis=1)[:, -1])


class _Lookup:
    """Signed canonical keys: sign orients normals, magnitude orders pairs."""
    def __init__(self, indices, width, *, ngeom=None):
        self.ngeom = len(indices) if ngeom is None else ngeom
        self.width = max(width, 1)
        self.indices = np.asarray(indices, dtype=np.int64)
        self.dense = None
        if len(indices) <= 4096:
            self.dense = np.empty((len(indices), len(indices)), np.int32)
            # Fill in blocks to bound temporary storage for large models.
            b = self.indices.astype(np.int32)
            for i in range(0, len(b), 128):
                a = b[i:i+128, None]
                self.dense[i:i+128] = np.where(a <= b, a * self.width + b, -(b * self.width + a))

    def keys(self, geom):
        x, y = geom.T
        if self.dense is not None:
            keys = self.dense[x, y]
        else:
            # Sparse path: form only observed keys; _reduce searches their sorted set.
            a, b = self.indices[x], self.indices[y]
            keys = np.where(a <= b, a * self.width + b, -(b * self.width + a))
        if np.any((self.indices[x] < 0) | (self.indices[y] < 0)):
            raise RuntimeError('Unexpected solved contact on a visual-only geom')
        return keys


@dataclass
class _Pairs:
    keys: np.ndarray
    dist: np.ndarray
    normal: np.ndarray
    force: np.ndarray | None
    points: np.ndarray


class _Chunk:
    """Owned point storage for one row. The last slice survives a flush until the next capture."""
    def __init__(self, pyramid, union, union_forces, flex_ids=None):
        self.flex_ids = flex_ids
        self.union = union
        self.keep_forces = union and union_forces
        self.geom = np.empty((0, 2), np.int32)
        self.dist = np.empty(0)
        self.normal = np.empty((0, 3))
        self.address = np.empty(0, np.int32)
        self.dim = np.empty(0, np.int32) if pyramid else None
        self.efc = np.empty(0)
        self.lengths = []
        self.offsets = []
        self.reset()

    def reset(self):
        self.last = self.end = self.force_end = self.force_start = 0
        self.clear()

    def clear(self):
        self.lengths.clear()
        self.offsets.clear()

    def capture(self, data, *, solved=True):
        n = data.ncon
        self.last = self.end if self.lengths else 0
        self.end = self.last + n
        self.force_start = self.force_end if self.offsets else 0
        if self.union:
            self.lengths.append(n)
            if self.keep_forces:
                self.offsets.append(self.force_start)
        if not n:
            self.force_end = self.force_start
            return
        # No views of this private storage escape the reducer. Grow geometrically
        # (not to capacity: every native point counts even on pair overflow).
        if self.end > self.dist.size:
            capacity = 2 * self.end
            self.geom.resize((capacity, 2), refcheck=False)
            self.dist.resize(capacity, refcheck=False)
            self.normal.resize((capacity, 3), refcheck=False)
            self.address.resize(capacity, refcheck=False)
            if self.dim is not None:
                self.dim.resize(capacity, refcheck=False)
        c = data.contact
        s = slice(self.last, self.end)
        self.geom[s] = c.geom
        if self.flex_ids is not None:
            # Fold native flex IDs into the combined collider namespace before
            # MjData is reused. The last entry maps the native -1 sentinel.
            np.copyto(self.geom[s], self.flex_ids[c.flex], where=self.geom[s] < 0)
        self.dist[s] = c.dist
        self.normal[s] = c.frame[:, :3]
        self.address[s] = c.efc_address
        if self.dim is not None:
            self.dim[s] = c.dim
        if not solved:
            return
        # Even with union forces disabled, the last *solved* snapshot needs
        # its own force rows. In that mode overwrite rather than append them.
        force = data.efc_force
        self.force_end = self.force_start + force.size
        if self.force_end > self.efc.size:
            self.efc.resize(2 * self.force_end, refcheck=False)
        self.efc[self.force_start:self.force_end] = force


def _deepest(index, dist, size):
    minimum = np.full(size, np.inf)
    np.minimum.at(minimum, index, dist)
    # Preserve the first contact (and first substep) on equal distances.
    tied = np.flatnonzero(dist == minimum[index])
    first = np.full(size, len(index), dtype=np.intp)
    np.minimum.at(first, index[tied], tied)
    return first


def _reduce(lookup, chunk, *, latest, forces):
    """Reduce the last sample for a read, or all staged samples for the union."""
    start = chunk.last if latest else 0
    if start == chunk.end:
        return None, 0
    geom = chunk.geom[start:chunk.end]
    address = chunk.address[start:chunk.end]
    valid = address >= 0
    unbound = (geom[:, 0] < 0) | (geom[:, 1] < 0)
    skipped = np.count_nonzero(valid & unbound)
    active = np.flatnonzero(valid & ~unbound)
    if not active.size:
        return None, skipped
    signed = lookup.keys(geom[active])
    code = np.abs(signed)
    # Drop internal contacts between pieces of an IR geom, but retain actual
    # flex self contacts (a == b, normal in native point order).
    keep = (code % (lookup.width + 1) != 0) | (geom[active, 0] >= lookup.ngeom)
    active, signed, code = active[keep], signed[keep], code[keep]
    if not active.size:
        return None, skipped
    keys = np.unique(code)
    pair = np.searchsorted(keys, code)
    dist = chunk.dist[start + active]
    first = _deepest(pair, dist, keys.size)
    normal = chunk.normal[start + active[first]]
    normal[signed[first] < 0] *= -1
    step = 0 if latest else np.repeat(np.arange(len(chunk.lengths)), chunk.lengths)[active]
    # Separate (substep, pair) bins: never sum forces across time. The number
    # of substeps is bounded and bins only span keys actually seen in the chunk.
    bins = step * keys.size + pair
    points = np.bincount(bins)[bins[first]]
    if forces:
        offsets = chunk.force_start if latest else np.asarray(chunk.offsets)[step]
        dim = None if chunk.dim is None else chunk.dim[start + active]
        values = _normal_force(chunk.efc, address[active] + offsets, dim)
        totals = np.bincount(bins, weights=values)
        force = np.zeros(keys.size)
        np.maximum.at(force, pair, totals[bins])
    else:
        force = None
    return _Pairs(keys, dist[first], normal, force, points), skipped


def _merge(previous, current):
    if previous is None or current is None:
        return current if previous is None else previous
    codes = np.concatenate((previous.keys, current.keys))
    keys = np.unique(codes)
    index = np.searchsorted(keys, codes)
    dist = np.concatenate((previous.dist, current.dist))
    first = _deepest(index, dist, len(keys))
    force = None
    if current.force is not None:
        force = np.zeros(len(keys))
        np.maximum.at(force, index, np.concatenate((previous.force, current.force)))
    return _Pairs(keys, dist[first], np.concatenate((previous.normal, current.normal))[first], force,
                  np.concatenate((previous.points, current.points))[first])


def _pack(rows, skipped, capacity, width):
    n = len(rows)
    a = np.full((n, capacity), -1, np.int32)
    b = a.copy()
    dist = np.full(a.shape, np.nan)
    normal = np.full((*a.shape, 3), np.nan)
    force = np.zeros_like(dist)
    points = np.zeros_like(a)
    sizes = np.zeros(n, np.int32)
    for i, row in enumerate(rows):
        if row is None:
            continue
        sizes[i] = len(row.keys)
        s = slice(0, min(capacity, sizes[i]))
        a[i, s], b[i, s] = np.divmod(row.keys[s], width)
        dist[i, s], normal[i, s] = row.dist[s], row.normal[s]
        force[i, s] = np.nan if row.force is None else row.force[s]
        points[i, s] = row.points[s]
    return ContactPairs(np.minimum(sizes, capacity), np.maximum(sizes - capacity, 0), a, b, dist, normal,
                        force, points, np.asarray(skipped, np.int32).copy(), np.zeros(n, bool))


class CpuPairs(PairReader):
    def __init__(self, world):
        model = world._host
        table = contact_identity(model, world._parts, world._flexes)
        self.flex_ids = None
        if model.nflex:
            self.flex_ids = np.full(model.nflex + 1, -1, np.int32)
            for flex in world._flexes.values():
                self.flex_ids[flex.id] = model.ngeom + flex.id
        super().__init__(world.scene.contact_pairs, tuple(sorted(set(table) - {None})))
        indices = {key: i for i, key in enumerate(self.names)}
        self.lookup = _Lookup([indices.get(key, -1) for key in table], len(indices), ngeom=model.ngeom)
        self.pyramid = world._host.opt.cone == _PYRAMID
        n = world.batch_size
        self.pending = [_Chunk(self.pyramid, self.spec.union, self.spec.union_forces, self.flex_ids) for _ in range(n)]
        self.union = [None] * n
        self.steps = [0] * n
        self.total_skipped = np.zeros(n, np.int32)
        self.valid = [False] * n

    def invalidate(self, rows):
        for row in rows:
            self.valid[row] = False
            self.steps[row] = self.total_skipped[row] = 0
            self.union[row] = None
            self.pending[row].reset()

    def _flush(self, row):
        chunk = self.pending[row]
        if chunk.lengths:
            current, skipped = _reduce(self.lookup, chunk, latest=False, forces=self.spec.union_forces)
            self.union[row] = _merge(self.union[row], current)
            self.total_skipped[row] += skipped
            chunk.clear()

    def accumulate(self, world):
        for row, chunk in enumerate(self.pending):
            chunk.capture(world._sim.snapshot(row))
            self.valid[row] = True
            self.steps[row] += 1
            if len(chunk.lengths) == _CHUNK:
                self._flush(row)

    def _reading(self, snapshots, clear_union, solved):
        rows, skipped = zip(*(_reduce(self.lookup, s, latest=True, forces=solved) for s in snapshots))
        snapshot = _pack(rows, skipped, self.spec.capacity, self.lookup.width)
        union = steps = None
        if self.spec.union:
            for row in range(len(self.pending)):
                self._flush(row)
            union = _pack(self.union, self.total_skipped, self.spec.capacity, self.lookup.width)
            steps = np.asarray(self.steps, np.int32)
            if clear_union:
                self.union = [None] * len(self.union)
                self.steps = [0] * len(self.steps)
                self.total_skipped.fill(0)
        valid = np.asarray(self.valid) if solved else np.ones_like(self.valid)
        return self.checked(ContactPairsReading(**vars(snapshot), valid=valid, union=union, union_steps=steps,
                                                solver_warnings=np.zeros(len(valid), np.int32),
                                                solver_warnings_cumulative=np.zeros(len(valid), np.int32), solved=solved))

    def read(self, clear_union):
        return self._reading(self.pending, clear_union, True)

    def collision(self, world):
        snapshots = []
        for row in range(world.batch_size):
            model, data = world.native_snapshot(row)
            mj.mj_fwdPosition(model, data)
            chunk = _Chunk(False, False, False, self.flex_ids)
            chunk.capture(data, solved=False)
            snapshots.append(chunk)
        return self._reading(snapshots, False, False)
