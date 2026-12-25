"""Rung R: cut star-shaped vessels on actual triangle crossings. Distances in mm."""

import warnings
from dataclasses import dataclass
from itertools import pairwise

import numpy as np
from scipy import ndimage
from scipy.spatial import ConvexHull, QhullError, cKDTree

from ._collider_measure import axes, hull_mesh, ray_scene


@dataclass
class _Basin:
    sign: int
    depth: float
    level: float
    knob_radius: float


@dataclass
class _Frame:
    basis: np.ndarray
    origin: np.ndarray
    height: float
    radius: float
    error: float

    def probe(self, scene, starts, direction):
        rays = np.concatenate(
            (
                starts @ self.basis + self.origin,
                np.broadcast_to(direction, starts.shape) @ self.basis,
            ),
            axis=-1,
        )
        distance = scene.cast_rays(rays.astype("f"), nthreads=1)["t_hit"].numpy().astype(float)
        distance[~np.isfinite(distance)] = np.nan
        return distance

    def outer(self, scene, z, count):
        unit = _fan(count)
        starts = np.zeros((len(z), count, 3))
        starts[:, :, :2] = unit * 2 * self.radius
        starts[:, :, 2] = z[:, None]
        return 2 * self.radius - self.probe(scene, starts, np.c_[-unit, np.zeros(count)])


def _unit(v):
    return v / np.linalg.norm(v)


def _fan(count):
    # Offset rays slightly so that a seam on the coordinate axes cannot bias the fit.
    angle = (np.arange(count) + 0.123) * 2 * np.pi / count
    return np.stack([np.cos(angle), np.sin(angle)], axis=-1)


def _fit_axis(surface, direction):
    """Estimate centre by radial residuals, trimming handles and spouts."""
    u = np.eye(3)[np.argmin(abs(direction))]
    u = _unit(u - direction * (u @ direction))
    basis = np.array([u, np.cross(direction, u), direction])
    points = surface.mesh.vertices @ basis.T
    low = points.min(0)
    high = points.max(0)
    size = high - low
    radius = max(size[:2]) / 2
    if min(size[:2]) < 20:
        return None
    frame = _Frame(basis, np.r_[((low + high) / 2)[:2], low[2]] @ basis, size[2], radius, np.inf)
    z = np.linspace(0.025, 0.975, 39) * size[2]
    fan = _fan(48)
    # Use the box centre as a fallback for broad, non-circular sections.
    if min(size[:2]) < radius * 1.33:
        return frame
    for iteration in range(5):
        radial = frame.outer(surface.scene, z, 48)
        radii = np.nanmedian(radial, 1)
        residual = radial - radii[:, None]
        spread = np.nanmedian(abs(residual), 1)
        valid = np.isfinite(residual) & (abs(residual) < np.maximum(0.1, spread[:, None] * 2.1))
        keep = valid.sum(1) > 24
        if keep.mean() < 0.68:
            return frame
        shifts = [
            np.linalg.lstsq(np.c_[fan[mask], np.ones(mask.sum())], row[mask], rcond=None)[0][:2]
            for mask, row in zip(valid[keep], residual[keep])
        ]
        shift = np.median(shifts, 0)
        if np.linalg.norm(shift) < 0.02:
            break
        if iteration < 4:
            frame.origin += shift @ basis[:2]
    spread = np.nanpercentile(abs(residual), 80, 1)
    frame.radius = np.nanmax(radii)
    frame.error = max(
        np.nanmedian(spread) / frame.radius / 0.018,
        np.nanpercentile(spread, 80) / frame.radius / 0.047,
    )
    return frame


