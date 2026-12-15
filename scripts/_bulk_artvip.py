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


def _collider(mesh, link, cache):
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
    points = points @ matrix[:3, :3] + matrix[3, :3]
    if (counts == 3).all():
        faces = indices.reshape(-1, 3)
    else:
        faces = []
        for polygon in np.split(indices, np.cumsum(counts)[:-1]):
            triangles = _triangles(points[polygon])
            if not triangles:
                raise ValueError(f'Invalid collision polygon: {prim.GetPath()}')
            faces.extend(polygon[triangles])
    shape = trimesh.Trimesh(points, faces)
    shape.remove_unreferenced_vertices()
    if np.linalg.matrix_rank(shape.vertices - shape.vertices[0]) < 3:
        raise ValueError(f'planar-collider: {prim.GetPath()}')
    shape.fix_normals()
    return shape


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
        if approx in ('sdf', 'none', 'meshSimplification', 'convexDecomposition'):
            pending.append((prim, link, approx, _collider(Geom.Mesh(prim), link, cache)))
    count = 0
    for prim, link, _, shape in pending:
        for hull in _pieces(shape):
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
    return {str(p.GetPath()): approx for p, _, approx, _ in pending}, count
