"""Build-time, opt-in replacement of convex collision meshes by true-size boxes.

Requires unienv-sim[mesh] plus the importer for the source format. Work on a
private, unpacked recipe with all dependencies present, never the live cache.
"""

from dataclasses import dataclass, replace
import hashlib
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from typing import Mapping
from xml.etree import ElementTree as ET

import numpy as np

try:
    import tomllib
except ImportError:
    import tomli as tomllib

try:
    import trimesh
    from scipy.spatial import QhullError
    from shapely import MultiPoint, Point
except ImportError as exc:
    raise ImportError("Box collider fitting requires unienv-sim[mesh]") from exc

from ._kinematics import compose, matrix, quaternion
from ._usd_preimport import prepare_usd_import
from .asset import Asset
from .exporters._mesh import collision_mesh
from .importers.primitives import read_xml, vec
from .ir import AssetIR, Box, Mesh, Pose, TriangleMesh, Vec3

_THIN = 0.0001
_PLANAR = 0.001
_FRACTION = 0.02


@dataclass(frozen=True)
class Hold:
    reason: str


@dataclass(frozen=True)
class BoxFit:
    size: Vec3
    pose: Pose
    source_mesh_digest: str
    obb_method: str
    # Distance to the clipped footprint, four corners per broad face (metres).
    corner_residuals: tuple[float, ...]


def _residuals(hull, axes, size, center):
    # H is inside B by construction. Conversely B must be contained in H
    # dilated by a thin-axis interval × planar disk. This set is convex, so
    # checking the eight corners suffices. The nearest Euclidean point need
    # not satisfy both tolerances, e.g. at a rounded or bevelled corner.
    order = np.argsort(size)
    points = (hull.vertices - center) @ axes[:, order]
    edges = points[hull.edges_unique]
    half, u, v = size[order] / 2
    for sign in (-1, 1):
        distance = sign * points[:, 0] - (half - _THIN)
        d, e = distance[hull.edges_unique].T
        crosses = d * e < 0
        a, b = edges[crosses].transpose(1, 0, 2)
        cut = a + (b - a) * (d[crosses] / (d[crosses] - e[crosses]))[:, None]
        patch = MultiPoint(np.vstack((points[distance >= 0], cut))[:, 1:]).convex_hull
        for x in (-u, u):
            for y in (-v, v):
                yield float(patch.distance(Point(x, y)))


def fit(mesh_points, mesh_faces) -> BoxFit | Hold:
    """Fit indexed triangles in collider-local metres; do not pad or thicken.

    The digest covers the indexed source geometry (counts, float64 XYZ and
    int64 triangles, little-endian), not the package path or visual file.
    """
    points = np.asarray(mesh_points, dtype='<f8')
    faces = np.asarray(mesh_faces)
    if (points.ndim != 2 or points.shape[1] != 3 or not np.isfinite(points).all()
            or faces.ndim != 2 or faces.shape[1] != 3 or not len(faces) or faces.dtype.kind not in 'iu'
            or faces.min() < 0 or faces.max() >= len(points)):
        raise ValueError('Expected finite mesh points and indexed triangles')
    faces = faces.astype('<i8', copy=False)
    digest = hashlib.sha256(np.array([len(points), len(faces)], dtype='<i8').tobytes())
    digest.update(points.tobytes())
    digest.update(faces.tobytes())
    points = points[np.unique(faces)]
    if np.linalg.matrix_rank(points - points[0]) < 3:
        return Hold('degenerate hull')
    try:
        hull = trimesh.Trimesh(points, faces=None, process=False).convex_hull
        axes = trimesh.bounds.oriented_bounds(hull, angle_digits=6)[0][:3, :3].T
    except QhullError:
        return Hold('degenerate hull')
    method = 'trimesh.bounds.oriented_bounds'
    if (not np.allclose(axes.T @ axes, np.eye(3), rtol=0, atol=1e-9)
            or np.prod(np.ptp(points @ axes, axis=0)) > np.prod(np.ptp(points, axis=0))):
        axes, method = np.eye(3), 'aabb'
    if np.linalg.det(axes) < 0:
        axes[:, 0] *= -1
    projected = points @ axes
    low, high = projected.min(axis=0), projected.max(axis=0)
    size = high - low
    center = axes @ ((low + high) * .5)
    residuals = tuple(_residuals(hull, axes, size, center))
    limit = max(_PLANAR, _FRACTION * sorted(size)[1])
    if not all(d <= limit for d in residuals):
        return Hold('not box-like')
    pose = Pose(vec(center), vec(quaternion(axes)))
    return BoxFit(vec(size), pose, 'sha256:' + digest.hexdigest(), method, residuals)