def _basin(frame, scene, sign):
    """Look into either end. An annular recess can have a central knob."""
    radii = np.linspace(0.005, 0.999, 180) * frame.radius
    starts = np.zeros((len(radii), 96, 3))
    starts[:, :, :2] = _fan(96) * radii[:, None, None]
    starts[:, :, 2] = frame.height * (2 if sign > 0 else -1)
    heights = starts[0, 0, 2] - sign * frame.probe(scene, starts, [0, 0, -sign])
    profile = sign * np.nanmedian(heights, axis=1)
    high = np.nan_to_num(profile, nan=-1e6)
    low = np.nan_to_num(profile, nan=1e6)
    # Close narrow grooves before deciding where the floor ends.
    guard = max(2, round(3 / (radii[1] - radii[0])))
    low = ndimage.minimum_filter1d(ndimage.maximum_filter1d(low, guard), guard)
    peak = guard + np.argmax(high[guard:] - np.minimum.accumulate(low)[:-guard])
    floor = low[: peak - guard + 1]
    rim = high[peak]
    depth = rim - floor.min()
    level = (floor.min() + 0.24) * sign
    if depth <= 2.05 or not 0 < level < frame.height:
        return None
    knob = np.median(floor[: max(guard, 3)]) - floor.min() > 1.7
    split = radii[floor.argmin()] if knob else 0.0
    z = level + sign * np.linspace(0.05, 0.93, 33) * (depth - 0.24)
    fan = _fan(64)
    starts = np.zeros((len(z), 64, 3))
    starts[:, :, 2] = z[:, None]
    starts[:, :, :2] = fan * split
    inner = frame.probe(scene, starts, np.c_[fan, np.zeros(64)]) + split
    # The axis must see a surrounding wall. Its radius need not be constant:
    # a square rim or a lobed cup still admits a radial partition.
    if (np.isfinite(inner).mean(1) >= 0.95).mean() >= 0.72:
        return _Basin(sign, depth, level, split)
    return None


def _bore(frame, scene):
    # A cap can span the axis without a single vertex anywhere near the axis.
    starts = np.zeros((9, 3))
    starts[1:, :2] = 3 * _fan(8)
    starts[:, 2] = -1
    return not np.isfinite(frame.probe(scene, starts, [0, 0, 1])).any()


def _detect(surface):
    frames = []
    tested = []
    for direction in axes(surface.mesh):
        if any(abs(direction @ other) > 0.999998 for other in tested):
            continue
        tested.append(direction)
        if frame := _fit_axis(surface, direction):
            frames.append(frame)
    for frame in sorted(frames, key=lambda x: x.error):
        basins = [b for sign in (-1, 1) if (b := _basin(frame, surface.scene, sign))]
        if frame.error > 1 and not basins:
            continue
        z = np.linspace(0.002, 0.998, 120) * frame.height
        radius = np.nanmedian(frame.outer(surface.scene, z, 60), axis=1)
        good = np.isfinite(radius)
        if good.mean() < 0.9:
            continue
        radius = np.interp(z, z[good], radius[good])
        # A ring has a through hole, not a floor. Also keep solid shoulders
        # (e.g. bottles); leave featureless cylinders and balls to rung F.
        if (
            not basins
            and not _bore(frame, surface.scene)
            and (
                np.ptp(radius) < 0.15 * frame.radius
                or max(radius[:12].mean(), radius[-12:].mean()) < 0.75 * frame.radius
            )
        ):
            continue
        return frame, basins, z, radius
    raise ValueError("No surrounding wall with a basin, bore or shoulder")


def _samples(start, end, pitch):
    return np.vstack(
        [
            np.linspace(a, b, 2 + int(length / pitch))
            for a, b, length in zip(start, end, np.linalg.norm(end - start, axis=1))
        ]
    )


# A sector of a triangulated wall has two kinds of vertices: original vertices
# inside the wedge, and crossings of mesh edges with its two radial planes.
# Cache elementary wedges so unions have exactly the same convex hull as a
# fresh pair of mesh cuts, including on long, flat sides.
_STEPS = 72
_SPAN = 24


def _cells(mesh):
    directions = _fan(_STEPS)
    v = mesh.vertices
    edges = mesh.edges_unique
    angle = np.arctan2(v[:, 1], v[:, 0])
    bins = np.floor(angle * (_STEPS / (2 * np.pi)) - 0.123).astype(int) % _STEPS
    cuts = []
    for x, y in directions:
        d = v[:, 1] * x - v[:, 0] * y
        a, b = edges[(d[edges[:, 0]] > 0) != (d[edges[:, 1]] > 0)].T
        crossing = v[a] + (v[b] - v[a]) * (d[a] / (d[a] - d[b]))[:, None]
        cuts.append(crossing[crossing[:, :2] @ [x, y] > 0])
    return [np.vstack((cuts[i], v[bins == i], cuts[(i + 1) % _STEPS])) for i in range(_STEPS)]


