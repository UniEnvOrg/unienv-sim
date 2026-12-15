"""ArtVIP-only wrapper edits for portable materials and dynamic collision."""
import numpy as np
from pxr import UsdGeom as Geom, UsdPhysics as Physics, UsdShade, Vt

from unienv_sim.assets.importers.usd import _triangles


def block_mdl(stage):
    """A preview on another material is not a fallback for this one."""
    blocked = []
    for prim in stage.Traverse():
        if not prim.IsA(UsdShade.Material):
            continue
        material = UsdShade.Material(prim)
        outputs = [out.GetAttr() for out in material.GetOutputs()
                   if out.GetBaseName().startswith('mdl:') and out.GetAttr().GetConnections()]
        if not outputs:
            continue
        shader, _, _ = material.ComputeSurfaceSource()
        if not shader or shader.GetIdAttr().Get() != 'UsdPreviewSurface':
            raise ValueError(f'mdl-only: {prim.GetPath()}')
        for attr in outputs:
            # An explicit empty list, not ClearConnections (which reveals the sublayer).
            attr.SetConnections([])
            blocked.append(str(attr.GetPath()))
    return blocked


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


def _slab(points, faces, origin, basis, metric):
    """Extrude the union, not individual triangles (shared edges are internal)."""
    import shapely
    import trimesh

    uv = points[:, :2]
    faces = np.asarray(faces)
    triangles = shapely.polygons(uv[faces])
    valid = shapely.area(triangles) > 0
    area = shapely.union_all(triangles[valid], grid_size=1e-10)
    if area.is_empty or not area.area:
        raise ValueError('degenerate collider: no projected area')
    outline = area.convex_hull
    convex = outline.area <= 1.01 * area.area
    if convex:
        # Hull and extrusion commute here. Taking the hull first avoids
        # non-manifold side walls along microscopic seams in the source.
        area = shapely.MultiPoint(uv[np.unique(faces[valid])]).convex_hull
    pieces = []
    for polygon in shapely.get_parts(area):
        if not polygon.area:
            continue
        vertices, tris = trimesh.creation.triangulate_polygon(polygon, engine='manifold')
        slab = trimesh.creation.extrude_triangulation(vertices, tris, height=.002)
        slab.apply_translation([0., 0., -.001])
        pieces.append(slab)
    slab = trimesh.util.concatenate(pieces)
    if not slab.is_volume:
        raise ValueError('Invalid planar collider slab')
    # Return to USD link coordinates only after constructing the 2 mm solid.
    transform = np.eye(4)
    transform[:3, :3] = np.linalg.solve(metric.T, basis.T)
    transform[:3, 3] = origin
    slab.apply_transform(transform)
    return slab, convex


def _collider(mesh, link, cache, approx):
    """Convert the collision mesh, including any intervening Xforms, to link space."""
    import trimesh
    prim = mesh.GetPrim()
    matrix = np.asarray(cache.GetLocalToWorldTransform(prim) * cache.GetLocalToWorldTransform(link).GetInverse())
    points = np.asarray(mesh.GetPointsAttr().Get(), dtype=float)
    counts = np.asarray(mesh.GetFaceVertexCountsAttr().Get())
    indices = np.asarray(mesh.GetFaceVertexIndicesAttr().Get())
    if (points.ndim != 2 or points.shape[1] != 3 or not np.isfinite(points).all()
            or counts.ndim != 1 or indices.ndim != 1 or not counts.size or not indices.size or
            counts.sum() != indices.size or min(counts) < 3 or min(indices) < 0 or max(indices) >= len(points)
            or mesh.GetHoleIndicesAttr().Get()):
        raise ValueError(f'Invalid collision topology: {prim.GetPath()}')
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
        return trimesh.points.PointCloud(points[used]), False, True, True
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
        shape, convex = _slab(projected, faces, origin, basis, metric)
        return shape, True, convex, reflected
    shape = trimesh.Trimesh(points, faces)
    shape.remove_unreferenced_vertices()
    shape.fix_normals()
    return shape, False, reflected and shape.is_convex, reflected


def _pieces(shape):
    import coacd
    import trimesh
    # Same quality/seed as the ABO baseline; cap each source mesh at 32 parts.
    parts = coacd.run_coacd(
        coacd.Mesh(np.ascontiguousarray(shape.vertices), np.ascontiguousarray(shape.faces)),
        threshold=.055, max_convex_hull=32, preprocess_mode='off' if shape.is_volume else 'auto',
        preprocess_resolution=50, resolution=2200, mcts_nodes=12, mcts_iterations=50,
        mcts_max_depth=3, decimate=True, max_ch_vertex=48, seed=42)
    if not 1 <= len(parts) <= 32:
        raise ValueError(f'Invalid CoACD piece count: {len(parts)}')
    for vertices, faces in parts:
        hull = trimesh.Trimesh(vertices, faces)
        hull.fix_normals()
        if not hull.is_volume:
            raise ValueError('Non-solid CoACD piece')
        yield hull


def replace_colliders(stage):
    cache = Geom.XformCache()
    pending = []
    for prim in stage.Traverse():
        if not (prim.IsA(Geom.Mesh) and prim.HasAPI(Physics.CollisionAPI)
                and Physics.CollisionAPI(prim).GetCollisionEnabledAttr().Get()):
            continue
        link = prim
        while link and not link.HasAPI(Physics.RigidBodyAPI):
            link = link.GetParent()
        if not link:
            continue
        body = Physics.RigidBodyAPI(link)
        if not body.GetRigidBodyEnabledAttr().Get() or body.GetKinematicEnabledAttr().Get():
            continue
        approx = prim.GetAttribute('physics:approximation').Get() or 'none'
        result = _collider(Geom.Mesh(prim), link, cache, approx)
        if result is not None:
            pending.append((prim, link, approx, *result))
    count = 0
    replaced, slabs, baked = {}, {}, {}
    for prim, link, approx, shape, planar, convex, reflected in pending:
        start = count
        hulls = [shape.convex_hull] if convex else _pieces(shape)
        for hull in hulls:
            path = link.GetPath().AppendChild(f'UniEnvConvex_{count:04d}')
            if stage.GetPrimAtPath(path):
                raise ValueError(f'Collision piece name already in use: {path}')
            piece = Geom.Mesh.Define(stage, path)
            piece.CreatePurposeAttr(Geom.Tokens.guide)
            piece.CreateSubdivisionSchemeAttr(Geom.Tokens.none)
            piece.CreatePointsAttr(Vt.Vec3fArray.FromNumpy(np.asarray(hull.vertices, dtype=np.float32)))
            piece.CreateFaceVertexCountsAttr([3] * len(hull.faces))
            piece.CreateFaceVertexIndicesAttr(hull.faces.ravel().tolist())
            Physics.CollisionAPI.Apply(piece.GetPrim()).CreateCollisionEnabledAttr(True)
            Physics.MeshCollisionAPI.Apply(piece.GetPrim()).CreateApproximationAttr('convexHull')
            count += 1
        Physics.CollisionAPI(prim).CreateCollisionEnabledAttr(False)
        path = str(prim.GetPath())
        replaced[path] = approx
        if planar:
            slabs[path] = count - start
        if reflected:
            baked[path] = convex and not planar
    return replaced, count, slabs, baked
