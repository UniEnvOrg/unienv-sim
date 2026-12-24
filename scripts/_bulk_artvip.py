"""Bulk USD wrapper edits for portable materials and dynamic collision."""
from collections import defaultdict
from functools import partial
import time

import numpy as np
from pxr import UsdGeom as Geom, UsdPhysics as Physics, Vt

from unienv_sim.assets.importers.usd import _triangles

import _bulk_coacd as isolated


def reflected_sites(stage):
    """Report reflections, including inherited signs, without editing the stage."""
    cache = Geom.XformCache()
    local = composed = 0
    bodies = []
    for prim in stage.Traverse():
        if not prim.IsA(Geom.Xformable):
            continue
        if Geom.Xformable(prim).GetLocalTransformation().GetDeterminant3() < 0:
            local += 1
        if cache.GetLocalToWorldTransform(prim).GetDeterminant3() < 0:
            composed += 1
            if prim.HasAPI(Physics.RigidBodyAPI):
                bodies.append(str(prim.GetPath()))
    return dict(local=local, composed=composed, bodies=bodies)


def _clean_part(polygon, stats):
    import shapely
    threshold = 1e-8  # square metres (0.01 mm²)
    if polygon.area < threshold:
        stats['slab_dropped_parts'] += 1
        stats['slab_dropped_area_m2'] += polygon.area
        return None
    holes = []
    for ring in polygon.interiors:
        area = shapely.Polygon(ring).area
        if area < threshold:
            stats['slab_filled_holes'] += 1
            stats['slab_filled_area_m2'] += area
        else:
            holes.append(ring)
    return shapely.Polygon(polygon.exterior, holes)


def _extrude(polygon):
    import trimesh
    convex = not polygon.interiors and polygon.convex_hull.area <= 1.01 * polygon.area
    if convex:
        polygon = polygon.convex_hull
    vertices, tris = trimesh.creation.triangulate_polygon(polygon, engine='manifold')
    slab = trimesh.creation.extrude_triangulation(vertices, tris, height=.002)
    slab.apply_translation([0., 0., -.001])
    return slab, convex


def _slab_parts(polygon, stats):
    """One retry for valid polygons with non-manifold ring contact."""
    import shapely
    slab, convex = _extrude(polygon)
    if slab.is_volume:
        return [(slab, convex)]
    # An interior ring can meet the exterior or another hole at a
    # vertex. A direct extrusion then has four walls sharing an edge.
    inset = polygon.buffer(-1e-6, join_style='mitre')
    if inset.is_empty:
        raise ValueError('Invalid planar collider slab')
    parts = [_extrude(part) for part in shapely.get_parts(inset)]
    if not all(mesh.is_volume for mesh, _ in parts):
        raise ValueError('Invalid planar collider slab')
    stats.setdefault('slab_notes', []).append('separated touching rings (1 µm)')
    return parts


def _slab(points, faces, origin, basis, metric, stats):
    """Extrude each connected polygon separately, retaining substantive holes."""
    import shapely
    triangles = shapely.polygons(points[:, :2][np.asarray(faces)])
    valid = shapely.area(triangles) > 0
    area = shapely.union_all(triangles[valid], grid_size=1e-6)
    transform = np.eye(4)
    transform[:3, :3] = np.linalg.solve(metric.T, basis.T)
    transform[:3, 3] = origin
    stats.update(slab_union_grid_m=1e-6, slab_simplify_tolerance_m=1e-5)
    stats.setdefault('slab_dropped_parts', 0)
    stats.setdefault('slab_dropped_area_m2', 0.)
    stats.setdefault('slab_filled_holes', 0)
    stats.setdefault('slab_filled_area_m2', 0.)
    pieces = []
    for part in shapely.get_parts(area):
        simplified = part.simplify(1e-5, preserve_topology=True)
        for polygon in shapely.get_parts(shapely.make_valid(simplified)):
            if not polygon.area:
                continue
            polygon = _clean_part(polygon, stats)
            if polygon is not None:
                for slab, convex in _slab_parts(polygon, stats):
                    # Never weld two solids meeting at a point or edge.
                    slab.apply_transform(transform)
                    pieces.append((slab, convex))
    if not pieces:
        raise ValueError('degenerate collider: no projected area')
    return pieces