def _arcs(mesh, scene):
    """Measure chord errors on the actual hulls in each band, in mm."""
    cells = _cells(mesh)
    costs = np.full((_STEPS, _SPAN), np.inf)
    fan = _fan(_STEPS)
    # A round wall needs no 120-degree wedges. Keep the long arcs for
    # straight sides of rectangular and oblong dishes.
    outer = np.array([_radius(cell).max(initial=0) for cell in cells])
    limit = _SPAN if np.ptp(outer) > outer.max() * 0.1 else 12
    for i in range(_STEPS):
        samples = []
        arc = np.empty((0, 3))
        for length in range(1, limit + 1):
            arc = np.vstack([arc, cells[(i + length - 1) % _STEPS]])
            try:
                hull = ConvexHull(arc)
            except (QhullError, ValueError):
                samples.append(np.empty((0, 3)))
                continue
            # Ignore faces internal to adjacent sectors or bands. Measure both
            # facet centres and long edges (including chords across the mouth).
            normals = hull.equations[:, :3]
            sides = fan[[i, (i + length) % _STEPS]]
            keep = (abs(normals[:, 2]) < 1 - 1e-8) & (
                (abs(normals[:, :2] @ sides.T) > 1e-6).all(1) | (abs(normals[:, 2]) > 1e-6)
            )
            tri = arc[hull.simplices[keep]]
            # Probe long edges and facet centres, not tessellation noise.
            delta = tri - np.roll(tri, 1, axis=1)
            long = np.einsum("ijk,ijk->ij", delta, delta) > 1
            samples.append(np.vstack([tri[long.any(1)].mean(1), (tri - 0.5 * delta)[long]]))
            if not len(samples[-1]):
                samples[-1] = arc[:1]
            arc = arc[hull.vertices]
        lengths = np.array(list(map(len, samples)))
        if lengths.sum():
            points = np.vstack(samples).astype("f")
            hits = scene.compute_closest_points(points, nthreads=1)
            delta = points - hits["points"].numpy()
            # An inward chord through the solid wall isn't exposed excess.
            visible = np.einsum("ij,ij->i", delta, hits["primitive_normals"].numpy()) > 0
            error = np.linalg.norm(delta, axis=1) * visible
            costs[i, np.flatnonzero(lengths)] = np.maximum.reduceat(
                error, np.cumsum(lengths)[lengths > 0] - lengths[lengths > 0]
            )
    return costs, cells


def _partitions(costs, budget):
    """Cyclic minimax DP: try every starting angle and every final arc length."""
    starts = np.arange(_STEPS)[:, None]
    previous = np.arange(_STEPS + 1)[:, None] - np.arange(1, _SPAN + 1)
    values = costs[(starts[:, :, None] + previous) % _STEPS, np.arange(_SPAN)]
    values[:, previous < 0] = np.inf
    score = np.full((_STEPS, _STEPS + 1), np.inf)
    score[:, 0] = 0
    back = []
    plans = {}
    for n in range(1, min(budget, _STEPS) + 1):
        candidates = np.maximum(score[:, previous], values)
        back.append(candidates.argmin(axis=2) + 1)
        score = candidates.min(axis=2)
        first = score[:, -1].argmin()
        worst = score[first, -1]
        if np.isfinite(worst):
            end = _STEPS
            cuts = []
            for step in reversed(back):
                end -= int(step[first, end])
                cuts.append(int(first + end) % _STEPS)
            plans[n] = (float(worst), cuts[::-1])
    return plans


def _allocate(plans, budget):
    # A common error threshold is attainable iff the smallest qualifying
    # count in each band fits. Stop rewarding chord errors below 0.73 mm.
    errors = sorted({max(0.73, e) for table in plans for e, _ in table.values()})
    for worst in errors:
        counts = [
            next((n for n, (e, _) in table.items() if e <= worst), budget + 1) for table in plans
        ]
        if sum(counts) > budget:
            continue
        # Use spare pieces to lower the remaining large errors, without
        # spending pieces on a band already below the resolution floor.
        while sum(counts) < budget:
            moves = [
                ((table[n][0] - max(0.73, error)) / (k - n), j, k)
                for j, (table, n) in enumerate(zip(plans, counts))
                for k, (error, _) in table.items()
                if k > n and sum(counts) + k - n <= budget
            ]
            if not moves or max(moves)[0] <= 0.01:
                break
            _, j, k = max(moves)
            counts[j] = k
        return worst + 0.03 * sum(max(0.73, t[n][0]) for t, n in zip(plans, counts)), [
            t[n][1] for t, n in zip(plans, counts)
        ]
    return None


