"""Graph-safe, ordered per-environment reduction of MJWarp's shared ragged contact array.

Optional runtime: only imported by the two adapters when binding contact pairs.
The adapters supply arrays, not simulator models or version-specific Data objects.
"""
import logging

import torch
import warp as wp

from .contact_pairs import ContactPairs, ContactPairsReading, PairReader


@wp.struct
class Table:
    keys: wp.array2d[int]
    points: wp.array2d[int]
    dist: wp.array2d[float]
    normal: wp.array2d[wp.vec3]
    force: wp.array2d[float]
    size: wp.array[int]
    skipped: wp.array[int]
    native: wp.array[int]
    # Only Newton clears flags on every solve. Also retain unread overflows
    # there, separately from the last snapshot and the clearable union.
    per_solve: bool
    pending: wp.array2d[int]
    previous_flags: wp.array[int]
    solver_bits: wp.array[int]
    seen: wp.array2d[int]


@wp.func
def _mark(t: Table, row: int, key: int):
    # A bit per possible overflow pair gives exact distinct counts even if
    # dropped pairs reappear many substeps later. Only touched on overflow.
    word = key >> 5
    bit = int(1) << (key & 31)
    if (t.seen[row, word] & bit) == 0:
        t.seen[row, word] = t.seen[row, word] | bit
        t.size[row] += 1


@wp.func
def _add(t: Table, row: int, key: int, dist: float, normal: wp.vec3, force: float, points: int, union: bool):
    # Binary search and insertion into a short sorted prefix. Always retain
    # the lexicographically first C pairs, independent of contact order.
    capacity = t.keys.shape[1]
    n = wp.min(t.size[row], capacity)
    lo = int(0)
    hi = n
    while lo < hi:
        mid = (lo + hi) // 2
        if t.keys[row, mid] < key:
            lo = mid + 1
        else:
            hi = mid
    if lo < n and t.keys[row, lo] == key:
        if dist < t.dist[row, lo]:
            t.dist[row, lo] = dist
            t.normal[row, lo] = normal
            if union:
                t.points[row, lo] = points
        if union:
            t.force[row, lo] = wp.max(t.force[row, lo], force)
        else:
            t.force[row, lo] += force
            t.points[row, lo] += points
    else:
        if n == capacity:
            if lo == capacity:
                _mark(t, row, key)
                return
            _mark(t, row, t.keys[row, n - 1])
        else:
            t.size[row] += 1
        j = wp.min(n, capacity - 1)
        while j > lo:
            t.keys[row, j] = t.keys[row, j - 1]
            t.dist[row, j] = t.dist[row, j - 1]
            t.normal[row, j] = t.normal[row, j - 1]
            t.force[row, j] = t.force[row, j - 1]
            t.points[row, j] = t.points[row, j - 1]
            j -= 1
        t.keys[row, lo] = key
        t.dist[row, lo] = dist
        t.normal[row, lo] = normal
        t.force[row, lo] = force
        t.points[row, lo] = points


@wp.kernel
def compact_solved(nacon: wp.array[int], worldid: wp.array[int], address: wp.array2d[int], links: wp.array[int]):
    # One head per row followed by one successor per native candidate. Rank
    # capacity-i puts the earliest contact first, with zero as the null link.
    # Each atomic keeps the earlier of two contacts in this slot and inserts
    # the other after it. Thus even racing threads preserve native sum order
    # and deepest-point ties. No allocation, host count or per-row upper bound.
    i = wp.tid()
    if i >= nacon[0] or address[i, 0] < 0:
        return
    slot = worldid[i]
    rank = worldid.shape[0] - i
    while rank > 0:
        old = wp.atomic_max(links, slot, rank)
        slot = links.shape[0] - wp.max(old, rank)
        rank = wp.min(old, rank)


@wp.func
def _status(row: int, nacon: wp.array[int], ncollision: wp.array[int], overflow: wp.array[int],
            nefc: wp.array[int], njmax: int, capacity: int, solver_mask: int, capacity_mask: int,
            snapshot: Table, valid: wp.array[wp.bool]):
    valid[row] = True
    # MJWarp owns these sticky flags. Count rising edges without clearing them.
    # Without a known solver mask keep treating every nonzero flag as overflow.
    flags = overflow[row]
    raised = flags
    if not snapshot.per_solve and solver_mask != 0:
        raised = flags & (flags ^ snapshot.previous_flags[row])
    snapshot.previous_flags[row] = flags
    snapshot.solver_bits[row] = snapshot.solver_bits[row] | (raised & solver_mask)
    # Candidates and contacts have the same batch-wide limit, constraints
    # a per-world limit. Check all three even if the bit is still latched.
    snapshot.native[row] = int((raised & capacity_mask) != 0 or nacon[0] >= capacity
                               or ncollision[0] >= capacity or nefc[row] >= njmax)


