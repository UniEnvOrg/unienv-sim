"""Opt-in, inscribed hull reduction for the OvPhysX GPU cooking budget.

This is a build tool, not a cook verifier. Check candidate geometry against an
independent GPU cook before shipping it. Requires unienv-sim[mesh] and the
importer for the source format. Work only on private, unpacked recipes.
"""

from dataclasses import dataclass, replace
import hashlib
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from typing import Mapping

import numpy as np

try:
    import tomllib
except ImportError:
    import tomli as tomllib

try:
    from scipy.spatial import ConvexHull, QhullError
    from trimesh.triangles import closest_point
except ImportError as exc:
    raise ImportError('Hull reduction requires unienv-sim[mesh]') from exc

from ._kinematics import matrix
from ._resources import resolve
from ._usd_preimport import prepare_usd_import
from .asset import Asset
from .exporters._mesh import collision_mesh
from .ir import AssetIR, Mesh, Pose, TriangleMesh, Vec3

_LIMIT = 64
_PLANAR = 1e-6


@dataclass(frozen=True)
class Hold:
    reason: str


@dataclass(frozen=True)
class Reduced:
    points: tuple[Vec3, ...]
    hausdorff_m: float
    source_mesh_digest: str
    changed: bool
    method: str = 'greedy'


def _planes(hull):
    """Count adjacent facets sharing a plane to 1 µm, not triangles.

    Compare every added triangle to the original seed plane. Pairwise
    chaining alone could merge a whole finely tessellated curved surface.
    """
    tris = hull.points[hull.simplices]
    normals, offsets = hull.equations[:, :3], hull.equations[:, 3]
    seen = set()
    count = 0
    for seed, normal in enumerate(normals):
        if seed in seen:
            continue
        count += 1
        seen.add(seed)
        pending = [seed]
        while pending:
            for i in hull.neighbors[pending.pop()]:
                if i in seen or normals[i] @ normal <= 0:
                    continue
                if (np.abs(tris[i] @ normal + offsets[seed]).max() <= _PLANAR
                        and np.abs(tris[seed] @ normals[i] + offsets[i]).max() <= _PLANAR):
                    seen.add(i)
                    pending.append(i)
    return count


def _fits(hull):
    return len(hull.vertices) <= _LIMIT and (len(hull.simplices) <= _LIMIT or _planes(hull) <= _LIMIT)


def _distances(points, hull):
    # All queried points are extreme points of the original hull, so no
    # unselected one can lie inside the subset. Distance to the closed
    # hull is distance to its triangular surface (including edges/corners).
    # Work in millimetres to avoid absolute near-edge tolerances at metre scale.
    tris = hull.points[hull.simplices] * 1000
    result = np.empty(len(points))
    for start in range(0, len(points), 256):
        batch = points[start:start + 256]
        sample = np.repeat(batch * 1000, len(tris), axis=0)
        nearest = closest_point(np.tile(tris, (len(batch), 1, 1)), sample)
        distances = np.linalg.norm(sample - nearest, axis=1).reshape(len(batch), -1)
        result[start:start + len(batch)] = distances.min(axis=1) / 1000
    return result


def _digest(source):
    return 'sha256:' + hashlib.sha256(np.asarray(source, dtype='<f8').tobytes()).hexdigest()


def _result(source, points, error, changed, method='greedy'):
    diagonal = np.linalg.norm(np.ptp(source, axis=0))
    if error > min(.001, max(.0005, .01 * diagonal)):
        return Hold('reduction too coarse')
    return Reduced(tuple(map(tuple, points.tolist())), float(error), _digest(source), changed, method)


def reduce(hull_points) -> Reduced | Hold:
    """Reduce a convex point set in metres, preserving its axis extrema.

    The one-sided Hausdorff distance is the maximum over original vertices:
    distance to the new convex set is convex. A compliant input is a no-op.
    """
    source = np.asarray(hull_points, dtype=float)
    if source.ndim != 2 or source.shape[1] != 3 or not np.isfinite(source).all():
        raise ValueError('Expected finite Nx3 hull points')
    if len(source) < 4:
        return Hold('degenerate hull')
    try:
        exact = ConvexHull(source)
    except QhullError:
        return Hold('degenerate hull')
    if _fits(exact):
        return _result(source, source, 0., False)
    points = source[exact.vertices]
    _, _, axes = np.linalg.svd(points - points.mean(axis=0), full_matrices=False)
    projections = np.column_stack((points, points @ axes.T))
    ids = np.unique([projections.argmin(axis=0), projections.argmax(axis=0)])
    chosen = np.zeros(len(points), dtype=bool)
    chosen[ids] = True
    # Pathological ties in the extrema can leave a coplanar seed.
    for _ in range(3):
        if np.linalg.matrix_rank(points[chosen] - points[ids[0]]) == 3:
            break
        span = points[chosen] - points[ids[0]]
        delta = points - points[ids[0]]
        residual = delta - delta @ np.linalg.pinv(span) @ span
        chosen[np.argmax(np.linalg.norm(residual, axis=1))] = True
    else:
        return Hold('degenerate seed')
    current = ConvexHull(points[chosen])
    while not chosen.all():
        subset = points[chosen]
        distances = _distances(points[~chosen], current)
        farthest = distances.argmax()
        chosen[np.flatnonzero(~chosen)[farthest]] = True
        current = ConvexHull(points[chosen])
        if not _fits(current):
            return _result(source, subset, distances[farthest], True)
    return _result(source, points, 0., True)