def _bend(mesh):
    """Propose a height for the next split from real radial traces.

    The highest part of a diagonal bridge need not be near the change of
    slope (e.g. a projecting lip). Measure both resulting chords, including
    the actual segment crossings at the proposed cut, before choosing it.
    """
    import trimesh

    low, high = mesh.bounds[:, 2]
    if high - low < 1.7:
        return 0, 0
    traces = []
    for x, y in _fan(8):
        seg = trimesh.intersections.mesh_plane(mesh, [-y, x, 0], [0, 0, 0])
        seg = seg[seg[:, :, :2].mean(1) @ [x, y] > 0]
        if len(seg):
            trace = np.stack((seg[:, :, :2] @ [x, y], seg[:, :, 2]), axis=-1)
            traces.append((trace, cKDTree(_samples(*trace.transpose(1, 0, 2), 0.2))))

    def assess(level=None):
        errors = []
        for trace, tree in traces:
            points = trace.reshape(-1, 2)
            if level is None:
                sides = [points]
            else:
                mask = (trace[:, 0, 1] < level) != (trace[:, 1, 1] < level)
                a, b = trace[mask].transpose(1, 0, 2)
                crossing = a + (b - a) * ((level - a[:, 1]) / (b[:, 1] - a[:, 1]))[:, None]
                below = points[:, 1] < level
                sides = [np.vstack((points[keep], crossing)) for keep in (below, ~below)]
            for side in sides:
                if len(side) < 3:
                    continue
                try:
                    hull = ConvexHull(side)
                except QhullError:
                    continue
                a, b = side[hull.simplices[abs(hull.equations[:, 0]) > 1e-6]].transpose(1, 0, 2)
                # Midpoints and quarter points of the long chords.
                test = (a + np.arange(1, 8)[:, None, None] / 8 * (b - a)).reshape(-1, 2)
                errors.append(tree.query(test)[0].max(initial=0))
        return max(errors, default=0)

    depth = assess()
    if depth < 0.8:
        return 0, 0
    cost, level = min((assess(h), h) for h in np.linspace(low + 0.85, high - 0.85, 24))
    return (depth - cost, level)


def _arrange(walls, budget, options):
    if not walls:
        return []
    bands = [(j, *g.bounds[:, 2]) for j, (_, g) in enumerate(walls)]
    cache = {}
    scores = []
    scenes = [ray_scene(g) for _, g in walls]
    while len(bands) <= 4 and len(bands) * 3 <= budget:
        for key in bands:
            if key not in cache:
                j, low, high = key
                section = _band(walls[j][1], low, high)
                errors, cells = _arcs(section, scenes[j])
                cache[key] = (_partitions(errors, budget), cells, _bend(section))
        allocation = _allocate([cache[key][0] for key in bands], budget)
        if allocation is None:
            break
        score, cuts = allocation
        scores.append((score, list(zip(bands, cuts))))
        (depth, level), k = max((cache[key][2], k) for k, key in enumerate(bands))
        if depth < 0.16 or score < 0.8:
            break
        j, a, b = bands[k]
        bands[k : k + 1] = [(j, a, level), (j, level, b)]
    if not scores:
        raise ValueError("Too many wall bands for this budget")
    _, plan = min(scores, key=lambda row: row[0])
    options["bands"] = [(key, len(cuts)) for key, cuts in plan]
    options["cuts"] = [cuts for _, cuts in plan]
    pieces = []
    for key, cuts in plan:
        cells = cache[key][1]
        for a, b in pairwise(cuts + cuts[:1]):
            arc = cells[a:b] if b > a else cells[a:] + cells[:b]
            pieces.append((walls[key[0]][0], np.vstack(arc)))
    return pieces


def _radius(points):
    return np.linalg.norm(points[:, :2], axis=1)


def _half(mesh, normal, origin):
    import trimesh

    return trimesh.intersections.slice_mesh_plane(
        mesh,
        np.asarray(normal, float),
        np.asarray(origin, float),
    )


def _band(mesh, low, high):
    if low > mesh.bounds[0, 2]:
        mesh = _half(mesh, [0, 0, 1], [0, 0, low])
    if high < mesh.bounds[1, 2]:
        mesh = _half(mesh, [0, 0, -1], [0, 0, high])
    return mesh


