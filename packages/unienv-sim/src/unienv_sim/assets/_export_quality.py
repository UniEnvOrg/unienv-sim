"""Prepare reduced IR for the existing exporters without editing source files."""
from __future__ import annotations

from collections import defaultdict
from contextlib import contextmanager
from copy import copy
from dataclasses import replace
from functools import wraps
from hashlib import sha256
from inspect import signature
from math import floor, sqrt
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from ..state.kinematics import link_pose_map
from ._kinematics import compose, matrix
from ._resources import bind, references, replace_ir, resolve
from .convert import Diagnostic, LossEntry, LossReport
from .ir import CollisionGeom, Inertial, Mesh, Plane, TriangleMesh
from .._quality import PRESETS, simplifier

_MESH = (Mesh, TriangleMesh)
_TEXTURES = ('baseColorTexture', 'metallicRoughnessTexture', 'normalTexture', 'occlusionTexture',
             'emissiveTexture', 'image')


def triangle_budgets(meshes, preset):
    """Allocate one object-wide budget; give each mesh its area-weighted share."""
    areas = np.array([m.area for m in meshes])
    total = areas.sum()
    if not total or sum(len(m.faces) for m in meshes) <= max(preset.min_triangles, total * 1e4 * preset.triangles_cm2):
        return [len(m.faces) for m in meshes]
    budget = floor(max(preset.min_triangles, total * 1e4 * preset.triangles_cm2))
    shares = areas * (budget / total)
    caps = np.floor(shares).astype(int)
    for i in np.argsort(-(shares - caps), kind='stable')[:max(0, budget - caps.sum())]:
        caps[i] += 1
    # Never delete a mesh merely because its share rounds to zero.
    return np.maximum(1, caps)


def simplify_triangles(mesh, cap, size, fraction, opt, *, visual, crease_degrees=PRESETS['medium'].crease_degrees):
    """Try one triangle target, carrying source attributes through each collapse."""
    import trimesh as t

    if len(mesh.faces) <= cap or size <= 0 or (visual and mesh.visual.kind == 'face'):
        return mesh, 0.
    v = np.asarray(mesh.vertices)
    uv = getattr(mesh.visual, 'uv', None) if visual else None
    normals = mesh._cache.cache.get('vertex_normals') if visual else None
    colors = mesh.visual.vertex_colors if visual and mesh.visual.kind == 'vertex' else None
    attributes = [a for a in (uv, normals, colors) if a is not None]
    if not np.isfinite(v).all() or any(not np.isfinite(a).all() for a in attributes):
        return mesh, 0.
    # Inline USD has one index per face corner. Weld only identical points and
    # attributes, preserving UV seams and hard edges for meshoptimizer.
    _, first, ids = np.unique(np.column_stack([v, *attributes]), axis=0, return_index=True, return_inverse=True)
    faces = np.ascontiguousarray(ids.reshape(-1)[mesh.faces].ravel(), dtype=np.uint32)
    points = np.ascontiguousarray(v[first] - v[first[0]], dtype=np.float32)
    dst = np.empty_like(faces)
    error = np.zeros(1, np.float32)
    options = dict(target_error=size * fraction, options=(1 << 0) | (1 << 2), result_error=error)  # LockBorder | ErrorAbsolute
    locks = _feature_locks(mesh, v, ids.reshape(-1), len(first), crease_degrees) if visual else None
    if attributes:
        data = np.ascontiguousarray(np.column_stack([a[first] for a in attributes]), dtype=np.float32)
        weights = np.array([w for a, weight in ((uv, .25), (normals, .5), (colors, .25/255)) if a is not None
                            for w in [weight * np.ptp(v, axis=0).max()] * a.shape[1]], dtype=np.float32)

    if attributes or locks is not None:
        if not attributes:
            data, weights = np.empty((len(first), 0), np.float32), np.empty(0, np.float32)
        n = opt.simplify_with_attributes(dst, faces, points, data, weights, vertex_lock=locks,
                                         target_index_count=int(cap)*3, **options)
    else:
        n = opt.simplify(dst, faces, points, target_index_count=int(cap)*3, **options)
    # Meshoptimizer can stop above the target to preserve features. Check the
    # candidate, not whether the requested triangle count was reached.
    tolerance = size * fraction
    if not 0 < n < len(faces) or n % 3 or not np.isfinite(error[0]) or error[0] > tolerance:
        return mesh, 0.
    new = _clean_faces(v[first], dst[:n].reshape(-1, 3))
    if not len(new):
        return mesh, 0.
    used, indices = np.unique(new, return_inverse=True)
    idx = first[used]
    result = t.Trimesh(vertices=v[idx], faces=indices.reshape(-1, 3), process=False,
                       vertex_normals=None if normals is None else normals[idx],
                       vertex_colors=None if colors is None else colors[idx])
    source_keys = _face_keys(faces.reshape(-1, 3))
    changed = ~np.isin(_face_keys(new), source_keys)
    if np.isin(_face_keys(new[changed, ::-1]), source_keys).any():
        return mesh, 0.  # An exact reversal does not need a proximity check.
    measured = _sampled_surface_error(mesh, result, changed, tolerance)
    if measured is None or measured > tolerance:
        return mesh, 0.
    if uv is not None:
        result.visual = t.visual.TextureVisuals(uv=uv[idx], material=mesh.visual.material)
    return result, measured