def collision_topology(mesh):
    prim = mesh.GetPrim()
    points = np.asarray(mesh.GetPointsAttr().Get(), dtype=float)
    counts = np.asarray(mesh.GetFaceVertexCountsAttr().Get())
    indices = np.asarray(mesh.GetFaceVertexIndicesAttr().Get())
    if (points.ndim != 2 or points.shape[1] != 3 or not np.isfinite(points).all()
            or counts.ndim != 1 or indices.ndim != 1 or not counts.size or not indices.size or
            counts.sum() != indices.size or min(counts) < 3 or min(indices) < 0 or max(indices) >= len(points)
            or mesh.GetHoleIndicesAttr().Get()):
        raise ValueError(f'Invalid collision topology: {prim.GetPath()}')
    return points, counts, indices


def _collider(mesh, link, cache, approx, stats):
    """Convert the collision mesh, including any intervening Xforms, to link space."""
    import trimesh
    prim = mesh.GetPrim()
    matrix = np.asarray(cache.GetLocalToWorldTransform(prim) * cache.GetLocalToWorldTransform(link).GetInverse())
    points, counts, indices = collision_topology(mesh)
    # A single negative axis is factored into three negative meshScale
    # entries by UsdPhysics. Bake the full mesh-to-body map into vertices;
    # Newton then imports a collider with identity local scale.
    reflected = np.linalg.det(matrix[:3, :3]) < 0
    points = points @ matrix[:3, :3] + matrix[3, :3]
    # Measure relative to the link, in metres. Include any inherited scale
    # (even a reflected, nonuniform one) when testing and extruding the plane.
    metric = np.asarray(cache.GetLocalToWorldTransform(link))[:3, :3] * Geom.GetStageMetersPerUnit(prim.GetStage())
    used = np.unique(indices)
    origin = points[used].mean(axis=0)
    relative = (points - origin) @ metric
    _, _, basis = np.linalg.svd(relative[used], full_matrices=False)
    if len(basis) < 3:
        raise ValueError(f'degenerate collider: {prim.GetPath()}')
    projected = relative @ basis.T
    planar = np.max(np.abs(projected[used, 2])) <= 1e-6
    if planar:
        if np.max(np.abs(projected[used, 1])) <= 1e-6:
            raise ValueError(f'degenerate collider: {prim.GetPath()}')
        projected[:, 2] = 0.
    elif reflected and approx == 'convexHull':
        # Affine maps commute with the hull operation. No simplification.
        return [(trimesh.points.PointCloud(points[used]), True)], False, True
    elif not reflected and approx not in ('sdf', 'none', 'meshSimplification', 'convexDecomposition'):
        return None
    if (counts == 3).all():
        faces = indices.reshape(-1, 3)
    else:
        faces = []
        for polygon in np.split(indices, np.cumsum(counts)[:-1]):
            triangles = _triangles((projected if planar else points)[polygon])
            if not triangles:
                raise ValueError(f'Invalid collision polygon: {prim.GetPath()}')
            faces.extend(polygon[triangles])
    if planar:
        return _slab(projected, faces, origin, basis, metric, stats), True, reflected
    shape = trimesh.Trimesh(points, faces)
    shape.remove_unreferenced_vertices()
    shape.fix_normals()
    return [(shape, reflected and shape.is_convex)], False, reflected


