"""Balance the contact patch of an upright free object's *authored* convex pieces.

Build-time tooling for mesh recipes, never an import- or simulation-time repair.
All inputs must share the same Z-up, metre frame. Requires the mesh extra.
"""

from itertools import pairwise

import numpy as np
import trimesh
from scipy.optimize import linprog
from scipy.spatial import ConvexHull, QhullError

_BAND = 0.00025
_SOLE_CLOSING = 0.003
_SHIFT_THRESHOLD = 0.00005


def _support_level(points, center):
    # Try vertex heights from the bottom up. For each quadrant, a binary
    # search gives its first vertex at or above each candidate level.
    x, y, z = points.T
    levels = np.unique(z)
    quadrant = (x >= center[0]).astype(int) + 2 * (y >= center[1])
    count = np.zeros(len(levels), dtype=int)
    for i in range(4):
        heights = np.sort(z[quadrant == i])
        first = np.searchsorted(heights, levels)
        count += np.append(heights, np.inf)[first] <= levels + _BAND
    candidates = levels[count >= 3]
    return float(candidates[0]) if len(candidates) else None


def _symmetric(points):
    # Opposite XY sites must also be at the same height. Allow roundoff,
    # not a geometric tolerance that could hide a one-sided contact.
    reflected = points.copy()
    reflected[:, :2] = 2 * points[:, :2].mean(axis=0) - points[:, :2]
    return all(np.any(np.max(abs(points - p), axis=1) < 1e-10) for p in reflected)


def _square(normals):
    # For unit corner direction d, the required support is the maximum
    # of n·d over the polygon normals (scaled by edge distance) and all
    # quarter-turns. Minimise it to maximise corner radius. The minimum
    # occurs on a face normal of this dual polygon, not in a vertex arc.
    quarter = normals[:, ::-1] * [-1, 1]
    dual = ConvexHull(np.vstack((normals, quarter, -normals, -quarter)))
    face = dual.equations[np.argmax(dual.equations[:, 2])]
    first = face[:2] / -face[2]
    second = first[::-1] * [-1, 1]
    return np.array([first, second, -first, -second])


def _rectangle(xy):
    """Maximum area, centred, principal-axis rectangle inside the band polygon."""
    center = xy.mean(axis=0)
    polygon = ConvexHull(xy - center)
    # Integrate moments of the filled polygon by triangles (0, a, b).
    # PCA of the raw sites would overweight densely tessellated edges.
    a = polygon.points[polygon.vertices]
    b = np.roll(a, -1, axis=0)
    area = a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0]
    weights = area / area.sum()
    mean = weights @ (a + b) / 3
    second = sum((v.T * weights) @ v for v in (a, b, a + b)) / 12
    values, axes = np.linalg.eigh(second - np.outer(mean, mean))
    center += mean
    planes = polygon.equations
    normals = planes[:, :2] / -(planes[:, 2] + planes[:, :2] @ mean)[:, None]
    if values[1] <= 1.25 * values[0]:
        # A round foot has no reliable principal orientation.
        return center + _square(normals)

    # All four corners satisfy each edge halfspace iff the half-extents
    # satisfy u*x + v*y <= 1, with u,v nonnegative. The maximum of x*y
    # lies at an intersection or the stationary point on a single edge.
    u, v = abs(normals @ axes).T
    i, j = np.triu_indices(len(u), 1)
    det = u[i] * v[j] - u[j] * v[i]
    valid = det != 0
    corners = np.column_stack((v[j] - v[i], u[i] - u[j]))[valid] / det[valid, None]
    edges = np.column_stack((u, v))
    stationary = 0.5 / edges[(u > 0) & (v > 0)]
    candidates = np.vstack((corners, stationary))
    feasible = candidates[
        (candidates > 0).all(axis=1) & (candidates @ edges.T <= 1 + 1e-12).all(axis=1)
    ]
    x, y = feasible[np.argmax(feasible.prod(axis=1))]
    return center + np.array([[x, y], [-x, y], [-x, -y], [x, -y]]) @ axes.T