def promote(hull_points, subset) -> Reduced | Hold:
    """Validate a cook-selected subset against the *original* hull in metres.

    This does not perform or certify a GPU cook. Never snap or move points,
    and do not accumulate error budgets by reducing an intermediate result.
    """
    source = np.asarray(hull_points, dtype=float)
    points = np.asarray(subset, dtype=float)
    if any(x.ndim != 2 or x.shape[1] != 3 or not np.isfinite(x).all() for x in (source, points)):
        raise ValueError('Expected finite Nx3 hull points')
    if min(len(source), len(points)) < 4:
        return Hold('degenerate hull')
    try:
        vertices = source[ConvexHull(source).vertices]
        hull = ConvexHull(points)
    except QhullError:
        return Hold('degenerate hull')
    if len(hull.vertices) != len(points) or not set(map(tuple, points)) <= set(map(tuple, vertices)):
        raise ValueError('Promotion must be an exact vertex subset')
    if not _fits(hull):
        return Hold('over budget')
    error = _distances(vertices, hull).max()
    return _result(source, points, error, True, 'cook-promoted')


def _meshes(ir):
    out = SimpleNamespace(ir=ir, fail=lambda code, message, **kw: ValueError(f'{code}: {message}'))
    result = {}
    for link in ir.links:
        for geom in link.collisions:
            if not isinstance(geom.geometry, (Mesh, TriangleMesh)):
                continue
            if geom.name in result:
                raise ValueError(f'Ambiguous collision mesh: {geom.name}')
            result[geom.name] = collision_mesh(out, geom.geometry).vertices
    return result


def reduce_colliders(ir: AssetIR) -> dict[str, Reduced | Hold]:
    """Map collision names to reductions, including holds and unchanged pieces."""
    return {name: reduce(points) for name, points in _meshes(ir).items()}


def _faces(points):
    hull = ConvexHull(points)
    faces = hull.simplices.copy()
    a, b, c = np.asarray(points)[faces].transpose(1, 0, 2)
    flip = np.sum(np.cross(b - a, c - a) * hull.equations[:, :3], axis=1) < 0
    faces[flip] = faces[flip, ::-1]
    return faces


def _layer(path, mapping):
    prepare_usd_import()
    from pxr import Sdf, Usd, UsdGeom, UsdPhysics

    layer = Sdf.Layer.CreateAnonymous('collision.usda')
    layer.ImportFromString(path.read_text())
    stage = Usd.Stage.Open(layer)
    for name, reduced in mapping.items():
        prim, = (p for p in stage.Traverse() if p.GetName() == name and p.IsA(UsdGeom.Mesh))
        if not prim.HasAPI(UsdPhysics.CollisionAPI) or prim.GetAttribute('physics:approximation').Get() != 'convexHull':
            raise ValueError(f'Not a convex collision mesh: {name}')
        mesh = UsdGeom.Mesh(prim)
        if mesh.GetOrientationAttr().Get() != 'rightHanded' or mesh.GetSubdivisionSchemeAttr().Get() != 'none':
            raise ValueError(f'Expected a right-handed, unsubdivided hull: {name}')
        faces = _faces(reduced.points)
        mesh.GetPointsAttr().Set(list(reduced.points))
        mesh.GetFaceVertexCountsAttr().Set([3] * len(faces))
        mesh.GetFaceVertexIndicesAttr().Set(faces.flatten().tolist())
        mesh.CreateExtentAttr().Set(UsdGeom.PointBased.ComputeExtent(mesh.GetPointsAttr().Get()))
    return layer.ExportToString().encode()