def fit_colliders(ir: AssetIR) -> dict[str, BoxFit | Hold]:
    """Fit each uniquely named collision mesh in an imported package IR."""
    out = SimpleNamespace(ir=ir, fail=lambda code, message, **kw: ValueError(f'{code}: {message}'))
    result = {}
    for link in ir.links:
        for geom in link.collisions:
            if not isinstance(geom.geometry, (Mesh, TriangleMesh)):
                continue
            if geom.name in result:
                raise ValueError(f'Ambiguous collider name: {geom.name}')
            mesh = collision_mesh(out, geom.geometry)
            result[geom.name] = fit(mesh.vertices, mesh.faces)
    return result


def _usd(data, mapping):
    prepare_usd_import()
    from pxr import Gf, Sdf, Usd, UsdGeom, UsdPhysics

    layer = Sdf.Layer.CreateAnonymous('collision.usda')
    layer.ImportFromString(data.decode())
    stage = Usd.Stage.Open(layer)
    for name, box in mapping.items():
        prim, = (p for p in stage.Traverse() if p.GetName() == name and p.IsA(UsdGeom.Mesh))
        if not prim.HasAPI(UsdPhysics.CollisionAPI):
            raise ValueError(f'Not a collision mesh: {name}')
        # Keep the same prim and path, including material/filter relationships
        # and any stronger overs in asset.usda. Only strip mesh properties.
        prim.RemoveAPI(UsdPhysics.MeshCollisionAPI)
        mesh_only = set(UsdGeom.Mesh.GetSchemaAttributeNames()) - set(UsdGeom.Cube.GetSchemaAttributeNames())
        for prop in mesh_only | {'physics:approximation', 'extent'}:
            prim.RemoveProperty(prop)
        prim.SetTypeName('Cube')
        cube = UsdGeom.Cube(prim)
        cube.CreateSizeAttr(1.)
        # The schema fallback extent assumes size 2 even after size is set.
        cube.CreateExtentAttr([Gf.Vec3f(-.5), Gf.Vec3f(.5)])
        precision = UsdGeom.XformOp.PrecisionDouble
        cube.AddTranslateOp(precision, 'obb').Set(Gf.Vec3d(*box.pose.position))
        cube.AddOrientOp(precision, 'obb').Set(Gf.Quatd(*box.pose.quat))
        cube.AddScaleOp(precision, 'obb').Set(Gf.Vec3d(*box.size))
    return layer.ExportToString().encode()


def _mjcf(path, data, mapping, poses):
    root, locations = read_xml(path, data)
    lines = data.decode().splitlines(keepends=True)
    # Only rewrite the selected start tags. Do not reserialize inertials,
    # visual assets, defaults, comments or any other part of the recipe.
    edits = []
    for name, box in mapping.items():
        geom, = (g for g in root.iter('geom') if g.get('name') == name)
        loc = locations[geom]
        start = sum(map(len, lines[:loc.line - 1])) + loc.column - 1
        geom.attrib.pop('mesh')
        for key in ('axisangle', 'euler', 'xyaxes', 'zaxis'):
            geom.attrib.pop(key, None)
        geom.set('type', 'box')
        pose = poses[name]
        for key, values in [('pos', pose.position), ('quat', pose.quat), ('size', np.array(box.size) / 2)]:
            geom.set(key, ' '.join(format(x, '.17g') for x in values))
        geom.tail = None
        edits.append((start, ET.tostring(geom, encoding='unicode')))
    text = ''.join(lines)
    for start, tag in sorted(edits, reverse=True):
        end = text.index('>', start) + 1
        if not text[start:end].endswith('/>'):
            raise ValueError('Expected a self-closing MJCF geom')
        text = text[:start] + tag + text[end:]
    return text.encode()