def _a2_hulls(shape, stats, *, run=None):
    """Use a single hull for a closed solid with at most 10% extra volume."""
    # _collider has already repaired winding. Open shells don't have a
    # meaningful signed volume, even when it happens to match the hull.
    if shape.is_volume:
        hull = shape.convex_hull
        if hull.is_volume and hull.volume <= 1.10 * shape.volume:
            stats['convex_shortcuts'] = stats.get('convex_shortcuts', 0) + 1
            return [hull]
    return _pieces(shape, stats, run=run)


class _InvalidDecomposition(ValueError):
    """A completed CoACD call violated the per-mesh count or volume check."""


def _pieces(shape, stats=None, *, seed=42, run=None):
    from unienv_sim.assets._intake_coacd import decompose
    import trimesh
    from unienv_sim.assets.collider_fit import reduce_pieces
    # Cache the raw cuts, not CoACD’s vertex-limited approximation.
    options = dict(
        threshold=.055, max_convex_hull=32, preprocess_mode='off' if shape.is_volume else 'auto',
        preprocess_resolution=50, resolution=2200, mcts_nodes=12, mcts_iterations=50,
        mcts_max_depth=3, decimate=False, seed=seed)
    parts = decompose(shape.vertices, shape.faces, options, stats, run=run)
    if not 1 <= len(parts) <= 32:
        raise _InvalidDecomposition(f'Invalid CoACD piece count: {len(parts)}')
    for vertices, faces in parts:
        hull = trimesh.Trimesh(vertices, faces)
        hull.fix_normals()
        if not hull.is_volume:
            raise _InvalidDecomposition('Non-solid CoACD piece')
    for points in reduce_pieces([v for v, _ in parts]):
        yield trimesh.points.PointCloud(points).convex_hull


def _author_points(piece, points, compensation):
    # UsdPhysics decomposes a reflected world transform as three negative
    # meshScale values, which Newton refuses. Cancel the sign twice, in
    # the innermost frame, without changing world vertices or face order.
    points = np.asarray(points, dtype=np.float32)
    if compensation is not None:
        piece.AddScaleOp().Set((-1., -1., -1.))
        points = -points
        compensation.setdefault('collider_reflection_compensated', []).append(str(piece.GetPath())[1:])
    piece.CreatePointsAttr(Vt.Vec3fArray.FromNumpy(points))


def _copy_reflected_hull(prim, stats):
    """Preserve the source as a visual; give physics an exact guide sibling."""
    from pxr import UsdShade
    mesh = Geom.Mesh(prim)
    path = prim.GetPath().ReplaceName('UniEnvCompensated_' + prim.GetName())
    stage = prim.GetStage()
    if stage.GetPrimAtPath(path):
        raise ValueError(f'Collision piece name already in use: {path}')
    piece = Geom.Mesh.Define(stage, path)
    piece.CreatePurposeAttr(Geom.Tokens.guide)
    piece.CreateSubdivisionSchemeAttr(Geom.Tokens.none)
    if mesh.GetOrderedXformOps():
        piece.AddTransformOp().Set(mesh.GetLocalTransformation())
    piece.SetResetXformStack(mesh.GetResetXformStack())
    _author_points(piece, mesh.GetPointsAttr().Get(), stats)
    piece.CreateFaceVertexCountsAttr(mesh.GetFaceVertexCountsAttr().Get())
    piece.CreateFaceVertexIndicesAttr(mesh.GetFaceVertexIndicesAttr().Get())
    piece.CreateOrientationAttr(mesh.GetOrientationAttr().Get())
    Physics.CollisionAPI.Apply(piece.GetPrim()).CreateCollisionEnabledAttr(True)
    Physics.MeshCollisionAPI.Apply(piece.GetPrim()).CreateApproximationAttr('convexHull')
    material, _ = UsdShade.MaterialBindingAPI(prim).ComputeBoundMaterial('physics')
    if material:
        UsdShade.MaterialBindingAPI.Apply(piece.GetPrim()).Bind(material, materialPurpose='physics')
    Physics.CollisionAPI(prim).CreateCollisionEnabledAttr(False)
    stats.setdefault('compensated_source_colliders', []).append(str(prim.GetPath())[1:])