def _feature_locks(mesh, vertices, ids, count, crease_degrees):
    """Lock geometric creases that are not already split by attributes."""
    # Compare geometric edges so split corners from USD and OBJ still find
    # their neighbor. Each side keeps its own attribute-aware vertex IDs.
    _, position = np.unique(vertices, axis=0, return_inverse=True)
    corners = np.asarray(mesh.faces)
    sides = np.column_stack((corners.ravel(), np.roll(corners, -1, axis=1).ravel()))
    ends = position.reshape(-1)[sides]
    reverse = ends[:, 0] > ends[:, 1]
    sides[reverse] = sides[reverse, ::-1]
    ends[reverse] = ends[reverse, ::-1]
    _, groups, sizes = np.unique(ends, axis=0, return_inverse=True, return_counts=True)
    order = np.argsort(groups.reshape(-1), kind='stable')
    paired = (np.cumsum(sizes) - sizes)[sizes == 2]
    a, b = order[paired], order[paired + 1]
    normals = _face_directions(mesh)
    # Lock obvious bends, but allow collapses through the shallow dihedrals
    # of smoothly curved surfaces.
    crease = np.einsum('ij,ij->i', normals[a//3], normals[b//3]) < np.cos(np.deg2rad(crease_degrees))
    seam = np.any(ids[sides[a]] != ids[sides[b]], axis=1)
    # Split corners are already protected by the indexed topology and
    # attribute weights; locking both sides would freeze densely split scans.
    keep = np.r_[a[crease & ~seam], b[crease & ~seam]]
    locked = np.zeros(count, np.uint8)
    locked[ids[sides[keep]]] = 1
    return locked if len(keep) else None


def _face_keys(faces):
    # Match a cyclic rotation, but never match reversed winding.
    order = (faces.argmin(axis=1)[:, None] + np.arange(3)) % 3
    return np.ascontiguousarray(np.take_along_axis(faces, order, axis=1)).view('V12').ravel()


def _clean_faces(vertices, faces):
    """Cull collapsed faces and same-winding duplicates, not opposite sides."""
    points = vertices[faces]
    cross = np.cross(points[:, 1] - points[:, 0], points[:, 2] - points[:, 0])
    faces = faces[np.any(cross != 0., axis=1)]
    _, keep = np.unique(_face_keys(faces), return_index=True)
    return faces[np.sort(keep)]


def _face_directions(mesh):
    # Trimesh zeros small cross products even for nonzero-area faces. Winding
    # depends on direction, not absolute area or the units of the mesh.
    cross = mesh.triangles_cross
    return cross / np.maximum(np.linalg.norm(cross, axis=1, keepdims=True), np.finfo(float).tiny)


def _sampled_surface_error(left, right, changed, tolerance):
    """Two-way surface distance, with a local orientation check on edits."""
    import trimesh as t

    distance = 0.
    if changed.any():
        triangles = right.triangles[changed]
        centers = triangles.mean(axis=1)
        radii = np.linalg.norm(triangles - centers[:, None], axis=2).max(axis=1)
        normals = _face_directions(right)[changed]
        source_normals = _face_directions(left)
        for start in range(0, len(centers), 256):
            batch = slice(start, start + 256)
            _, d, hits = t.proximity.closest_point(left, centers[batch])
            if not np.isfinite(d).all() or d.max() > tolerance:
                return None
            wrong_side = np.einsum('ij,ij->i', normals[batch], source_normals[hits]) <= 0.
            for i in start + np.flatnonzero(wrong_side):
                # At folds or thin walls the nearest triangle can lie on a
                # different side. Look for a compatible surface no farther
                # than this face's footprint and the existing error budget.
                point = centers[i]
                radius = min(tolerance, max(radii[i], d[i - start]))
                nearby = np.asarray(list(left.triangles_tree.intersection(
                    np.r_[point - radius, point + radius])), dtype=int)
                nearby = nearby[source_normals[nearby] @ normals[i] > 0.]
                if not len(nearby):
                    return None
                surface = t.triangles.closest_point(left.triangles[nearby], np.broadcast_to(point, (len(nearby), 3)))
                if np.linalg.norm(surface - point, axis=1).min() > radius:
                    return None
            distance = max(distance, float(d.max()))

    def directed(source, target):
        vertices, faces = source.vertices, source.faces
        v = vertices[np.linspace(0, len(vertices) - 1, min(2048, len(vertices)), dtype=int)]
        f = source.triangles_center[np.linspace(0, len(faces) - 1, min(2048, len(faces)), dtype=int)]
        extreme = np.r_[np.argmin(vertices, axis=0), np.argmax(vertices, axis=0)]
        sample = np.vstack((v, vertices[extreme], f))
        return max(float(t.proximity.closest_point(target, batch)[1].max())
                   for batch in np.array_split(sample, (len(sample) + 255) // 256))

    error = max(distance, directed(left, right), directed(right, left))
    return error if np.isfinite(error) else None


def simplify_convex(mesh, cap, tolerance):
    """Inscribed hull; use the maximum outer-vertex to inner-hull distance.

    That is the (solid) Hausdorff distance here: the candidate is a subset
    and distance to a convex set is convex, so an extreme point attains it.
    """
    import trimesh as t
    from scipy.spatial import ConvexHull, QhullError

    v = np.unique(mesh.vertices, axis=0)
    if len(v) <= cap or tolerance <= 0:
        return mesh, len(v), 0.
    try:
        hull = ConvexHull(v)
    except QhullError:
        return mesh, len(v), 0.
    points = v[hull.vertices]
    before = len(points)
    if before <= cap:
        return mesh, before, 0.
    # Seed with a nondegenerate tetrahedron, then add the corner furthest
    # from the current solid. Old extreme points remain extreme in subsets.
    p0 = 0
    p1 = np.argmax(np.linalg.norm(points - points[p0], axis=1))
    axis = points[p1] - points[p0]
    cross = np.cross(points - points[p0], axis)
    p2 = np.argmax(np.linalg.norm(cross, axis=1))
    p3 = np.argmax(np.abs((points - points[p0]) @ cross[p2]))
    keep = [p0, p1, p2, p3]
    remaining = np.ones(before, dtype=bool)
    remaining[keep] = False
    try:
        while len(keep) < cap:
            small = ConvexHull(points[keep])
            missing = np.flatnonzero(remaining)
            # Cheap excess over supporting planes to select the next corner.
            far = np.max(points[missing] @ small.equations[:, :3].T + small.equations[:, 3], axis=1).argmax()
            keep.append(missing[far])
            remaining[keep[-1]] = False
        small = ConvexHull(points[keep])
    except QhullError:
        return mesh, before, 0.
    missing = points[remaining]
    candidate = t.Trimesh(vertices=points[keep], faces=small.simplices, process=False)
    # Bound the brute force working set independently of source size.
    error = max(t.proximity.closest_point_naive(candidate, batch)[1].max()
                for batch in np.array_split(missing, min(len(missing), 1 + len(missing)*len(candidate.faces)//32768)))
    if not np.isfinite(error) or error > tolerance:
        return mesh, before, 0.
    # Orient each triangle by the matching outward Qhull plane.
    flip = np.einsum('ij,ij->i', candidate.face_normals, small.equations[:, :3]) < 0
    if np.any(flip):
        faces = small.simplices.copy()
        faces[flip] = faces[flip, ::-1]
        candidate.faces = faces
    return (candidate, before, float(error)) if candidate.is_volume else (mesh, before, 0.)


def texture_size(size, area, preset):
    """Round the longest side down to a power of two, then scale both sides."""
    longest = max(size)
    cap = max(preset.min_pixels, floor(sqrt(area) * preset.pixels_m))
    if longest <= cap or not area:
        return size
    side = 1 << (cap.bit_length() - 1)
    return tuple(max(1, round(v * side / longest)) for v in size)


def resize_texture(image, size, *, normal):
    from PIL import Image, ImageChops

    mode = 'RGBA' if 'A' in image.getbands() or 'transparency' in image.info else 'RGB'
    original = image.convert(mode)
    result = original.resize(size, Image.Resampling.LANCZOS)
    if normal:
        pixels = np.array(result)
        xyz = pixels[..., :3].astype(np.float32) / 127.5 - 1.
        xyz /= np.maximum(np.linalg.norm(xyz, axis=-1, keepdims=True), 1e-8)
        pixels[..., :3] = np.rint((xyz + 1.) * 127.5).clip(0, 255).astype(np.uint8)
        result = Image.fromarray(pixels)
    hist = np.array(ImageChops.difference(original, result.resize(original.size, Image.Resampling.BILINEAR)).histogram())
    rms = sqrt(hist @ np.tile(np.arange(256, dtype=np.float64)**2, len(mode)) / hist.sum()) / 255
    return result, rms


def _copy_material(material):
    result = copy(material)
    if hasattr(material, '_data'):
        # Trimesh's PBRMaterial stores its images and scalars in this dict.
        result._data = dict(material._data)
    return result


def _staging_mesh(mesh):
    """Do not introduce an extra JPEG encode in the intermediate GLB."""
    from .exporters._mesh import _copy_mesh

    mat = getattr(mesh.visual, 'material', None)
    jpeg = {field: img for field in _TEXTURES
            if (img := getattr(mat, field, None)) is not None and img.format == 'JPEG'}
    if not jpeg:
        return mesh
    result = _copy_mesh(mesh)
    mat = _copy_material(mat)
    for field, img in jpeg.items():
        setattr(mat, field, img.copy())  # Clears format; staging encodes these pixels as PNG.
    result.visual.material = mat
    return result


def _texture_fields(material):
    return [name for name in vars(material) if name.endswith('_texture') and getattr(material, name)]


def _mapped_area(mesh):
    uv = getattr(mesh.visual, 'uv', None)
    if uv is None:
        return mesh.area  # The exporter generates planar UVs for explicit PBR maps.
    u = uv[mesh.faces]
    du, dv = u[:, 1] - u[:, 0], u[:, 2] - u[:, 0]
    return mesh.area_faces[np.abs(du[:, 0]*dv[:, 1] - du[:, 1]*dv[:, 0]) > 0].sum()


def _inline(mesh):
    return TriangleMesh(tuple(map(tuple, mesh.vertices.tolist())), tuple(map(tuple, mesh.faces.tolist())))


def _loss(feature, item, detail):
    return LossEntry(feature, item, 'approximated', detail)


def _tiers(requested):
    names = tuple(PRESETS)
    return names[names.index(requested):0:-1]


def _triangle_caps(meshes, requested):
    tiers = _tiers(requested)
    budgets = [triangle_budgets(meshes, PRESETS[tier]) for tier in tiers]
    return (tuple(zip(tiers, caps)) for caps in zip(*budgets))


def _triangle_at_quality(mesh, caps, size, opt, *, visual):
    for tier, cap in caps:
        if len(mesh.faces) <= cap:
            return mesh, 0., tier
        preset = PRESETS[tier]
        fraction = preset.visual_error if visual else preset.collision_error
        candidate, error = simplify_triangles(mesh, cap, size, fraction, opt, visual=visual,
                                              crease_degrees=preset.crease_degrees)
        if candidate is not mesh:
            return candidate, error, tier
    return mesh, 0., 'lossless'


def _convex_at_quality(mesh, requested, size):
    for tier in _tiers(requested):
        preset = PRESETS[tier]
        candidate, before, error = simplify_convex(mesh, preset.corners, size * preset.collision_error)
        if candidate is not mesh or before <= preset.corners:
            return candidate, before, error, tier
    return mesh, before, 0., 'lossless'


class QualityPlan:
    """Compute actual reductions once on lossless geometry; stage only changes."""

    def __init__(self, ir, role, target, visual_quality, collision_quality, *, proxy=False, static=False):
        from .exporters import _mesh
        from .exporters.primitives import Output

        opt = simplifier(visual_quality, collision_quality, proxy)
        visual_quality = 'low' if proxy and opt is not None else visual_quality
        visual = PRESETS[visual_quality]
        collision = PRESETS[collision_quality]
        self.ir, self.meshes, self.colliders, self.materials, self.textures, self.losses = ir, {}, {}, {}, {}, []
        self.decomposed, self.diagnostics = {}, []
        self.proxy = proxy
        self.target = target
        if proxy and opt is None:
            self.losses.append(_loss('visual_proxy', ir.name, 'mesh reduction skipped: install unienv-sim[export-quality]'))
        if (visual is None or role == 'physics' and not proxy) and (collision is None or role == 'render' or target == 'gltf'):
            return
        out = Output(ir, Path.cwd(), role, False, target)
        poses = link_pose_map(ir)
        entries, colliders, bounds = [], [], []
        static_links = {ir.root} if static or ir.root == 'world' else set()
        for joint in ir.joints:
            if joint.parent in static_links and joint.type == 'fixed':
                static_links.add(joint.child)
        for link in ir.links:
            for geom in (*link.visuals, *link.collisions):
                coll = isinstance(geom, CollisionGeom)
                if isinstance(geom.geometry, Plane) and not all(geom.geometry.size):
                    continue  # An infinite floor is not an object length scale.
                if coll and isinstance(geom.geometry, _MESH):
                    meshes = [_mesh.collision_mesh(out, geom.geometry)]
                    if collision and role != 'render' and target != 'gltf':
                        colliders.append((link, geom, meshes[0]))
                else:
                    meshes = _mesh.geometry(out, geom.geometry)
                tf = matrix(compose(poses[link.name], geom.origin))
                for mesh in meshes:
                    vertices = mesh.vertices @ tf[:3, :3].T + tf[:3, 3]
                    bounds.extend((vertices.min(axis=0), vertices.max(axis=0)))
                if not coll and visual and (role != 'physics' or proxy):
                    entries.append((f'{link.name}/{geom.name}', geom, meshes))
        size = float(np.linalg.norm(np.ptp(bounds, axis=0))) if bounds else 0.
        if entries:
            eligible = [m for _, g, meshes in entries if isinstance(g.geometry, _MESH) for m in meshes]
            self._visuals(entries, _triangle_caps(eligible, visual_quality), size, visual_quality, opt)
        if colliders:
            self._collisions(out, colliders, static_links, collision_quality, size, opt)

    def _visuals(self, entries, caps, size, requested, opt):
        from .exporters._mesh import image
        from .exporters.primitives import Output

        # Aggregate use of the same image across all meshes/links of one object.
        include = defaultdict(list)
        areas = defaultdict(float)
        images = {}
        out = Output(self.ir, Path.cwd(), None, False, 'ir-json')
        for label, geom, meshes in entries:
            for i, mesh in enumerate(meshes):
                old = mesh
                if isinstance(geom.geometry, _MESH):
                    mesh, error, tier = _triangle_at_quality(mesh, next(caps), size, opt, visual=True)
                    if mesh is not old:
                        self.meshes.setdefault(id(geom), list(meshes))[i] = mesh
                    self._record_mesh_quality('visual', f'{label}[{i}]', len(old.faces), len(mesh.faces),
                                              'triangles', error, size, requested, tier)
                if self.proxy:
                    continue
                area = _mapped_area(old)
                if geom.material:
                    for field in _texture_fields(geom.material):
                        ref = getattr(geom.material, field)
                        key = (resolve(self.ir, ref), field == 'normal_texture')
                        identity = (label, id(geom), field, ref)
                        if identity not in include[key]:
                            include[key].append(identity)
                        # Count each triangle once per texture, even when a shader reuses a map.
                        areas[key, id(geom), i] = area
                        if key not in images:
                            images[key] = image(out, ref)
                else:
                    mat = getattr(old.visual, 'material', None)
                    for field in _TEXTURES:
                        img = getattr(mat, field, None)
                        if img is None:
                            continue
                        key = ((img.mode, img.size, sha256(img.tobytes()).digest()), field == 'normalTexture')
                        areas[key, id(geom), i] = area
                        images.setdefault(key, img)
                        include[key].append((f'{label}[{i}]', id(geom), field, i))
        coverage = defaultdict(float)
        for (key, _, _), area in areas.items():
            coverage[key] += area
        by_id = {id(g): (g, meshes) for _, g, meshes in entries}
        for key, uses in include.items():
            img = images[key]
            target = texture_size(img.size, coverage[key], PRESETS[requested])
            if img.size == target:
                continue
            reduced, rms = resize_texture(img, target, normal=key[1])
            for label, ident, field, source in uses:
                geom, meshes = by_id[ident]
                if geom.material:
                    self.textures[key] = reduced
                    self.materials.setdefault(ident, {})[field] = key
                else:
                    current = self.meshes.setdefault(ident, list(meshes))
                    # Never mutate shared trimesh material images or memoized inputs.
                    if current[source] is meshes[source]:
                        from .exporters._mesh import _copy_mesh
                        current[source] = _copy_mesh(current[source])
                    mat = _copy_material(current[source].visual.material)
                    setattr(mat, field, reduced)
                    current[source].visual.material = mat
                self.losses.append(_loss('texture_quality', f'{label}/{field}' + (f' ({source})' if geom.material else ''),
                                         f'{requested}; {img.width}×{img.height} → {target[0]}×{target[1]} px; '
                                         f'pixel RMS error {rms:.3%} (bilinear readback)'))

    def _collisions(self, out, colliders, static_links, requested, size, opt):
        static = [m for link, g, m in colliders if g.mesh_approximation == 'mesh' and link.name in static_links]
        caps = _triangle_caps(static, requested)
        for link, geom, mesh in colliders:
            label = f'{link.name}/{geom.name}'
            if geom.mesh_approximation == 'mesh':
                if link.name not in static_links:
                    continue  # Don't simplify dynamic triangle-mesh colliders.
                result, error, tier = _triangle_at_quality(mesh, next(caps), size, opt, visual=False)
                before, after, unit = len(mesh.faces), len(result.faces), 'triangles'
            elif geom.mesh_approximation == 'convex_decomposition':
                if out.target != 'mjcf':
                    continue  # Runtime-generated pieces are not available in the exporter.
                from .exporters._coacd import decompose
                pieces = decompose(out, geom.geometry)
                reduced = []
                for i, piece in enumerate(pieces):
                    candidate, before, error, tier = _convex_at_quality(piece, requested, size)
                    reduced.append(candidate)
                    after = before if candidate is piece else len(candidate.vertices)
                    self._record_mesh_quality('collision', f'{label}[{i}]', before, after, 'corners',
                                              error, size, requested, tier)
                if any(a is not b for a, b in zip(pieces, reduced)):
                    self.decomposed[id(geom)] = tuple(reduced)
                continue
            else:
                result, before, error, tier = _convex_at_quality(mesh, requested, size)
                after, unit = before if result is mesh else len(result.vertices), 'corners'
            if result is not mesh:
                self.colliders[id(geom)] = result
            self._record_mesh_quality('collision', label, before, after, unit, error, size, requested, tier)

    def _record_mesh_quality(self, kind, label, before, after, unit, error, size, requested, tier):
        detail = (f'requested {requested}; used {tier}; {before} → {after} {unit}; '
                  f'measured error {error:.6g} m ({(error/size if size else 0.):.3%} of object size)')
        if before != after:
            self.losses.append(LossEntry(f'{kind}_mesh_quality', label, 'approximated', detail,
                                        collision_exact=False if kind == 'collision' else None))
        elif tier != requested:
            # Keeping the source isn't a loss. It also doesn't force a native
            # asset through the IR exporter merely to publish this decision.
            self.diagnostics.append(Diagnostic('info', 'EXPORT_QUALITY_FALLBACK', f'{kind}: {detail}',
                                               element=label, stage='export', target=self.target))

    @property
    def changed(self):
        return bool(self.meshes or self.colliders or self.materials or self.decomposed)

    def materialize(self, directory):
        import trimesh as t

        from .exporters._mesh import Y_TO_Z, glb_bytes

        ir = self.ir
        paths = {ref: resolve(ir, ref) for ref in references(ir)}
        count = 0

        def resource(suffix):
            nonlocal count
            count += 1
            name = f'quality/{count:05d}{suffix}'
            while name in paths:
                count += 1
                name = f'quality/{count:05d}{suffix}'
            path = Path(directory) / name
            path.parent.mkdir(parents=True, exist_ok=True)
            paths[name] = path
            return name, path

        textures = {}
        for key, img in self.textures.items():
            name, path = resource('.png')
            img.save(path, format='PNG')  # Working pixels; the destination exporter chooses its format.
            textures[key] = name

        def visual(g):
            meshes, materials = self.meshes.get(id(g)), self.materials.get(id(g))
            if meshes is None and materials is None:
                return g
            if meshes is not None:
                scene = t.Scene()
                for i, m in enumerate(meshes):
                    scene.add_geometry(_staging_mesh(m), node_name=str(i), geom_name=str(i), transform=Y_TO_Z.T)
                name, path = resource('.glb')
                path.write_bytes(glb_bytes(scene))
                g_new = replace(g, geometry=Mesh(name))
            else:
                g_new = g
            if materials is not None:
                g_new = replace(g_new, material=replace(g.material, **{field: textures[k] for field, k in materials.items()}))
            return g_new

        def collision(g):
            mesh = self.colliders.get(id(g))
            return replace(g, geometry=_inline(mesh)) if mesh is not None else g

        affected = {link.name for link in ir.links if any(
            id(g) in self.colliders or id(g) in self.decomposed for g in link.collisions)}
        source = _freeze_inertia(ir, self.target, affected, directory)
        result = bind(replace_ir(source, links=tuple(replace(link, visuals=tuple(map(visual, link.visuals)),
                                                            collisions=tuple(map(collision, link.collisions)))
                                                     for link in source.links)), paths)
        if self.decomposed:
            # Ephemeral output for MJCF only: the usual exporter still creates
            # the same geoms, contact exclusions and filters for these pieces.
            object.__setattr__(result, '_quality_decomposition', self.decomposed)
        return result


def _freeze_inertia(ir, target, affected, directory):
    missing = {link.name for link in ir.links if link.name in affected and link.inertial is None
               and not link.fixed_massless and not (ir.root == link.name == 'world')}
    if not missing:
        return ir
    if target == 'mjcf':
        # Match the actual lossless solver's inference, including native mesh
        # inertia integration modes. Never infer from an already reduced mesh.
        import mujoco
        from ._kinematics import rotation
        from .exporters.mjcf import MJCFExporter

        result = MJCFExporter().export(ir, Path(directory) / 'mass-reference', role='physics')
        model = mujoco.MjModel.from_xml_path(str(result.path))

        def link_inertia(link):
            if link.name not in missing:
                return link
            body = model.body(link.name)
            axes = rotation(tuple(body.iquat))
            tensor = (axes * body.inertia) @ axes.T
            inertial = Inertial(float(body.mass[0]), tuple(body.ipos),
                                tuple(tensor[np.array([0, 1, 2, 0, 0, 1]), np.array([0, 1, 2, 1, 2, 2])]), 'computed')
            return replace(link, inertial=inertial)

        return replace_ir(ir, links=tuple(map(link_inertia, ir.links)))
    from .repair import derive_missing_inertia
    from .importers.primitives import Findings

    return derive_missing_inertia(ir, Findings(Path('<export quality>')),
                                  skip={link.name for link in ir.links} - missing)


@contextmanager
def prepared_quality(ir, role, target, visual_quality, collision_quality, *, proxy=False, static=False):
    if visual_quality == collision_quality == 'lossless' and not proxy:
        yield ir, (), ()
        return
    plan = QualityPlan(ir, role, target, visual_quality, collision_quality, proxy=proxy, static=static)
    if not plan.changed:
        yield ir, tuple(plan.losses), tuple(plan.diagnostics)
        return
    with TemporaryDirectory(prefix='unienv-quality-') as directory:
        yield plan.materialize(directory), tuple(plan.losses), tuple(plan.diagnostics)


def quality_export(export):
    @wraps(export)
    def wrapped(self, ir, out_dir, *, role=None, proxy_visuals=False, visual_quality='lossless',
                collision_quality='lossless', static=False):
        # IR JSON keeps both roles, independently of its legacy role flag.
        effective_role = None if self.target == 'ir-json' else role
        with prepared_quality(ir, effective_role, self.target, visual_quality, collision_quality,
                              proxy=proxy_visuals and self.target != 'ir-json', static=static) as (reduced, losses, diagnostics):
            result = export(self, reduced, out_dir, role=role, proxy_visuals=proxy_visuals)
        if not losses and not diagnostics:
            return result
        return replace(result, loss=LossReport((*losses, *result.loss.entries)),
                       diagnostics=(*diagnostics, *result.diagnostics))

    wrapped.__signature__ = signature(wrapped, follow_wrapped=False)
    return wrapped
