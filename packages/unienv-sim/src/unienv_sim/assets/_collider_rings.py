"""Rung R: cut round vessels on actual triangle crossings. Distances in mm."""

import warnings
from dataclasses import dataclass
from itertools import pairwise

import numpy as np
from scipy import ndimage
from scipy.spatial import ConvexHull, cKDTree

from ._collider_measure import axes, hull_mesh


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
    if min(size[:2]) < max(radius * 1.33, 20):
        return None
    frame = _Frame(basis, np.r_[((low + high) / 2)[:2], low[2]] @ basis, size[2], radius, np.inf)
    z = np.linspace(0.025, 0.975, 39) * size[2]
    fan = _fan(48)
    for iteration in range(5):
        radial = frame.outer(surface.scene, z, 48)
        radii = np.nanmedian(radial, 1)
        residual = radial - radii[:, None]
        spread = np.nanmedian(abs(residual), 1)
        valid = np.isfinite(residual) & (abs(residual) < np.maximum(0.1, spread[:, None] * 2.1))
        keep = valid.sum(1) > 24
        if keep.mean() < 0.68:
            return None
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
    return frame if frame.error <= 1 else None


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
    spread = np.nanpercentile(abs(inner - np.nanmedian(inner, axis=1)[:, None]), 80, axis=1)
    if np.isfinite(inner).mean() >= 0.72 and np.nanpercentile(spread, 70) <= max(
        frame.radius * 0.045, 0.65
    ):
        return _Basin(sign, depth, level, split)
    return None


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
        z = np.linspace(0.002, 0.998, 120) * frame.height
        radius = np.nanmedian(frame.outer(surface.scene, z, 60), axis=1)
        good = np.isfinite(radius)
        if good.mean() < 0.9:
            continue
        radius = np.interp(z, z[good], radius[good])
        # A ring has a through hole, not a floor. Also keep solid shoulders
        # (e.g. bottles); leave featureless cylinders and balls to rung F.
        local = (surface.mesh.vertices - frame.origin) @ frame.basis.T
        if (
            not basins
            and _radius(local).min() <= 3
            and (
                np.ptp(radius) < 0.15 * frame.radius
                or max(radius[:12].mean(), radius[-12:].mean()) < 0.75 * frame.radius
            )
        ):
            continue
        return frame, basins, z, radius
    raise ValueError("No round cross-section with a basin, bore or shoulder")


def _samples(start, end, pitch=0.33):
    return np.vstack(
        [
            np.linspace(a, b, 2 + int(length / pitch))
            for a, b, length in zip(start, end, np.linalg.norm(end - start, axis=1))
        ]
    )


def _trace(segments, low, high):
    points = segments.reshape(-1, 2)
    points = points[(points[:, 1] >= low) & (points[:, 1] <= high)]
    for z in (low, high):
        crossing = (segments[:, 0, 1] - z) * (segments[:, 1, 1] - z) < 0
        a, b = segments[crossing].transpose(1, 0, 2)
        delta = b - a
        points = np.vstack([points, a + (z - a[:, 1, None]) * delta / delta[:, 1, None]])
    return np.unique(points, axis=0)


def _chords(points):
    hull = ConvexHull(points)
    a, b = points[hull.simplices].transpose(1, 0, 2)
    normals = hull.equations[:, 0]
    return [
        _samples(a[mask], b[mask]) if mask.any() else np.empty((0, 2))
        for mask in (normals > 1e-6, normals < -1e-6)
    ]


def _cost(points, tree, budget):
    """Predict band error on the radial section including the inscribed inner chord."""
    outer, inner = _chords(points)
    outside = tree.query(outer)[0].max(initial=0)
    result = {}
    for count in range(5, budget + 1):
        cosine = np.cos(np.pi / count)
        inside = tree.query(inner * [cosine, 1])[0].max(initial=0)
        result[count] = max(outside, inside, 0.2 * points[:, 0].max() * (1 - cosine))
    return result


def _allocations(costs, budget):
    """Minimise worst error first. Stop rewarding chord errors below 0.73 mm."""

    def plans(index, left, counts, errors):
        if index == len(costs):
            yield (
                max(0.73, max(errors))
                + 0.03 * sum(max(0.73, x) for x in errors)
                + 0.0005 * sum(counts),
                counts,
            )
            return
        for n in range(5, left - 5 * (len(costs) - 1 - index) + 1):
            yield from plans(index + 1, left - n, counts + [n], errors + [costs[index][n]])

    return min(plans(0, budget, [], []), key=lambda plan: plan[0])


def _section(mesh):
    import trimesh

    segments = trimesh.intersections.mesh_plane(mesh, [0.122, 1, 0], [0, 0, 0])
    segments = segments[segments[:, :, 0].mean(1) > 0]
    return np.stack([np.linalg.norm(segments[:, :, :2], axis=-1), segments[:, :, 2]], axis=-1)


