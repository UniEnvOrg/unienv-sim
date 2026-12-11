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
from .convert import LossEntry, LossReport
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


def simplify_triangles(mesh, cap, size, fraction, opt, *, visual):
    """Use attribute-weighted meshoptimizer error (absolute, in metres)."""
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
    faces = np.ascontiguousarray(ids[mesh.faces].ravel(), dtype=np.uint32)
    points = np.ascontiguousarray(v[first] - v[first[0]], dtype=np.float32)
    dst = np.empty_like(faces)
    error = np.zeros(1, np.float32)
    options = dict(target_error=size * fraction, options=(1 << 0) | (1 << 2), result_error=error)  # LockBorder | ErrorAbsolute
    if attributes:
        data = np.ascontiguousarray(np.column_stack([a[first] for a in attributes]), dtype=np.float32)
        weights = np.array([w for a, weight in ((uv, .25), (normals, .25), (colors, .25/255)) if a is not None
                            for w in [weight * np.ptp(v, axis=0).max()] * a.shape[1]], dtype=np.float32)

    lower, upper = cap, len(mesh.faces)
    best = mesh, 0.
    # The first attempt is the density cap. If it misses the shape bound,
    # bracket a safer target rather than jumping halfway back to the source.
    for _ in range(7):
        if cap >= len(mesh.faces):
            break
        if attributes:
            n = opt.simplify_with_attributes(dst, faces, points, data, weights, target_index_count=int(cap)*3, **options)
        else:
            n = opt.simplify(dst, faces, points, target_index_count=int(cap)*3, **options)
        if not 0 < n < len(faces) or not np.isfinite(error[0]) or error[0] > size * fraction:
            break
        used, ids = np.unique(dst[:n], return_inverse=True)
        idx = first[used]
        result = t.Trimesh(vertices=v[idx], faces=ids.reshape(-1, 3), process=False,
                           vertex_normals=None if normals is None else normals[idx],
                           vertex_colors=None if colors is None else colors[idx])
        measured = max(float(error[0]), _sampled_surface_error(mesh, result))
        if measured <= size * fraction:
            if uv is not None:
                result.visual = t.visual.TextureVisuals(uv=uv[idx], material=mesh.visual.material)
            if len(result.faces) < len(best[0].faces):
                best = result, measured
            if cap == lower:
                break
            upper = cap
        else:
            # The sampled limit can be tighter than the quadric estimate.
            lower = max(cap, len(result.faces)) + 1
        if lower >= upper:
            break
        cap = (lower + upper) // 2
    return best