def author_hull(stage, link, index, hull, *, compensation=None):
    path = link.GetPath().AppendChild(f'UniEnvConvex_{index:04d}')
    if stage.GetPrimAtPath(path):
        raise ValueError(f'Collision piece name already in use: {path}')
    piece = Geom.Mesh.Define(stage, path)
    piece.CreatePurposeAttr(Geom.Tokens.guide)
    piece.CreateSubdivisionSchemeAttr(Geom.Tokens.none)
    _author_points(piece, hull.vertices, compensation)
    piece.CreateFaceVertexCountsAttr([3] * len(hull.faces))
    piece.CreateFaceVertexIndicesAttr(hull.faces.ravel().tolist())
    Physics.CollisionAPI.Apply(piece.GetPrim()).CreateCollisionEnabledAttr(True)
    Physics.MeshCollisionAPI.Apply(piece.GetPrim()).CreateApproximationAttr('convexHull')


def _mesh_data(prim, cache):
    mesh = Geom.Mesh(prim)
    matrix = np.asarray(cache.GetLocalToWorldTransform(prim))
    points, counts, indices = collision_topology(mesh)
    world = points @ matrix[:3, :3] + matrix[3, :3]
    return world * Geom.GetStageMetersPerUnit(prim.GetStage()), counts, indices


def _projected_area(data, origin, basis, band):
    """Project the part of an authored collision surface inside the decal band."""
    import shapely
    import trimesh
    vertices, counts, indices = data
    points = (vertices - origin) @ basis.T
    if (counts == 3).all():
        faces = indices.reshape(-1, 3)
    else:
        faces = []
        for polygon in np.split(indices, np.cumsum(counts)[:-1]):
            triangles = _triangles(points[polygon])
            if not triangles:
                raise ValueError('Invalid collision polygon')
            faces.extend(polygon[triangles])
    if band:
        surface = trimesh.Trimesh(points, faces, process=False)
        for sign in (-1, 1):
            surface = surface.slice_plane([0, 0, sign * band], [0, 0, -sign])
            if not len(surface.faces):
                return shapely.Polygon()
        points, faces = surface.vertices, surface.faces
    polygons = shapely.polygons(points[:, :2][np.asarray(faces)])
    return shapely.union_all(polygons[shapely.area(polygons) > 0], grid_size=1e-6)


def unbacked_slabs(prims, stats, cache):
    """Disable only planar patches covered by one solid on this body."""
    active = {p: _mesh_data(p, cache) for p in prims
              if p.IsA(Geom.Mesh) and p.HasAPI(Physics.CollisionAPI)
              and Physics.CollisionAPI(p).GetCollisionEnabledAttr().Get()}
    planar = {}
    for prim, (points, _, indices) in active.items():
        used = points[np.unique(indices)]
        center = used.mean(0)
        shifted = used - center
        basis = np.linalg.svd(shifted, full_matrices=False)[2]
        if len(basis) == 3 and np.max(np.abs(shifted @ basis[2])) <= 1e-6:
            planar[prim] = center, basis
    slabs = set()
    for prim, (center, basis) in planar.items():
        patch = _projected_area(active[prim], center, basis, 0.)
        for other, data in active.items():
            if other in planar:
                continue  # A backing must itself remain solid.
            backing = _projected_area(data, center, basis, .002)
            if not patch.is_empty and backing.buffer(1e-6).covers(patch):
                Physics.CollisionAPI(prim).CreateCollisionEnabledAttr(False)
                stats.setdefault('backed_planar_colliders', []).append(
                    f'{str(prim.GetPath())[1:]} backed by {str(other.GetPath())[1:]}')
                break
        else:
            slabs.add(prim)
    return slabs