def _sectors(mesh, count):
    # Identical planes on the two sides of each cut, including the wrap.
    angles = (np.arange(count) + 0.0123) * 2 * np.pi / count
    normals = np.c_[-np.sin(angles), np.cos(angles), np.zeros(count)]
    for i, normal in enumerate(normals):
        yield _half(
            _half(mesh, normal, np.zeros(3)), -normals[(i + 1) % count], np.zeros(3)
        ).vertices


def _clip(mesh, field):
    """Keep field >= 0. Interpolate the same contour on both sides of each edge."""
    import trimesh

    d = field[mesh.faces]
    triangles = mesh.triangles
    pieces = [triangles[d.min(1) >= 0]]
    for count in (1, 2):
        rows = np.flatnonzero((d >= 0).sum(1) == count)
        # Rotate each face so its exceptional vertex comes first.
        first = (d[rows] >= 0).argmax(1) if count == 1 else d[rows].argmin(1)
        cols = (first[:, None] + np.arange(3)) % 3
        a, b, c = triangles[rows[:, None], cols].transpose(1, 0, 2)
        x, y, z = d[rows[:, None], cols].T[:, :, None]
        u = a + (b - a) * x / (x - y)
        v = a + (c - a) * x / (x - z)
        if count == 1:
            pieces.append(np.stack((a, u, v), 1))
        else:
            pieces.extend((np.stack((u, b, c), 1), np.stack((u, c, v), 1)))
    points = np.concatenate(pieces).reshape(-1, 3)
    cut = trimesh.Trimesh(points, np.arange(len(points)).reshape(-1, 3), process=False)
    cut.merge_vertices(digits_vertex=4)
    cut.update_faces(cut.nondegenerate_faces())
    cut.remove_unreferenced_vertices()
    return cut


def _close(handle, z, radii):
    """Close the two sides of a cut *separately* for CoACD, leaving the bore open."""
    boundary = handle.edges[
        np.bincount(handle.edges_unique_inverse)[handle.edges_unique_inverse] == 1
    ]
    # Reverse directed edges to give the cap the opposite winding. Use a fan
    # back to the profile: the contour is curved, not planar, and may overlap
    # under projection. Never cone together distinct roots of the handle.
    links = {b: a for a, b in boundary}
    if len(links) != len(boundary) or set(links) != set(links.values()):
        return  # Non-manifold input: use CoACD's normal preprocessing.
    caps = []
    centres = []
    while links:
        loop = [next(iter(links))]
        while (j := links.pop(loop[-1])) != loop[0]:
            loop.append(j)
        centre = handle.vertices[loop].mean(0)
        centre[:2] = _unit(centre[:2]) * np.interp(centre[2], z, radii)
        pole = np.full(len(loop), len(handle.vertices) + len(centres))
        caps.append(np.column_stack([loop, np.roll(loop, -1), pole]))
        centres.append(centre)
    if caps:
        handle.vertices = np.vstack([handle.vertices, centres])
        handle.faces = np.vstack([handle.faces, *caps])