def _rebuild(vertices):
    # Preserve narrow but valid triangles; merging nearby vertices or
    # removing short edges independently can leave holes in the hull.
    hull = ConvexHull(vertices)
    faces = hull.simplices.copy()
    a, b, c = vertices[faces].transpose(1, 0, 2)
    normals = np.cross(b - a, c - a)
    inward = (normals * hull.equations[:, :3]).sum(axis=1) < 0
    faces[inward] = faces[inward, ::-1]
    mesh = trimesh.Trimesh(vertices, faces, process=False)
    mesh.remove_unreferenced_vertices()
    return mesh


def _support_polygon(pieces, z0, center):
    vertices = np.vstack([p.vertices for p in pieces])
    xy = vertices[vertices[:, 2] <= z0 + _BAND, :2]
    return _polygon_margin(xy, center)


def _polygon_margin(xy, center):
    if len(xy) < 3:
        return None
    polygon = ConvexHull(xy)
    planes = polygon.equations
    margin = -np.max(planes[:, :2] @ center[:2] + planes[:, 2])
    # The largest inscribed circle need not be centred on the COM.
    circle = linprog(
        [0, 0, -1],
        A_ub=np.column_stack((planes[:, :2], np.ones(len(planes)))),
        b_ub=-planes[:, 2],
        bounds=[(None, None), (None, None), (0, None)],
    )
    if not circle.success:
        return None
    return xy[polygon.vertices].tolist(), float(margin), float(circle.x[2])


def _check_support(pieces, result, report, support):
    if support is None:
        return pieces, dict(report, reason="no_support_polygon")
    polygon, margin, radius = support
    required = max(0.002, 0.1 * radius)
    report.update(
        polygon_xy_m=polygon,
        com_margin_m=margin,
        inradius_m=radius,
        required_margin_m=required,
    )
    if margin < required:
        return pieces, dict(report, reason="com_margin")
    return result, dict(report, ok=True)


