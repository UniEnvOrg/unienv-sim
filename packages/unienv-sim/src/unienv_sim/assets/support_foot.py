"""Balance the contact patch of an upright free object's *authored* convex pieces.

Build-time tooling for mesh recipes, never an import- or simulation-time repair.
All inputs must share the same Z-up, metre frame. Requires the mesh extra.
"""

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


def balance_support_foot(
    pieces, visual, com, *, mode="balance", base_thickness_m=0.005, sole_band_m=_BAND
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
    """
    if mode not in ("balance", "sole"):
        raise ValueError("Expected mode 'balance' or 'sole'")
    if mode == "sole" and not 0 < sole_band_m <= 0.001:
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
    zr = _support_level(points, center)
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