def _blocked(mesh, direction, pieces):
    """Check 17 mm straight passages normal to the handle, in its radial plane.

    Return None where there is no applicable hole.
    Find bounded apertures in the *visual* silhouette. Test a common path
    through both shapes, not merely the area of transmitted rays. Near the
    threshold verify the sphere sweep in 3D rather than counting grid pixels.
    """
    import trimesh

    radial = np.r_[direction, 0.0]
    across = np.cross([0, 0, 1], radial)
    # Only the positive side belongs to this appendage. Include the axis
    # inside the projection, so a recess open at one end isn't counted.
    step = max(0.35, mesh.scale / 2048)
    r = np.arange(-2, (mesh.vertices @ radial).max() + 2, step)
    h = np.arange(mesh.bounds[0, 2] - 2, mesh.bounds[1, 2] + 2, step)
    rays = np.empty((len(h), len(r), 6), "f")
    rays[:, :, :3] = r[:, None] * radial - mesh.scale * across
    rays[:, :, 2] = h[:, None]
    rays[:, :, 3:] = across
    visual = ray_scene(mesh)
    mask = np.isfinite(visual.cast_rays(rays, nthreads=1)["t_hit"].numpy())
    labels, _ = ndimage.label(ndimage.binary_fill_holes(mask) & ~mask)

    def fits(hole, source, scenes):
        width = ndimage.distance_transform_edt(np.pad(hole, 1))[1:-1, 1:-1] * step
        if width.max() < 8.5 - step:
            return False
        peak = source[np.unravel_index(width.argmax(), width.shape)][:3]
        grid = np.arange(-2, 3) * (step / 3)
        centres = peak + grid[:, None, None] * radial + grid[:, None] * [0, 0, 1]
        t = np.linspace(0, 2 * mesh.scale, 1 + int(np.ceil(4 * mesh.scale)))
        path = (centres[:, :, None, :] + t[:, None] * across).astype("f")
        # At most 0.25 mm to a sample along the line. The closest approach
        # to a point on the surface is perpendicular to the line.
        return np.any(
            np.minimum.reduce(
                [scene.compute_distance(path, nthreads=1).numpy().min(-1) for scene in scenes]
            )
            ** 2
            >= 8.5**2 + 0.25**2
        )

    collision = None
    for label, region in enumerate(ndimage.find_objects(labels), 1):
        hole = labels[region] == label
        if min(hole.shape) * step < 17 - step or not fits(hole, rays[region], [visual]):
            continue
        if collision is None:
            collision = ray_scene(trimesh.util.concatenate([hull_mesh(p)[0] for p in pieces]))
        clear = ~np.isfinite(collision.cast_rays(rays[region], nthreads=1)["t_hit"].numpy())
        if not fits(hole & clear, rays[region], [visual, collision]):
            return True
    return None if collision is None else False


def _handle(mesh, frame, z, radii):
    """Follow r(z), not a tangent plane. Ignore lips, corners and disconnected noise."""
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components

    mesh.merge_vertices(digits_vertex=4)
    v = mesh.vertices
    rho = _radius(v)
    profile = np.interp(v[:, 2], z, radii)
    distance = rho - profile - max(1.0, frame.radius * 0.025)
    outside = distance > 0
    edges = mesh.edges_unique
    links = edges[outside[edges].all(axis=1)]
    if not len(links):
        return mesh, []
    graph = coo_matrix((np.ones(len(links)), links.T), shape=(len(v), len(v)))
    _, labels = connected_components(graph, directed=False)
    handles = []
    for label in np.unique(labels[distance > 0.12 * frame.radius]):
        component = labels == label
        peak = component & (distance > 0.08 * frame.radius)
        if peak.sum() < 3 or np.ptp(v[peak, 2]) < 2:
            continue
        direction = (v[peak, :2] / rho[peak, None]).mean(0)
        if np.linalg.norm(direction) < 0.86:
            continue
        handles.append((component, _unit(direction)))
    if not handles:
        return mesh, []
    pieces = []
    taken = np.zeros(len(v), dtype=bool)
    for component, direction in handles:
        handle = _clip(mesh, np.where(component, distance, -abs(distance)))
        if len(handle.faces) < 4:
            continue
        _close(handle, z, radii)
        handle.vertices *= 0.001
        taken |= component
        pieces.append((handle, direction))
    body = _clip(mesh, np.where(taken, -distance, abs(distance)))
    return body, pieces


def _slabs(mesh, z, radii):
    """Cut closed shoulders at successive deepest insets below the outer convex envelope."""
    cuts = list(mesh.bounds[:, 2])
    for _ in range(3):
        depth, level = 1.35, None
        for a, b in pairwise(cuts):
            ids = (z > a) & (z < b)
            points = np.c_[radii[ids], z[ids]]
            if len(points) < 5 or np.linalg.matrix_rank(points - points[0]) < 2:
                continue
            planes = ConvexHull(points).equations
            planes = planes[planes[:, 0] > 1e-6]
            inset = -(points @ planes[:, :2].T + planes[:, 2]).max(1)
            peak = inset.argmax()
            if inset[peak] > depth:
                depth, level = inset[peak], points[peak, 1]
        if level is None:
            break
        cuts.append(level)
        cuts.sort()
    return [_band(mesh, a, b).vertices for a, b in pairwise(cuts)]