def _sole(pieces, visual, center, report, thickness, sole_band_m):
    try:
        from shapely import MultiPoint, polygons, union_all
    except ImportError as e:
        raise ImportError(
            "Support sole fitting requires shapely>=2: install unienv-sim[mesh]"
        ) from e

    z0 = report["z0_m"]
    # Count the *union*, not the sum of projected areas. In particular,
    # tessellation and overlapping surfaces must not fill a recessed base.
    band = visual.slice_plane([0, 0, z0 + sole_band_m], [0, 0, -1])
    faces = polygons(band.triangles[:, :, :2])
    patch = union_all([face for face in faces if face.area > 0])
    footprint = patch.convex_hull
    fill = patch.area / footprint.area if footprint.area else 0.0
    report["band_fill"] = fill
    if fill < 0.9:
        report["sole_skipped"] = "visual band fills less than 90% of its convex hull"
        return None  # ordinary levelling and per-hull fitting instead

    # A shallow groove such as a book hinge can split an otherwise flat base.
    # Close gaps up to 6 mm for connectivity and centre coverage only: neither
    # the 90% fill test nor the sole footprint should gain any material.
    closed = patch.buffer(_SOLE_CLOSING).buffer(-_SOLE_CLOSING)
    if closed.geom_type != "Polygon" or not closed.contains(footprint.centroid):
        report["sole_skipped"] = "disconnected or recessed visual band"
        return None

    report.update(raised_vertices=0, max_raise_m=0.0, band_shift_m=0.0, isolated_tips=0)
    # Use the full cover on box-like bases, but never square off round feet.
    rectangle = footprint.oriented_envelope  # minimum rotated rectangle
    report["band_rectangularity"] = patch.area / rectangle.area
    if report["band_rectangularity"] >= 0.95:
        footprint = rectangle
    xy = np.asarray(footprint.exterior.coords)[:-1]
    bottom = np.column_stack((xy, np.full(len(xy), z0)))
    report["sole_area_m2"] = footprint.area
    top = z0 + thickness
    cuts = {}
    for i, piece in enumerate(pieces):
        v = np.asarray(piece.vertices)
        low = v[:, 2] < top
        if not low.any():
            continue
        # Exact half-space cut, including chamfers that overhang the sole.
        # Raising the old vertices vertically would change the sides above it.
        edges = piece.edges_unique
        crossing = edges[low[edges[:, 0]] != low[edges[:, 1]]]
        a, b = v[crossing].transpose(1, 0, 2)
        section = a + (b - a) * ((top - a[:, 2:]) / (b - a)[:, 2:])
        section[:, 2] = top
        projection = MultiPoint(np.vstack((v[low], section))[:, :2]).convex_hull
        if not projection.intersection(footprint).area:
            if v[:, 2].min() <= z0 + _BAND:
                return pieces, dict(report, reason="unsupported_outside_sole")
            continue
        cuts[i] = low, section, projection

    # A thin, separate convex prism can force CPU cooking on PhysX. For a
    # single supporting hull join the base directly to its upper vertices.
    # Never do this across vessel walls: the wedge would fill the cavity.
    if len(cuts) == 1:
        i = next(iter(cuts))
        vertices = np.asarray(pieces[i].vertices)
        upper = vertices[vertices[:, 2] > z0 + _BAND]
        if not len(upper):
            return pieces, dict(report, reason="degenerate_hull")
        merged = _rebuild(np.vstack((upper, bottom)))
        if not merged.is_volume:
            return pieces, dict(report, reason="degenerate_hull")
        result = list(pieces)
        result[i] = merged
        report.update(
            changed_hulls=[i], merged_hull=i, sole_thickness_m=0.0,
            raised_vertices=int(np.count_nonzero(vertices[:, 2] < z0)),
            max_raise_m=max(0.0, float(z0 - vertices[:, 2].min())),
        )
        return _check_support(pieces, result, report, _support_polygon([merged], z0, center))

    result = []
    report["sole_thickness_m"] = thickness
    for i, piece in enumerate(pieces):
        if i not in cuts:
            result.append(piece)
            continue
        v = np.asarray(piece.vertices)
        low, section, projection = cuts[i]
        report["raised_vertices"] += int(low.sum())
        report["max_raise_m"] = max(report["max_raise_m"], float(top - v[:, 2].min()))
        report["changed_hulls"].append(i)
        if v[:, 2].max() <= top:
            if not footprint.covers(projection):
                return pieces, dict(report, reason="partial_sole_coverage")
            report["replaced_hulls"].append(i)
            continue
        clipped = _rebuild(np.vstack((v[~low], section)))
        if not clipped.is_volume:
            return pieces, dict(report, reason="degenerate_hull")
        result.append(clipped)
    sole = _rebuild(np.vstack((bottom, np.column_stack((xy, np.full(len(xy), top))))))
    if not sole.is_volume:
        return pieces, dict(report, reason="degenerate_hull")
    return _check_support(pieces, [*result, sole], report, _support_polygon([sole], z0, center))


def _rest_rotation(visual, center):
    """Shortest rotation from a stable lower face's outward normal to -Z."""
    planes = ConvexHull(visual.vertices).equations
    normals, offsets = planes[:, :3], planes[:, 3]
    for i in normals[:, 2].argsort():
        normal = normals[i]
        if normal[2] >= 0:
            break
        foot = center - (normal @ center + offsets[i]) * normal
        # A face is the intersection of its plane with all the *other*
        # halfspaces. Ignore coplanar triangles, including internal diagonals.
        distances = normals @ foot + offsets
        if distances.max() > 1e-12:
            continue
        if np.any(abs(planes[distances >= -1e-12] - planes[i]) > 1e-10):
            continue  # on an edge or vertex, not strictly inside
        # Rodrigues' formula for two unit vectors, never antiparallel here.
        x, y, _ = normal
        skew = np.array([[0.0, 0.0, x], [0.0, 0.0, y], [-x, -y, 0.0]])
        return np.eye(3) + skew + (skew @ skew) / (1 - normal[2])
    return None


def _inscribed_pad(island):
    from shapely import affinity

    rectangle = island.oriented_envelope
    center = island.centroid
    rectangle = affinity.translate(
        rectangle, center.x - rectangle.centroid.x, center.y - rectangle.centroid.y
    )
    low, high = 0.0, 1.0
    for _ in range(36):
        scale = (low + high) / 2
        if island.covers(affinity.scale(rectangle, scale, scale)):
            low = scale
        else:
            high = scale
    return affinity.scale(rectangle, 0.995 * low, 0.995 * low)