def _objects(folder, ir, mapping):
    # An MJCF mesh is a file reference, not a value in the IR. The masked
    # comparison alone cannot detect a visual or second collider sharing it.
    usage = {}
    for link in ir.links:
        for geom in (*link.visuals, *link.collisions):
            if isinstance(geom.geometry, Mesh):
                path = resolve(ir, geom.geometry.path)
                usage.setdefault(path, []).append(geom)
    updates = {}
    for link in ir.links:
        for g in link.collisions:
            if g.name not in mapping:
                continue
            mesh = g.geometry
            if not isinstance(mesh, Mesh) or mesh.reference != Pose() or tuple(mesh.scale) != (1., 1., 1.):
                raise ValueError(f'Expected an unscaled collision mesh: {g.name}')
            path = resolve(ir, mesh.path)
            if (not path.is_relative_to(folder.resolve()) or len(usage[path]) != 1
                    or path.suffix.lower() != '.obj'):
                raise ValueError(f'Expected a dedicated local OBJ: {g.name}')
            points = mapping[g.name].points
            lines = ['v ' + ' '.join(map(str, point)) for point in points]
            lines.extend('f ' + ' '.join(map(str, face)) for face in _faces(points) + 1)
            updates[path] = ('\n'.join(lines) + '\n').encode()
    return updates


def _attribution(text, mapping):
    header = '[attribution.physics.generated]'
    fields = []
    for field in ('source_mesh_digest', 'hausdorff_m', 'method'):
        values = ', '.join(f'{json.dumps(k)} = {json.dumps(getattr(v, field))}' for k, v in sorted(mapping.items()))
        fields.append(f'{field} = {{ {values} }}\n')
    block = f'{header}\ntool = "cookable_hull"\nversion = "1"\n' + ''.join(fields)
    expected = tomllib.loads(text)
    physics = expected.setdefault('attribution', {}).setdefault('physics', {})
    physics['generated'] = tomllib.loads(block)['attribution']['physics']['generated']
    updated, count = re.subn(rf'(?ms)^{re.escape(header)}.*?(?=^\[|\Z)', lambda _: block, text)
    if not count:
        updated = text + '\n' + block
    if tomllib.loads(updated) != expected:
        raise ValueError('Unexpected attribution change')
    return updated.encode()


def _check(before, after, mapping):
    meshes = _meshes(after)
    links = []
    for old, new in zip(before.links, after.links, strict=True):
        masked = []
        for a, b in zip(old.collisions, new.collisions, strict=True):
            if a.name in mapping:
                if (type(a.geometry) is not type(b.geometry)
                        or set(map(tuple, meshes[a.name])) != set(mapping[a.name].points)):
                    raise ValueError(f'Hull round trip failed: {a.name}')
                if isinstance(a.geometry, Mesh):
                    # The MJCF compiler recentres each mesh; undoing that
                    # offset can introduce a few ULPs even with identical XML.
                    if not np.allclose(matrix(a.origin), matrix(b.origin), rtol=0, atol=1e-14):
                        raise ValueError(f'MJCF collider moved: {a.name}')
                    b = replace(b, origin=a.origin)
                b = replace(b, geometry=a.geometry)
            masked.append(b)
        links.append(replace(new, collisions=tuple(masked)))
    if replace(after, links=tuple(links)) != before:
        raise ValueError('Hull reduction changed unrelated IR fields')


def _write(path, data):
    with TemporaryDirectory(dir=path.parent) as directory:
        tmp = Path(directory) / path.name
        tmp.write_bytes(data)
        tmp.replace(path)


def apply(package: Path, mapping: Mapping[str, Reduced | Hold]) -> AssetIR | Hold:
    """Apply named reductions to a private unpacked SimReady, ABO or YCB recipe.

    No lock, manifest or version edits. A hold rejects the entire mapping.
    Return the reimported IR after masking only the edited geometries and
    MJCF mesh-origin roundoff (absolute matrix tolerance 1e-14).
    """
    recipe = Path(package) / 'package.toml'
    text = recipe.read_text()
    source = recipe.parent / tomllib.loads(text)['sources']['*']
    if source.parent != recipe.parent or source.suffix not in ('.usda', '.xml'):
        raise ValueError('Expected a local USD or MJCF source')
    before = Asset.load(source).intrinsic_ir
    meshes = _meshes(before)
    if not mapping or not mapping.keys() <= meshes.keys():
        raise ValueError('Expected named collision meshes')
    for name, result in mapping.items():
        if isinstance(result, Hold):
            return result
        source_points = meshes[name]
        if result.source_mesh_digest != _digest(source_points):
            raise ValueError(f'Stale hull reduction: {name}')
        expected = (promote(source_points, result.points) if result.method == 'cook-promoted'
                    else reduce(source_points))
        if result != expected:
            raise ValueError(f'Stale hull reduction: {name}')
    edits = {name: result for name, result in mapping.items() if result.changed}
    if not edits:
        return before
    if source.suffix == '.usda':
        path = recipe.parent / 'collision.usda'
        updates = {path: _layer(path, edits)}
    else:
        updates = _objects(recipe.parent, before, edits)
    updates[recipe] = _attribution(text, edits)
    originals = {path: path.read_bytes() for path in updates}
    try:
        for path, data in updates.items():
            _write(path, data)
        after = Asset.load(source).intrinsic_ir
        _check(before, after, edits)
    except BaseException:
        for path, data in originals.items():
            _write(path, data)
        raise
    return after