def _budget_hull(shape):
    """Inscribed approximation preserving extrema; grow toward the worst missed plane."""
    import trimesh
    from scipy.spatial import ConvexHull
    hull = shape.convex_hull
    if len(hull.vertices) > 48:
        vertices = np.asarray(hull.vertices)
        chosen = np.unique([vertices.argmin(0), vertices.argmax(0)]).tolist()
        # Ties at the six extrema can leave a coplanar seed.
        delta = vertices - vertices[chosen[0]]
        while np.linalg.matrix_rank(delta[chosen]) < 3:
            span = delta[chosen]
            residual = delta - delta @ np.linalg.pinv(span) @ span
            chosen.append(np.linalg.norm(residual, axis=1).argmax())
        while len(chosen) < 48:
            planes = ConvexHull(vertices[chosen]).equations
            gap = (vertices @ planes[:, :3].T + planes[:, 3]).max(axis=1)
            gap[chosen] = -np.inf
            chosen.append(gap.argmax())
        hull = trimesh.points.PointCloud(vertices[chosen]).convex_hull
    if not hull.is_volume:
        raise ValueError('Non-solid budget hull')
    return hull


def _budget(link, active, parts, stats, cache):
    """Count *all* shapes on a body, including colliders passed through unchanged."""
    total = len(active) - len({prim for prim, *_ in parts}) + sum(len(row[-1]) for row in parts)
    if total <= 256:
        return
    if any(planar for _, _, planar, _ in parts):
        unbacked_slabs(active, stats, cache)
    linear = np.asarray(cache.GetLocalToWorldTransform(link))[:3, :3]
    scale = np.linalg.norm(linear, axis=1) * Geom.GetStageMetersPerUnit(link.GetStage())
    candidates = []
    dropped = 0
    for prim, shape, planar, hulls in parts:
        if not Physics.CollisionAPI(prim).GetCollisionEnabledAttr().Get():
            total -= len(hulls)
            hulls.clear()
            continue
        extent = (np.ptp(shape.vertices, axis=0) * scale).max()
        if planar and extent < .020:
            total -= len(hulls)
            hulls.clear()
            dropped += 1
        elif not planar and len(hulls) > 1:
            candidates.append((extent, prim, shape, hulls))
    notes = []
    if dropped:
        notes.append(f'{dropped} planar slab components under 20 mm on {link.GetName()} dropped '
                     'to meet the per-link budget')
    simplified = 0
    largest = 0.
    for extent, prim, shape, hulls in sorted(candidates, key=lambda row: row[0]):
        if total <= 240:
            break
        total -= len(hulls) - 1
        hulls[:] = [_budget_hull(shape)]
        stats.setdefault('budget_hulls', []).append(str(prim.GetPath())[1:])
        simplified += 1
        largest = extent
    if simplified:
        notes.append(f'{simplified} small collider meshes on {link.GetName()} simplified to single hulls '
                     f'to meet the per-link budget (largest simplified: {largest * 1000:.1f} mm)')
    if notes:
        stats.setdefault('budget_notes', []).extend(notes)
    if not 0 < total <= 240:
        raise ValueError(f'Cannot meet per-link collider budget on {link.GetPath()}: {total} pieces')