def _cut_hull(piece, normal, offset):
    """Keep normal·x >= offset, including exact intersections on crossing edges."""
    vertices = np.asarray(piece.vertices)
    distance = vertices @ normal - offset
    low = distance < 0
    if not low.any():
        return piece
    if distance.max() <= 0:
        raise QhullError("Cut removes the entire hull")
    edges = piece.edges_unique
    a, b = edges[low[edges[:, 0]] != low[edges[:, 1]]].T
    t = distance[a] / (distance[a] - distance[b])
    section = vertices[a] + (vertices[b] - vertices[a]) * t[:, None]
    return _rebuild(np.vstack((vertices[~low], section)))


def _split_islands(piece, owned, band):
    """Partition one parent into consecutive pad owners, never cutting a foot."""
    if len(owned) > 1:
        centers = np.array([pad.centroid.coords[0] for pad, _, _ in owned])
        axis = np.ptp(centers, axis=0).argmax()
        owned.sort(key=lambda item: item[0].centroid.coords[0][axis])
    result = []
    for j, ((a, left, _), (b, right, _)) in enumerate(pairwise(owned)):
        direction = np.subtract(b.centroid.coords[0], a.centroid.coords[0])
        if not direction.any():
            return None
        direction /= np.linalg.norm(direction)
        start = (np.asarray(left.exterior.coords) @ direction).max()
        stop = (np.asarray(right.exterior.coords) @ direction).min()
        middle = (start + stop) / 2
        for component in band:
            span = np.asarray(component.exterior.coords) @ direction
            if span.min() <= middle <= span.max():
                return None
        # A bent chain can place a later island in the piece just split
        # off. Never merge its pad back across the cut.
        if any(
            np.dot(pad.centroid.coords[0], direction) <= middle
            for pad, _, _ in owned[j + 2 :]
        ):
            return None
        normal = np.r_[direction, 0.0]
        result.append(_cut_hull(piece, -normal, -middle))
        piece = _cut_hull(piece, normal, middle)
    return [*result, piece]


def _islands(pieces, visual, center, report, width, clearance, tilt_limit):
    try:
        from shapely import MultiPoint, get_parts, polygons, set_precision, union_all
    except ImportError as e:
        raise ImportError(
            "Island soles require shapely>=2: install unienv-sim[mesh]"
        ) from e

    rotation = _rest_rotation(visual, center)
    if rotation is None:
        return pieces, dict(report, reason="no_rest_face")
    tilt = float(np.degrees(np.arccos(np.clip(rotation[2, 2], -1.0, 1.0))))
    report.update(rest_tilt_deg=tilt, rest_normal=rotation[2].tolist(), islands=[])
    if tilt > tilt_limit:
        return pieces, dict(report, reason="rest_tilt")
    visual = visual.copy()
    visual.vertices = visual.vertices @ rotation.T
    z0 = float(visual.bounds[0, 2])
    top = z0 + clearance
    report.update(
        z0_m=z0, correction_limit_m=max(0.003, float(visual.extents[2]) * 0.01)
    )
    sliced = visual.slice_plane([0, 0, z0 + width], [0, 0, -1])
    triangles = polygons(sliced.triangles[:, :, :2])
    patch = union_all(set_precision(triangles, 1e-9))
    band = list(get_parts(patch))
    islands = [p for p in band if p.area > 1e-6]
    if len(islands) < 2:
        return pieces, dict(report, reason="single_island_use_sole")

    rotated = []
    projections = {}
    for i, piece in enumerate(pieces):
        hull = piece.copy()
        hull.vertices = piece.vertices @ rotation.T
        rotated.append(hull)
        if hull.bounds[0, 2] <= top:
            projections[i] = MultiPoint(hull.vertices[:, :2]).convex_hull
    owners = [[] for _ in pieces]
    for island in islands:
        pad = _inscribed_pad(island)
        info = {
            "area_m2": island.area,
            "pad_area_m2": pad.area,
            "owner": None,
            "split_pieces": [],
        }
        report["islands"].append(info)
        if pad.area < 1e-6:
            continue
        overlaps = {
            i: projection.intersection(pad).area
            for i, projection in projections.items()
        }
        if not any(overlaps.values()):
            return pieces, dict(report, reason="no_island_owner")
        owner = max(overlaps, key=overlaps.get)
        info["owner"] = owner
        owners[owner].append((pad, island, info))
    if sum(map(len, owners)) < 2:
        return pieces, dict(report, reason="insufficient_pads")

    result, corners = [], []
    up = np.array([0.0, 0.0, 1.0])
    for i, (hull, owned) in enumerate(zip(rotated, owners)):
        if i not in projections:
            result.append(hull)
            continue
        report["changed_hulls"].append(i)
        report["raised_vertices"] += int(np.count_nonzero(hull.vertices[:, 2] < top))
        report["max_raise_m"] = max(
            report["max_raise_m"], float(top - hull.bounds[0, 2])
        )
        if report["max_raise_m"] > report["correction_limit_m"]:
            return pieces, dict(report, reason="out of scope: large correction")
        parts = _split_islands(hull, owned, band)
        if parts is None:
            return pieces, dict(report, reason="cut_crosses_band")
        indices = list(range(len(result), len(result) + len(parts)))
        for j, part in enumerate(parts):
            clipped = _cut_hull(part, up, top)
            if owned:
                pad, _, info = owned[j]
                info.update(split_pieces=indices, output_hull=indices[j])
                xy = np.asarray(pad.exterior.coords)[:-1]
                corners.append(xy)
                clipped = _rebuild(
                    np.vstack(
                        (clipped.vertices, np.column_stack((xy, np.full(len(xy), z0))))
                    )
                )
            if not clipped.is_volume:
                return pieces, dict(report, reason="degenerate_hull")
            result.append(clipped)
    support = _polygon_margin(np.vstack(corners), rotation @ center)
    _, report = _check_support(pieces, result, report, support)
    if not report["ok"]:
        return pieces, report
    error = 0.0
    for hull in result:
        vertices = np.asarray(hull.vertices)
        hull.vertices = vertices @ rotation
        error = max(
            error,
            float(np.linalg.norm(hull.vertices @ rotation.T - vertices, axis=1).max()),
        )
    report["round_trip_error_m"] = error
    if error > 1e-9:
        return pieces, dict(report, ok=False, reason="round_trip_error")
    return result, report