def _sampled_surface_error(left, right):
    """Validate the quadric estimate with deterministic two-way surface samples."""
    import trimesh as t

    def points(mesh):
        vertices, faces = mesh.vertices, mesh.faces
        v = vertices[np.linspace(0, len(vertices) - 1, min(2048, len(vertices)), dtype=int)]
        f = faces[np.linspace(0, len(faces) - 1, min(2048, len(faces)), dtype=int)]
        extreme = np.r_[np.argmin(vertices, axis=0), np.argmax(vertices, axis=0)]
        return np.vstack((v, vertices[extreme], vertices[f].mean(axis=1)))

    def directed(source, target):
        # Bound the size of the candidate-pair array for high-poly surfaces.
        sample = points(source)
        return max(float(t.proximity.closest_point(target, batch)[1].max())
                   for batch in np.array_split(sample, (len(sample) + 255) // 256))

    return max(directed(left, right), directed(right, left))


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
    while len(keep) < before:
        try:
            small = ConvexHull(points[keep])
        except QhullError:
            break
        missing = np.flatnonzero(remaining)
        candidate = t.Trimesh(vertices=points[keep], faces=small.simplices, process=False)
        if len(keep) >= cap:
            # Bound the brute force working set independently of source size.
            distance = np.concatenate([t.proximity.closest_point_naive(candidate, batch)[1]
                                       for batch in np.array_split(points[missing], 1 + len(missing)*len(candidate.faces)//32768)])
            error = distance.max()
            if error <= tolerance:
                # Orient each triangle by the matching outward Qhull plane.
                flip = (np.einsum('ij,ij->i', candidate.face_normals, small.equations[:, :3]) < 0)
                faces = small.simplices.copy()
                faces[flip] = faces[flip, ::-1]
                return t.Trimesh(vertices=points[keep], faces=faces, process=False), before, float(error)
            far = distance.argmax()
        else:
            # Cheap excess over supporting planes to seed up to the cap.
            far = np.max(points[missing] @ small.equations[:, :3].T + small.equations[:, 3], axis=1).argmax()
        keep.append(missing[far])
        remaining[keep[-1]] = False
    return mesh, before, 0.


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


class QualityPlan:
    """Compute actual reductions once on lossless geometry; stage only changes."""

    def __init__(self, ir, role, target, visual_quality, collision_quality, *, proxy=False, static=False):
        from .exporters import _mesh
        from .exporters.primitives import Output

        opt = simplifier(visual_quality, collision_quality, proxy)
        visual = PRESETS['low' if proxy and opt is not None else visual_quality]
        collision = PRESETS[collision_quality]
        self.ir, self.meshes, self.colliders, self.materials, self.textures, self.losses = ir, {}, {}, {}, {}, []
        self.decomposed = {}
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
            caps = iter(triangle_budgets(eligible, visual))
            self._visuals(entries, caps, size, visual, opt)
        if colliders:
            self._collisions(out, colliders, static_links, collision, size, opt)

    def _visuals(self, entries, caps, size, preset, opt):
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
                    mesh, error = simplify_triangles(mesh, next(caps), size, preset.visual_error, opt, visual=True)
                    if mesh is not old:
                        self.meshes.setdefault(id(geom), list(meshes))[i] = mesh
                        self.losses.append(_loss('visual_mesh_quality', f'{label}[{i}]',
                                                 f'{len(old.faces)} → {len(mesh.faces)} triangles; '
                                                 f'measured surface/quadric error {error:.6g} m ({error/size:.3%} of object size)'))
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
            target = texture_size(img.size, coverage[key], preset)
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
                                         f'{img.width}×{img.height} → {target[0]}×{target[1]} px; '
                                         f'pixel RMS error {rms:.3%} (bilinear readback)'))

    def _collisions(self, out, colliders, static_links, preset, size, opt):
        static = [m for link, g, m in colliders if g.mesh_approximation == 'mesh' and link.name in static_links]
        caps = iter(triangle_budgets(static, preset))
        for link, geom, mesh in colliders:
            if geom.mesh_approximation == 'mesh':
                if link.name not in static_links:
                    continue  # Don't simplify dynamic triangle-mesh colliders.
                result, error = simplify_triangles(mesh, next(caps), size, preset.collision_error, opt, visual=False)
                before, after, unit = len(mesh.faces), len(result.faces), 'triangles'
            elif geom.mesh_approximation == 'convex_decomposition':
                if out.target != 'mjcf':
                    continue  # Runtime-generated pieces are not available in the exporter.
                from .exporters._coacd import decompose
                pieces = decompose(out, geom.geometry)
                reduced = []
                for i, piece in enumerate(pieces):
                    candidate, before, error = simplify_convex(piece, preset.corners, size * preset.collision_error)
                    reduced.append(candidate)
                    if candidate is not piece:
                        self._collision_loss(f'{link.name}/{geom.name}[{i}]', before, len(candidate.vertices),
                                             'corners', error, size)
                if any(a is not b for a, b in zip(pieces, reduced)):
                    self.decomposed[id(geom)] = tuple(reduced)
                continue
            else:
                result, before, error = simplify_convex(mesh, preset.corners, size * preset.collision_error)
                after, unit = len(result.vertices), 'corners'
            if result is mesh:
                continue
            self.colliders[id(geom)] = result
            self._collision_loss(f'{link.name}/{geom.name}', before, after, unit, error, size)

    def _collision_loss(self, label, before, after, unit, error, size):
        self.losses.append(LossEntry('collision_mesh_quality', label, 'approximated',
                                    f'{before} → {after} {unit}; error {error:.6g} m ({error/size:.3%} of object size)',
                                    collision_exact=False))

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
        yield ir, ()
        return
    plan = QualityPlan(ir, role, target, visual_quality, collision_quality, proxy=proxy, static=static)
    if not plan.changed:
        yield ir, tuple(plan.losses)
        return
    with TemporaryDirectory(prefix='unienv-quality-') as directory:
        yield plan.materialize(directory), tuple(plan.losses)


def quality_export(export):
    @wraps(export)
    def wrapped(self, ir, out_dir, *, role=None, proxy_visuals=False, visual_quality='lossless',
                collision_quality='lossless', static=False):
        # IR JSON keeps both roles, independently of its legacy role flag.
        effective_role = None if self.target == 'ir-json' else role
        with prepared_quality(ir, effective_role, self.target, visual_quality, collision_quality,
                              proxy=proxy_visuals and self.target != 'ir-json', static=static) as (reduced, losses):
            result = export(self, reduced, out_dir, role=role, proxy_visuals=proxy_visuals)
        return replace(result, loss=LossReport((*losses, *result.loss.entries))) if losses else result

    wrapped.__signature__ = signature(wrapped, follow_wrapped=False)
    return wrapped