@wp.kernel
def track_status(nacon: wp.array[int], ncollision: wp.array[int], overflow: wp.array[int],
                 nefc: wp.array[int], njmax: int, capacity: int, solver_mask: int, capacity_mask: int,
                 snapshot: Table, valid: wp.array[wp.bool]):
    # Snapshot-only readers can defer point reduction, but not the warning edges.
    _status(wp.tid(), nacon, ncollision, overflow, nefc, njmax, capacity, solver_mask,
            capacity_mask, snapshot, valid)


@wp.kernel
def reduce_pairs(nacon: wp.array[int], ncollision: wp.array[int], overflow: wp.array[int],
                 nefc: wp.array[int], njmax: int,
                 solver_mask: int, capacity_mask: int, links: wp.array[int], geom: wp.array[wp.vec2i],
                 dist: wp.array[float], frame: wp.array[wp.mat33],
                 force: wp.array[wp.spatial_vector], indices: wp.array2d[int], width: int,
                 snapshot: Table, history: Table, accumulate: bool, steps: wp.array[int], valid: wp.array[wp.bool],
                 deferred: bool, flex: wp.array[wp.vec2i], ngeom: int):
    row = wp.tid()
    if not deferred:
        _status(row, nacon, ncollision, overflow, nefc, njmax, geom.shape[0], solver_mask,
                capacity_mask, snapshot, valid)
    snapshot.size[row] = 0
    snapshot.skipped[row] = 0
    # Consume and clear only this row's solved list, ready for graph replay.
    rank = links[row]
    links[row] = 0
    while rank > 0:
        i = geom.shape[0] - rank
        slot = links.shape[0] - rank
        rank = links[slot]
        links[slot] = 0
        g = geom[i]
        is_flex = g[0] < 0 or g[1] < 0
        if is_flex:
            # Native flex IDs follow native geom IDs in the standalone lookup.
            # Newton's rigid-only model has no flex bindings.
            if ngeom < 0:
                snapshot.skipped[row] += 1
                continue
            f = flex[i]
            if g[0] < 0 and f[0] >= 0:
                g[0] = ngeom + f[0]
            if g[1] < 0 and f[1] >= 0:
                g[1] = ngeom + f[1]
            if g[0] < 0 or g[1] < 0:
                snapshot.skipped[row] += 1
                continue
        owner_row = row % indices.shape[0]
        a = indices[owner_row, g[0]]
        b = indices[owner_row, g[1]]
        if a < 0 or b < 0:
            if is_flex:
                snapshot.skipped[row] += 1
            continue
        # Ignore contacts internal to a decomposed rigid collider, but
        # never drop a real flex self contact (a == b).
        if a == b and not is_flex:
            continue
        normal = frame[i][0]
        if a > b:
            normal = -normal
        key = wp.min(a, b) * width + wp.max(a, b)
        _add(snapshot, row, key, dist[i], normal, wp.abs(force[i][0]), 1, False)
    steps[row] += 1
    count = wp.min(snapshot.size[row], snapshot.keys.shape[1])
    if accumulate:
        history.skipped[row] += snapshot.skipped[row]
        history.native[row] = history.native[row] | snapshot.native[row]
        for j in range(count):
            _add(history, row, snapshot.keys[row, j], snapshot.dist[row, j], snapshot.normal[row, j],
                 snapshot.force[row, j], snapshot.points[row, j], True)
    if snapshot.size[row] > count:
        # A key discarded by this substep cannot be in the first C of the
        # union either. Transfer only its membership, then reuse the scratch.
        for k in range(snapshot.seen.shape[1]):
            bits = snapshot.seen[row, k]
            if bits != 0:
                if accumulate:
                    for j in range(32):
                        if (bits & (int(1) << j)) != 0:
                            _mark(history, row, k * 32 + j)
                snapshot.seen[row, k] = 0
    if snapshot.per_solve:
        if snapshot.size[row] > count or (accumulate and history.size[row] > snapshot.keys.shape[1]):
            snapshot.pending[row, 0] += 1
        if snapshot.native[row] != 0:
            snapshot.pending[row, 1] += 1


def _overflow_masks(mjw):
    flags = getattr(mjw, 'OverflowType', None)
    names = {name: int(getattr(flags, name, 0)) for name in ('ITERATIONS', 'LS_ITERATIONS')}
    solver = names['ITERATIONS'] | names['LS_ITERATIONS']
    # Complement the integer, not IntFlag: unknown future bits must fail closed.
    return solver, ~solver, names


def _table(n, capacity, width, device):
    def zeros(shape, dtype=int):
        return wp.zeros(shape, dtype=dtype, device=device)

    t = Table()
    shape = (n, capacity)
    t.keys = zeros(shape)
    t.points = zeros(shape)
    t.dist = zeros(shape, float)
    t.normal = zeros(shape, wp.vec3)
    t.force = zeros(shape, float)
    t.size, t.skipped, t.native = zeros(n), zeros(n), zeros(n)
    t.previous_flags, t.solver_bits = zeros(n), zeros(n)
    words = (width * width + 31) // 32 if width * (width + 1) // 2 > capacity else 1
    t.seen = zeros((n, words))
    return t


def _clear(t, rows):
    for array in (t.size, t.skipped, t.native, t.seen):
        if rows is None:
            array.zero_()
        else:
            wp.to_torch(array).index_fill_(0, rows, 0)