def balance_support_foot(
    pieces,
    visual,
    com,
    *,
    mode="balance",
    base_thickness_m=0.005,
    sole_band_m=_BAND,
    island_clearance_m=0.0005,
    max_rest_tilt_deg=5.0,
):
    """Return ``(convex pieces, JSON-ready report)`` without mutating inputs.

    Pass a sequence of closed convex trimeshes, the visual trimesh and the
    physical COM. A hold returns the original pieces, never a partial repair.
    Callers must check ``report['ok']`` before writing any output. The report
    describes the attempted fit; hull indices follow the input order.

    For reviewed creeping objects only, pass ``mode="sole"`` with the base
    link's pieces and visual, the whole object's upright COM and the measured
    visual base thickness if below 5 mm. A filled foot gets a single support
    base merged into a single overlapping hull, or a separate 3–5 mm prism
    (last piece) for distributed feet. Recessed feet retain ordinary balancing.
    ``sole_band_m`` controls only the visual footprint slice (default 0.25 mm,
    up to 1 mm for a reviewed, slightly warped cover). It never moves the
    datum or widens the collider band. Do not recompute inertia or mass
    from the result.

    ``mode="islands"`` fits separate inscribed pads in the nearest stable
    rest frame, then rotates back. It can split an owner into multiple
    hulls. Clearance is 0.25–1 mm and the default tilt limit is 5 degrees.
    Review the resulting contacts under load before adopting this fit.
    """
    if mode not in ("balance", "sole", "islands"):
        raise ValueError("Expected mode 'balance', 'sole' or 'islands'")
    if mode in ("sole", "islands") and not 0 < sole_band_m <= 0.001:
        raise ValueError("Expected sole_band_m in (0, 0.001]")
    center = np.asarray(com, dtype=float)
    if not pieces or center.shape != (3,) or not np.isfinite(center).all():
        raise ValueError("Expected convex pieces and a finite XYZ centre of mass")
    points = np.vstack([p.vertices for p in pieces])
    if (
        not np.isfinite(points).all()
        or not np.isfinite(visual.vertices).all()
        or not len(visual.vertices)
    ):
        raise ValueError("Expected finite hull and visual coordinates")
    z0 = float(visual.vertices[:, 2].min())
    zr = None if mode == "islands" else _support_level(points, center)
    limit = max(0.003, 0.01 * float(np.ptp(visual.vertices[:, 2])))
    report = {
        "ok": False,
        "z0_m": z0,
        "zr_m": zr,
        "correction_limit_m": limit,
        "band_shift_m": 0.0,
        "raised_vertices": 0,
        "isolated_tips": 0,
        "max_raise_m": 0.0,
        "clamped_vertices": 0,
        "replaced_hulls": [],
        "changed_hulls": [],
        "polygon_xy_m": [],
        "com_margin_m": None,
        "inradius_m": None,
        "required_margin_m": None,
    }
    if mode == "islands":
        if not 0.00025 <= island_clearance_m <= 0.001:
            raise ValueError("Expected island_clearance_m in [0.00025, 0.001]")
        if not 0 <= max_rest_tilt_deg <= 90:
            raise ValueError("Expected max_rest_tilt_deg in [0, 90]")
        report.update(
            mode=mode, island_clearance_m=island_clearance_m, sole_band_m=sole_band_m
        )
        try:
            return _islands(
                pieces,
                visual,
                center,
                report,
                sole_band_m,
                island_clearance_m,
                max_rest_tilt_deg,
            )
        except QhullError:
            return pieces, dict(report, reason="degenerate_geometry")
    if zr is None:
        return pieces, dict(report, reason="no_support_level")
    shift = zr - z0 if zr > z0 + _SHIFT_THRESHOLD else 0.0
    report["band_shift_m"] = shift
    report["isolated_tips"] = int(np.count_nonzero(points[:, 2] < zr))
    report["raised_vertices"] = int(np.count_nonzero(points[:, 2] < max(z0, zr)))
    report["max_raise_m"] = max(0.0, max(zr, z0) - float(points[:, 2].min()))
    if max(report["max_raise_m"], shift) > limit:
        return pieces, dict(report, reason="out of scope: large correction")
    if mode == "sole":
        if not np.isfinite(base_thickness_m) or base_thickness_m <= 0:
            raise ValueError("Expected a positive finite visual base thickness")
        thickness = float(np.clip(base_thickness_m, 0.003, 0.005))
        report["mode"] = mode
        try:
            fit = _sole(pieces, visual, center, report, thickness, sole_band_m)
        except QhullError:
            return pieces, dict(report, reason="degenerate_geometry")
        if fit is not None:
            return fit
    # A distributed foot already has independent contact pairs. Replacing
    # each wedge by a rectangle there would open holes in the underside.
    band_count = sum(float(h.vertices[:, 2].min()) <= z0 + shift + _BAND for h in pieces)
    report["band_hulls"] = band_count
    if band_count >= 3:
        report["replacement_skipped"] = f"(b) skipped: {band_count} hulls in band"
    result = []
    try:
        for i, hull in enumerate(pieces):
            vertices = np.array(hull.vertices, dtype=float)
            z = vertices[:, 2]
            z[:] = np.maximum(z, zr)
            if shift:
                band = z <= zr + _BAND
                z[band] = z0 + (z[band] - zr)
            report["clamped_vertices"] += int(np.count_nonzero(z < z0))
            z[:] = np.maximum(z, z0)
            band = z <= z0 + _BAND
            if band_count < 3 and band.sum() > 4 and not _symmetric(vertices[band]):
                rectangle = _rectangle(vertices[band, :2])
                vertices = np.vstack(
                    (vertices[~band], np.column_stack((rectangle, np.full(4, z0))))
                )
                report["replaced_hulls"].append(i)
            if np.array_equal(vertices, hull.vertices):
                result.append(hull)
                continue
            report["changed_hulls"].append(i)
            if len(vertices) < 4:
                return pieces, dict(report, reason="degenerate_hull")
            rebuilt = _rebuild(vertices)
            if not rebuilt.is_volume:
                return pieces, dict(report, reason="degenerate_hull")
            result.append(rebuilt)
        support = _support_polygon(result, z0, center)
    except QhullError:
        return pieces, dict(report, reason="degenerate_geometry")
    return _check_support(pieces, result, report, support)