def _bends(points, tree):
    # Where a convex chord bridges a concavity, try splitting at the
    # deepest chord point and at its nearest actual profile point.
    for chord in _chords(points):
        if not len(chord):
            continue
        distance, index = tree.query(chord)
        peak = distance.argmax()
        if distance[peak] > 0.7:
            yield from (tree.data[index[peak], 1], chord[peak, 1])


def _arrange(walls, budget):
    if not walls:
        return []
    sections = [_section(g) for _, g in walls]
    trees = [cKDTree(_samples(*s.transpose(1, 0, 2), 0.2)) for s in sections]
    bands = [(j, *g.bounds[:, 2]) for j, (_, g) in enumerate(walls)]
    options = []
    cache = {}

    def assess(levels):
        for key in levels:
            if key not in cache:
                index, a, b = key
                cache[key] = _cost(_trace(sections[index], a, b), trees[index], budget)
        score, counts = _allocations([cache[key] for key in levels], budget)
        return score, list(zip(levels, counts))

    while len(bands) <= 3 and len(bands) * 5 <= budget:
        score, plan = assess(bands)
        options.append((score, plan))
        if len(bands) == 3 or 5 * (len(bands) + 1) > budget or score < 0.8:
            break
        splits = []
        for i, (index, a, b) in enumerate(bands):
            trace = _trace(sections[index], a, b)
            for z in sorted(set(_bends(trace, trees[index]))):
                if min(z - a, b - z) < 0.85:
                    continue
                split = bands[:i] + [(index, a, z), (index, z, b)] + bands[i + 1 :]
                splits.append((assess(split)[0], split))
        if not splits:
            break
        bands = min(splits, key=lambda row: row[0])[1]
    if not options:
        raise ValueError("Too many wall bands for this budget")
    return min(options, key=lambda row: row[0])[1]


def _radius(points):
    return np.linalg.norm(points[:, :2], axis=1)


def _half(mesh, normal, origin, cap=False):
    import trimesh

    return trimesh.intersections.slice_mesh_plane(
        mesh,
        np.asarray(normal, float),
        np.asarray(origin, float),
        cap=cap,
        engine="earcut",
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


def _handle(mesh, frame, z, radii, cut):
    """Separate a lateral handle by a tangent to the main body."""
    v = mesh.vertices
    rho = _radius(v)
    height = v[:, 2]
    outside = (
        (rho - np.interp(height, z, radii) > 0.23 * frame.radius)
        & (height > 0.08 * frame.height)
        & (height < 0.92 * frame.height)
    )
    if not outside.any() or np.ptp(height[outside]) < 0.4 * frame.height:
        raise ValueError("Not a handle")
    xy = _unit((v[outside, :2] / rho[outside, None]).mean(0))
    slope, offset = np.polyfit(z[12:-12], radii[12:-12], 1)
    if np.max(abs(slope * z[12:-12] + offset - radii[12:-12])) > 0.025 * frame.radius:
        raise ValueError("No handle tangent")
    normal = _unit(np.r_[xy, -slope])
    origin = np.r_[xy * (offset + 1.1), 0]
    body = _half(mesh, -normal, origin)
    try:
        handle = _half(mesh, normal, origin, True)
    except (ValueError, ImportError):
        handle = _half(mesh, normal, origin)
    handle.merge_vertices(digits_vertex=3)
    handle.update_faces(handle.nondegenerate_faces())
    handle.remove_unreferenced_vertices()
    handle.vertices *= 0.001
    return body, [v * 1000 for v in cut(handle)]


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
    multipart = len(meshes) > 1
    for owner, source in enumerate(meshes):
        mesh = trimesh.Trimesh(
            (source.vertices * 1000 - frame.origin) @ frame.basis.T,
            source.faces,
            process=False,
        )
        v = mesh.vertices
        rho = _radius(v)
        if rho.min() > 3:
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
        peak = rho - np.interp(v[:, 2], z, radii) > 0.19 * frame.radius
        if peak.any() and (
            np.linalg.norm((v[peak, :2] / rho[peak, None]).mean(0)) > 0.2 or np.ptp(v[peak, 2]) > 2
        ):
            if multipart:
                raise ValueError("Nonround secondary part")
            mesh, handle = _handle(mesh, frame, z, radii, cut_handle)
            solids.extend((owner, p) for p in handle)
        floors, rims = _floors(mesh, basins, z, radii, multipart)
        solids.extend((owner, p) for p in floors)
        walls.extend((owner, m) for m in rims)
    options["bands"] = _arrange(walls, min(32, budget) - len(solids))
    for (index, low, high), count in options["bands"]:
        owner, mesh = walls[index]
        solids.extend((owner, p) for p in _sectors(_band(mesh, low, high), count))
    if not len(meshes) < len(solids) <= min(32, budget):
        raise ValueError("No useful ring decomposition")
    return [p @ frame.basis + frame.origin for _, p in solids], [owner for owner, _ in solids]