def _pack(t, width):
    size = wp.to_torch(t.size)
    keys = wp.to_torch(t.keys)
    capacity = keys.shape[1]
    valid = torch.arange(capacity, device=keys.device)[None, :] < size[:, None]
    return ContactPairs(size.clamp_max(capacity), (size - capacity).clamp_min(0),
                        torch.where(valid, keys // width, -1), torch.where(valid, keys % width, -1),
                        torch.where(valid, wp.to_torch(t.dist), torch.nan),
                        torch.where(valid[..., None], wp.to_torch(t.normal), torch.nan),
                        torch.where(valid, wp.to_torch(t.force), 0.), torch.where(valid, wp.to_torch(t.points), 0),
                        wp.to_torch(t.skipped).clone(), wp.to_torch(t.native).bool())


class WarpPairReader(PairReader):
    """CUDA storage shared by the native MJWarp and Lab Newton readers."""

    def _allocate(self, world, geom_identity, capacity, flags, logger):
        self.logger = logger
        self.solver_mask, self.capacity_mask, self.warning_names = _overflow_masks(flags)
        self.width = max(1, len(self.names))
        if self.width ** 2 > 2 ** 31:
            raise ValueError('Too many canonical geoms for int32 contact pair keys')
        indices = {key: i for i, key in enumerate(self.names)}
        self.n, self.device = world.batch_size, str(world.device)
        lookup = [indices[key] if key is not None else -1 for key in geom_identity]
        self.indices = wp.array([lookup], dtype=int, device=self.device)
        self.ids = wp.from_torch(torch.arange(capacity, dtype=torch.int32, device=self.device))
        self.force = wp.zeros(capacity, dtype=wp.spatial_vector, device=self.device)
        self.links = wp.zeros(self.n + capacity, dtype=int, device=self.device)
        self.steps = wp.zeros(self.n, dtype=int, device=self.device)
        self.snapshot = _table(self.n, self.spec.capacity, self.width, self.device)
        self.history = _table(self.n, self.spec.capacity, self.width, self.device) if self.spec.union else self.snapshot
        self.previous_read = torch.zeros(self.n, device=self.device, dtype=torch.int32)
        self.valid = torch.zeros(self.n, device=self.device, dtype=torch.bool)
        self.device_valid = wp.from_torch(self.valid)

    def _launch(self, nacon, ncollision, overflow, nefc, njmax, worldid, address, geom, dist, frame,
                force, snapshot, accumulate, steps, valid, *, deferred=False, flex=None, ngeom=-1):
        wp.launch(compact_solved, dim=worldid.shape[0], device=self.device,
                  inputs=[nacon, worldid, address, self.links])
        # Each contact belongs to just one row. Separate blocks avoid serializing
        # every row's ordered insertions in the same divergent warp at small N.
        wp.launch(reduce_pairs, dim=self.n, block_dim=1, device=self.device,
                  inputs=[nacon, ncollision, overflow, nefc, njmax, self.solver_mask, self.capacity_mask,
                          self.links, geom, dist, frame, force,
                          self.indices, self.width, snapshot, self.history, accumulate, steps, valid, deferred, flex, ngeom])

    def _reset(self, rows, flags):
        self.invalidate(rows)
        wp.to_torch(self.snapshot.previous_flags)[rows] = wp.to_torch(flags)[rows]
        wp.to_torch(self.snapshot.solver_bits).index_fill_(0, rows, 0)
        self.previous_read.index_fill_(0, rows, 0)

    def invalidate(self, rows):
        self.valid.index_fill_(0, rows, False)
        wp.to_torch(self.steps).index_fill_(0, rows, 0)
        _clear(self.snapshot, rows)
        if self.spec.union:
            _clear(self.history, rows)

    def read(self, clear_union):
        return self._reading(self.snapshot, self.valid, clear_union, True)

    def _reading(self, table, valid, clear_union, solved):
        snapshot = _pack(table, self.width)
        if not solved:
            snapshot.normal_force.masked_fill_(snapshot.a >= 0, torch.nan)
        union = steps = None
        if self.spec.union:
            union = _pack(self.history, self.width)
            if not self.spec.union_forces:
                union.normal_force.masked_fill_(union.a >= 0, torch.nan)
            steps = wp.to_torch(self.steps).clone()
            if clear_union:
                _clear(self.history, None)
                self.steps.zero_()
        cumulative = wp.to_torch(self.snapshot.solver_bits).clone()
        new = cumulative & ~self.previous_read
        if solved:
            self.previous_read.copy_(cumulative)
            if self.logger.isEnabledFor(logging.DEBUG):
                for name, bit in self.warning_names.items():
                    if bit and name not in self._warned and (new & bit).any():
                        self.logger.debug('MJWarp solver warning: %s', name)
                        self._warned.add(name)
        return self.checked(ContactPairsReading(**vars(snapshot), valid=valid.clone(), union=union,
                                                union_steps=steps, solved=solved, solver_warnings=new,
                                                solver_warnings_cumulative=cumulative))