def _attribution(text, mapping):
    # Keep the rest of the recipe byte-for-byte and check the parsed diff.
    def field(key):
        values = {name: getattr(box, key) for name, box in sorted(mapping.items())}
        if len(values) == 1:
            return json.dumps(next(iter(values.values())))
        return '{' + ', '.join(f'{json.dumps(k)} = {json.dumps(v)}' for k, v in values.items()) + '}'

    header = '[attribution.physics.generated]'
    block = (f'{header}\ntool = "box_collider"\nversion = "1"\n'
             f'source_mesh_digest = {field("source_mesh_digest")}\nobb_method = {field("obb_method")}\n'
             f'tolerances = {{ thin_m = {_THIN}, planar_min_m = {_PLANAR}, planar_fraction = {_FRACTION} }}\n')
    expected = tomllib.loads(text)
    physics = expected.setdefault('attribution', {}).setdefault('physics', {})
    physics['generated'] = tomllib.loads(block)['attribution']['physics']['generated']
    pattern = rf'(?ms)^{re.escape(header)}.*?(?=^\[|\Z)'
    updated, count = re.subn(pattern, lambda _: block, text)
    if not count:
        updated = text + '\n' + block
    if tomllib.loads(updated) != expected:
        raise ValueError('Unexpected package metadata change')
    return updated.encode()


def _check(before, after, mapping, poses):
    # Only geometry, approximation and pose may differ on the selected geoms.
    # IR equality ignores source coordinates; the MJCF file hash also changes.
    links = []
    for old, new in zip(before.links, after.links, strict=True):
        masked = []
        for a, b in zip(old.collisions, new.collisions, strict=True):
            if a.name in mapping:
                if (not isinstance(b.geometry, Box) or b.mesh_approximation is not None
                        or not np.allclose(b.geometry.size, mapping[a.name].size, rtol=0, atol=1e-9)
                        or not np.allclose(matrix(b.origin), matrix(poses[a.name]), rtol=0, atol=1e-9)):
                    raise ValueError(f'Box round trip failed: {a.name}')
                b = replace(b, geometry=a.geometry, origin=a.origin, mesh_approximation=a.mesh_approximation)
            masked.append(b)
        links.append(replace(new, collisions=tuple(masked)))
    provenance = replace(after.provenance, source_hash=before.provenance.source_hash)
    if replace(after, links=tuple(links), provenance=provenance) != before:
        raise ValueError('Box refit changed unrelated IR fields')


def _write(path, data):
    # A scratch recipe may have been linked from a content-addressed cache.
    # Replace the directory entry, never write through a link to the original.
    with TemporaryDirectory(dir=path.parent) as directory:
        file = Path(directory) / path.name
        file.write_bytes(data)
        file.replace(path)


def apply(package: Path, mapping: Mapping[str, BoxFit | Hold]) -> AssetIR | Hold:
    """Refit complete bodies in an editable, resolved recipe; return the reimported IR or Hold.

    Use ``fit_colliders(Asset.load(source).intrinsic_ir)`` for the mapping.
    A held or partially mapped body leaves the package unchanged. No version,
    lock, manifest or external payload is rewritten. Never use a shared tree.
    """
    recipe = Path(package) / 'package.toml'
    original = recipe.read_bytes()
    text = original.decode()
    source = tomllib.loads(text)['sources']['*']
    if source not in ('asset.usda', 'model.xml'):
        raise ValueError('Expected SimReady asset.usda or ABO model.xml')
    path = recipe.parent / source
    target = path.with_name('collision.usda') if source == 'asset.usda' else path
    before = Asset.load(path).intrinsic_ir
    fits = fit_colliders(before)
    if not mapping or not mapping.keys() <= fits.keys():
        raise ValueError('Expected named collision meshes')
    poses = {}
    for link in before.links:
        pieces = [g for g in link.collisions if isinstance(g.geometry, (Mesh, TriangleMesh))]
        if not any(g.name in mapping for g in pieces):
            continue
        for g in pieces:
            box = mapping.get(g.name)
            if box is None or isinstance(box, Hold) or isinstance(fits[g.name], Hold):
                return Hold('not all collision meshes qualify')
            if fits[g.name] != box:
                raise ValueError(f'Stale box fit: {g.name}')
            poses[g.name] = compose(g.origin, box.pose)
    data = target.read_bytes()
    updated = _usd(data, mapping) if target != path else _mjcf(path, data, mapping, poses)
    metadata = _attribution(text, mapping)
    try:
        _write(target, updated)
        after = Asset.load(path).intrinsic_ir
        _check(before, after, mapping, poses)
        _write(recipe, metadata)
    except BaseException:
        _write(target, data)
        _write(recipe, original)
        raise
    return after