def _fit_part(prim, shape, planar, stats, retry_coacd):
    fit = _pieces if planar else _a2_hulls
    if not retry_coacd:  # Warehouse keeps its existing, in-process path.
        return list(fit(shape, stats))

    path = str(prim.GetPath())[1:]
    reason = 'failed'
    try:
        try:
            return list(fit(shape, stats, run=isolated.run))
        except _InvalidDecomposition:
            # Discard the entire invalid result. Preserve the seed retry for
            # completed calls; a native crash must not repeat that same input.
            return list(_pieces(shape, stats, seed=43, run=isolated.run))
    except _InvalidDecomposition:
        pass
    except isolated.PartFailure as first:
        import trimesh
        # Decimation itself uses native code. Isolate it too, sharing the
        # retry's time budget and caching only under the reduced mesh's key.
        deadline = time.monotonic() + isolated.PART_SECONDS
        reduced = None
        try:
            (v, f), = isolated.run(shape.vertices, shape.faces, None, deadline=deadline)
            reduced = trimesh.Trimesh(v, f, process=False)
            stats.setdefault('budget_notes', []).append(
                f'CoACD {first} on {path}; retried on a {len(f)}-face decimated copy')
            return list(_pieces(reduced, stats, seed=43, run=partial(isolated.run, deadline=deadline)))
        except isolated.PartFailure as second:
            reason = str(second) if reduced is not None else f'{first} (decimator: {second})'
        except _InvalidDecomposition:
            pass

    hull = _budget_hull(shape)  # always use the original part, never the decimated copy
    if not planar:  # Slab pieces already have their own subtotal in collision_basis.
        stats.setdefault('budget_hulls', []).append(path)
    stats.setdefault('budget_notes', []).append(
        f'CoACD {reason} on {path}; replaced by a single convex hull')
    return [hull]


def replace_colliders(stage, *, stats=None, static_slabs=(), static_frame=None, retry_coacd=False,
                      compensate_reflections=True):
    if stats is None:
        stats = {}
    cache = Geom.XformCache()
    pending = []
    copies = []
    active = defaultdict(list)
    by_link = defaultdict(list)
    for prim in stage.Traverse():
        if not (prim.HasAPI(Physics.CollisionAPI) and Physics.CollisionAPI(prim).GetCollisionEnabledAttr().Get()):
            continue
        link = prim
        while link and not link.HasAPI(Physics.RigidBodyAPI):
            link = link.GetParent()
        static = not link
        if static:
            if not static_frame and prim not in static_slabs:
                continue
            link = static_frame or stage.GetDefaultPrim()
        else:
            body = Physics.RigidBodyAPI(link)
            if not body.GetRigidBodyEnabledAttr().Get() or body.GetKinematicEnabledAttr().Get():
                continue
        active[link].append(prim)
        if not prim.IsA(Geom.Mesh) or (static and prim not in static_slabs):
            continue
        approx = prim.GetAttribute('physics:approximation').Get() or 'none'
        result = _collider(Geom.Mesh(prim), link, cache, approx, stats)
        if result is None:
            if (compensate_reflections and approx == 'convexHull'
                    and cache.GetLocalToWorldTransform(prim).GetDeterminant3() < 0):
                copies.append(prim)
        else:
            parts, planar, reflected = result
            groups = []
            for shape, convex in parts:
                hulls = [shape.convex_hull] if convex else _fit_part(prim, shape, planar, stats, retry_coacd)
                groups.append(hulls)
                by_link[link].append((prim, shape, planar, hulls))
            pending.append((prim, link, approx, groups, planar, reflected, parts[0][1]))
    for link, prims in active.items():
        _budget(link, prims, by_link[link], stats, cache)
    count = 0
    replaced, slabs, baked = {}, {}, {}
    for prim, link, approx, groups, planar, reflected, convex in pending:
        start = count
        mirrored = compensate_reflections and cache.GetLocalToWorldTransform(link).GetDeterminant3() < 0
        for hulls in groups:
            for hull in hulls:
                author_hull(stage, link, count, hull, compensation=stats if mirrored else None)
                count += 1
        Physics.CollisionAPI(prim).CreateCollisionEnabledAttr(False)
        path = str(prim.GetPath())
        replaced[path] = approx
        if planar:
            slabs[path] = count - start
        if reflected:
            baked[path] = not planar and convex
    # One for one: retain budget accounting and existing piece numbering.
    for prim in copies:
        _copy_reflected_hull(prim, stats)
        replaced[str(prim.GetPath())] = 'convexHull'
        count += 1
    return replaced, count, slabs, baked