def _floors(mesh, basins, z, radii, multipart):
    low, high = mesh.bounds[:, 2]
    walls = []
    solids = []
    for basin in sorted(basins, key=lambda item: -item.depth):
        level = basin.level
        # A noisy floor can poke through the median height. Even a single
        # such vertex will pull an entire wall wedge across the cavity.
        # Clear the central floor relief before cutting the wall.
        if not basin.knob_radius:
            v = mesh.vertices
            h = (v[:, 2] - level) * basin.sign
            radius = np.interp(level, z, radii)
            central = (_radius(v) < 0.78 * radius) & (h < min(2, basin.depth * 0.3))
            raise_by = h[central].max(initial=-1.0)
            if raise_by >= 0:
                level += basin.sign * (raise_by + 0.02)
        if not low + 0.25 < level < high - 0.25:
            continue
        if basin.sign > 0:
            wall = _band(mesh, level, high)
            high = level
        else:
            wall = _band(mesh, low, level)
            low = level
        if basin.knob_radius > 0:
            inside = _radius(wall.triangles_center) < basin.knob_radius
            # The split is inferred across the whole visual. This owner may
            # supply only the knob or only the wall, not both.
            if inside.all():
                solids.append(wall.vertices)
                continue
            if inside.any():
                solids.append(wall.submesh([inside], append=True, repair=False).vertices)
                wall = wall.submesh([~inside], append=True, repair=False)
        walls.append(wall)
    middle = _band(mesh, low, high)
    slabs = _slabs(middle, z, radii)
    # Split a large floor disc to leave room for four shared points per adjacent sector.
    for i, points in enumerate(slabs):
        adjacent = sum(
            (side > 0 and i == len(slabs) - 1) or (side < 0 and i == 0)
            for side in [w.centroid[2] - middle.centroid[2] for w in walls]
        )
        if adjacent and (len(points) > 64 or multipart):
            solids.extend(_sectors(hull_mesh(points)[0], 3 if adjacent > 1 else 2))
        else:
            solids.append(points)
    return solids, walls


def rings(surface, meshes, budget, cut_handle, options):
    """Return cuts in body coordinates with an owner index for every piece."""
    import trimesh

    with warnings.catch_warnings():
        warnings.filterwarnings("ignore", message="All-NaN slice encountered")
        frame, basins, z, radii = _detect(surface)
    solids = []
    walls = []
    handles = []
    bore = _bore(frame, surface.scene)
    multipart = len(meshes) > 1
    for owner, source in enumerate(meshes):
        mesh = trimesh.Trimesh(
            (source.vertices * 1000 - frame.origin) @ frame.basis.T,
            source.faces,
            process=False,
        )
        if bore:
            if multipart:
                raise ValueError("Non-solid secondary part")
            if frame.height > 4 * frame.radius and len(basins) == 2:
                edges = [
                    mesh.bounds[0, 2],
                    *sorted(b.level for b in basins),
                    mesh.bounds[1, 2],
                ]
                walls.extend((owner, _band(mesh, a, b)) for a, b in pairwise(edges))
            else:
                walls.append((owner, mesh))
            continue
        if not multipart and frame.error <= 1:
            visual = mesh
            mesh, handles = _handle(mesh, frame, z, radii)
        floors, rims = _floors(mesh, basins, z, radii, multipart)
        solids.extend((owner, p) for p in floors)
        walls.extend((owner, m) for m in rims)
    # Only a single-owner vessel is split into body and appendages. Retry
    # blocked handles once, charging their extra pieces to the same budget.
    # A Quality-triggered retry is shared with the 17 mm check, not in
    # addition to it. A spout with no aperture need not spend extra pieces.
    retry = options.get("handle_retry", [])
    cuts = [cut_handle(m, fine=i in retry) for i, (m, _) in enumerate(handles)]
    for attempt in range(2):
        pieces = solids + [(0, v * 1000) for group in cuts for v in group]
        pieces.extend(_arrange(walls, budget - len(pieces), options))
        if not len(meshes) < len(pieces) <= budget:
            raise ValueError("No useful ring decomposition")
        passages = [_blocked(visual, direction, [p for _, p in pieces]) for _, direction in handles]
        if handles:
            options["passages"] = [i for i, state in enumerate(passages) if state is not None]
        blocked = [i for i, state in enumerate(passages) if state]
        if not blocked:
            break
        if attempt or retry:
            raise ValueError("17 mm handle passage obstructed after fine cut")
        options["handle_retry"] = blocked
        options["retry_reason"] = "17 mm passage"
        for i in blocked:
            cuts[i] = cut_handle(handles[i][0], fine=True)

    return [p @ frame.basis + frame.origin for _, p in pieces], [owner for owner, _ in pieces]
