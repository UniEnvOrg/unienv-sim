"""Graph-safe, ordered per-environment reduction of MJWarp's shared ragged contact array."""
import warp as wp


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


@wp.kernel
def reduce_pairs(nacon: wp.array[int], ncollision: wp.array[int], overflow: wp.array[int],
                 nefc: wp.array[int], njmax: int,
                 solver_mask: int, capacity_mask: int, sticky: bool, links: wp.array[int], geom: wp.array[wp.vec2i],
                 dist: wp.array[float], frame: wp.array[wp.mat33],
                 force: wp.array[wp.spatial_vector], indices: wp.array[int], width: int,
                 snapshot: Table, history: Table, accumulate: bool, steps: wp.array[int], valid: wp.array[wp.bool]):
    row = wp.tid()
    valid[row] = True
    # MJWarp owns the flags. Count rising edges only on sticky runtimes.
    # Without a known solver mask keep treating every nonzero flag as overflow.
    flags = overflow[row]
    raised = flags
    if sticky and solver_mask != 0:
        raised = flags & (flags ^ snapshot.previous_flags[row])
    snapshot.previous_flags[row] = flags
    snapshot.solver_bits[row] = snapshot.solver_bits[row] | (raised & solver_mask)
    # Candidates and contacts have the same batch-wide limit, constraints
    # a per-world limit. Check all three even if the bit is still latched.
    native = int((raised & capacity_mask) != 0 or nacon[0] >= geom.shape[0]
                 or ncollision[0] >= geom.shape[0] or nefc[row] >= njmax)
    snapshot.size[row] = 0
    snapshot.skipped[row] = 0
    snapshot.native[row] = native
    # Consume and clear only this row's solved list, ready for graph replay.
    rank = links[row]
    links[row] = 0
    while rank > 0:
        i = geom.shape[0] - rank
        slot = links.shape[0] - rank
        rank = links[slot]
        links[slot] = 0
        g = geom[i]
        if g[0] < 0 or g[1] < 0:
            snapshot.skipped[row] += 1
            continue
        a = indices[g[0]]
        b = indices[g[1]]
        if a == b:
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
        history.native[row] = history.native[row] | native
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
