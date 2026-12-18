"""Canonical, content-addressed deformable rest geometry (NPZ format version 1)."""
from dataclasses import dataclass
from functools import cached_property, lru_cache
from hashlib import sha256
from itertools import permutations
import json
from pathlib import Path
from tempfile import NamedTemporaryFile

import numpy as np

from ..scene.spec import ClothGrid, ParticleBlock, Rod, VolumeGrid
from .cache_store import cache_home, entry_lock, lock, mark_used, start_expiry
from ._resources import _resource_hashes, bind, fingerprint, resolve


@dataclass(frozen=True)
class RestGeometry:
    """Asset-local metres. Rows are the canonical state axis; connectivity uses zero-based IDs."""
    representation: str
    vertices: np.ndarray
    elements: np.ndarray   # segments, triangles, tetrahedra, or empty for particles
    faces: np.ndarray      # oriented boundary triangles (empty for particles and rods)


    @cached_property
    def signature(self):
        """Stable identity of the canonical order, rest positions and connectivity."""
        digest = sha256(self.representation.encode("ascii"))
        for array, dtype in ((self.vertices, "<f8"), (self.elements, "<i4"), (self.faces, "<i4")):
            digest.update(np.asarray(array.shape, dtype="<i8").tobytes())
            digest.update(np.asarray(array, dtype=dtype).tobytes())
        return digest.hexdigest()


_WIDTH = {"rod": 2, "cloth": 3, "volume": 4, "particles": 0}


def _indices(values, width, n):
    a = np.asarray(values)
    if not a.size:
        return np.empty((0, width), dtype=np.int32)
    if a.ndim != 2 or a.shape[1] != width or a.dtype.kind not in "iu" or a.min() < 0 or a.max() >= n:
        raise ValueError(f"Expected ({width}-wide) integer connectivity indexing {n} vertices")
    if np.any(np.diff(np.sort(a, axis=1), axis=1) == 0):
        raise ValueError("Degenerate element repeats a vertex")
    if len(np.unique(np.sort(a, axis=1), axis=0)) != len(a):
        raise ValueError("Duplicate rest elements")
    return a.astype(np.int32)


def _geometry(kind, vertices, elements=()):
    v = np.array(vertices, dtype=np.float64, copy=True)
    if v.ndim != 2 or v.shape[1] != 3 or not len(v) or not np.isfinite(v).all():
        raise ValueError("Rest vertices must be a nonempty finite (V, 3) array")
    e = _indices(elements, _WIDTH[kind], len(v))
    if kind == "particles" and len(e):
        raise ValueError("Particles do not have connectivity")
    if kind != "particles" and (not len(e) or len(np.unique(e)) != len(v)):
        raise ValueError("Rest connectivity must use every vertex")
    faces = np.empty((0, 3), dtype=np.int32)
    if kind != "particles":
        delta = v[e[:, 1:]] - v[e[:, :1]]
        measure = (np.linalg.norm(delta[:, 0], axis=1) if kind == "rod" else
                   np.linalg.norm(np.cross(delta[:, 0], delta[:, 1]), axis=1) if kind == "cloth" else np.linalg.det(delta))
        if np.any(measure == 0) or not np.isfinite(measure).all():
            raise ValueError("Rest connectivity has zero-size elements")
        if kind == "cloth":
            faces = e
        elif kind == "volume":
            reverse = measure < 0
            e[reverse, :2] = e[reverse, :2][:, ::-1]
            all_faces = e[:, [[0, 2, 1], [0, 1, 3], [0, 3, 2], [1, 2, 3]]].reshape(-1, 3)
            _, first, counts = np.unique(np.sort(all_faces, axis=1), axis=0, return_index=True, return_counts=True)
            if (counts > 2).any():
                raise ValueError("A tetrahedral face has more than two owners")
            faces = all_faces[np.sort(first[counts == 1])]
    for a in (v, e, faces):
        a.flags.writeable = False
    return RestGeometry(kind, v, e, faces)


def _read(path, kind):
    with np.load(path, allow_pickle=False) as data:
        if "version" in data and (data["version"].item() != 1 or data["representation"].item() != kind):
            raise ValueError(f"Unsupported rest geometry version or representation in {path}")
        vertices = next((data[k] for k in ("vertices", "points", "positions") if k in data), None)
        keys = {"rod": ("elements", "edges"), "cloth": ("elements", "faces", "triangles"),
                "volume": ("elements", "tets"), "particles": ("elements",)}[kind]
        return _geometry(kind, vertices, next((data[k] for k in keys if k in data), ()))


@lru_cache(maxsize=128)
def _read_cached(path, kind, mtime, size):
    return _read(path, kind)


def rest_geometry(ir, representation):
    """Read the canonical arrays from a prepared AssetIR or an IR bundle."""
    if ir.deformable_rest is None:
        raise ValueError(f"Asset {ir.name!r} has no canonical rest geometry")
    path = resolve(ir, ir.deformable_rest)
    st = path.stat()
    return _read_cached(path, representation, st.st_ctime_ns, st.st_size)


def _grid(size, shape, dims):
    if (len(size) != dims or not np.isfinite(size).all() or min(size) <= 0 or len(shape) != dims
            or any(type(n) is not int or n < 2 for n in shape)):
        raise ValueError(f"Expected {dims} positive lengths and {dims} integer vertex counts >= 2")
    axes = [np.linspace(-d / 2, d / 2, n) for d, n in zip(size, shape)]
    return np.stack(np.meshgrid(*axes, indexing="ij"), axis=-1).reshape(-1, dims)


def _procedural(source, kind, seed, count):
    if isinstance(source, Rod) and kind == "rod":
        if not np.isfinite(source.length) or source.length <= 0 or type(source.vertices) is not int or source.vertices < 2:
            raise ValueError("Rod requires positive length and at least two vertices")
        v = np.zeros((source.vertices, 3))
        v[:, 0] = np.linspace(0, source.length, source.vertices)
        ids = np.arange(source.vertices-1)
        return _geometry(kind, v, np.column_stack((ids, ids+1)))
    if isinstance(source, ClothGrid) and kind == "cloth":
        xy = _grid(source.size, source.shape, 2)
        nx, ny = source.shape
        a = (np.arange(nx-1)[:, None] * ny + np.arange(ny-1)).ravel()
        e = np.stack([a, a+ny, a+ny+1, a, a+ny+1, a+1], axis=1).reshape(-1, 3)
        return _geometry(kind, np.column_stack((xy, np.zeros(len(xy)))), e)
    if isinstance(source, VolumeGrid) and kind == "volume":
        v = _grid(source.size, source.shape, 3)
        i, j, k = source.shape
        ids = (np.arange((i-1)*j*k).reshape((i-1, j, k))[:, :-1, :-1]).ravel()
        e = np.array([[0, x, x+y, x+y+z] for x, y, z in permutations((j*k, k, 1))], dtype=int)
        return _geometry(kind, v, (ids[:, None, None] + e).reshape(-1, 4))
    if isinstance(source, ParticleBlock) and kind == "particles":
        if len(source.size) != 3 or not np.isfinite(source.size).all() or min(source.size) <= 0:
            raise ValueError("ParticleBlock requires three positive lengths")
        rng = np.random.default_rng(seed)
        # Stratify in three axes, with reproducible subcell jitter. No native solver sampling.
        side = int(np.ceil(np.cbrt(count)))
        cells = np.column_stack(np.unravel_index(rng.permutation(side**3)[:count], (side,) * 3))
        return _geometry(kind, ((cells + rng.uniform(.35, .65, (count, 3))) / side - .5) * source.size)
    raise ValueError(f"{type(source).__name__} cannot generate {kind!r} rest geometry")


def _surface(path):
    if path.suffix.lower() in {".usd", ".usda", ".usdc", ".usdz"}:
        from .asset import Asset

        return _surface_ir(Asset.load(path).ir)
    if path.suffix.lower() not in {".obj", ".glb", ".gltf"}:
        raise ValueError(f"Unsupported rest mesh {path}; use OBJ, GLB, USD, or NPZ")
    import trimesh

    scene = trimesh.load_scene(path, process=False, maintain_order=True)
    meshes = []
    for node in scene.graph.nodes_geometry:
        transform, name = scene.graph[node]
        mesh = scene.geometry[name]
        if isinstance(mesh, trimesh.Trimesh) and len(mesh.faces):
            meshes.append(mesh.copy().apply_transform(transform))
    if not meshes:
        raise ValueError(f"No triangles in {path}")
    mesh = trimesh.util.concatenate(meshes)
    vertices = np.asarray(mesh.vertices)
    if path.suffix.lower() != ".obj":    # glTF is Y-up; OBJ sources follow UniEnv Z-up.
        vertices = vertices[:, [0, 2, 1]] * (1, -1, 1)
    return vertices, np.asarray(mesh.faces)


def _surface_ir(ir):
    from ._kinematics import matrix
    from .ir import Mesh, TriangleMesh

    if len(ir.links) != 1:
        raise ValueError("A deformable surface asset must have a single link or explicit rest geometry")
    vertices, faces, offset = [], [], 0
    for visual in ir.links[0].visuals:
        geom = visual.geometry
        if isinstance(geom, TriangleMesh):
            v, f = np.asarray(geom.vertices), np.asarray(geom.faces)
        elif isinstance(geom, Mesh):
            v, f = _surface(resolve(ir, geom.path))
            v = v * geom.scale
        else:
            raise ValueError("Deformable surface visuals must be triangle meshes")
        m = matrix(visual.origin)
        vertices.append(v @ m[:3, :3].T + m[:3, 3])
        faces.append(f + offset)
        offset += len(v)
    if not vertices:
        raise ValueError("Deformable source has no surface triangles")
    return np.concatenate(vertices), np.concatenate(faces)


def _weld(v, f):
    # Keep first-occurrence order (e.g. a GLB UV seam does not split a cloth vertex).
    _, first, inverse = np.unique(v, axis=0, return_index=True, return_inverse=True)
    mapped = np.argsort(np.argsort(first))[inverse]
    return v[np.sort(first)], mapped[f]


def _boundary_distance(a, b):
    """Bidirectional, deterministic surface distance samples (vertices and facet centers)."""
    from trimesh.proximity import closest_point, closest_point_naive

    def one(src, dst):
        rng = np.random.default_rng(0)
        vertices = src.vertices[np.unique(src.faces)]
        centers = src.triangles_center
        sample = np.vstack([x[rng.choice(len(x), min(len(x), 512), replace=False)] for x in (vertices, centers)])
        try:
            return float(closest_point(dst, sample)[1].max())
        except ImportError:  # rtree is optional; cap memory, not the geometric check.
            batch = max(1, min(32, 100_000 // len(dst.faces)))
            return max(float(closest_point_naive(dst, sample[i:i+batch])[1].max()) for i in range(0, len(sample), batch))

    return max(one(a, b), one(b, a))


def _tetrahedralize(v, f, engine=None):
    """Prefer an exact star fill, otherwise mesh the closed manifold with fTetWild."""
    import trimesh

    f = _indices(f, 3, len(v))
    if not len(f) or not len(v) or not np.isfinite(v).all():
        raise ValueError("Tetrahedralization requires a nonempty finite triangle mesh")
    m = trimesh.Trimesh(vertices=v, faces=f, process=False)
    if not m.is_watertight:
        counts = np.bincount(m.edges_unique_inverse)
        raise ValueError(f"Cannot tetrahedralize a surface that is not a closed manifold: {np.count_nonzero(counts == 1)} boundary "
                         f"edges, {np.count_nonzero(counts > 2)} edges with more than two incident faces; "
                         "repair the mesh or supply tetrahedral NPZ data")
    if not m.is_winding_consistent:
        raise ValueError("Cannot tetrahedralize inconsistent face winding; orient the surface and retry")
    if np.any(m.area_faces <= 0) or m.volume == 0:
        raise ValueError("Cannot tetrahedralize zero-area faces or a zero-volume surface")
    if m.volume < 0:
        f = f[:, ::-1]

    def general():
        from ._tetwild import generate

        vertices, tets = generate(v, f, engine)
        geometry = _geometry("volume", vertices, tets)
        boundary = trimesh.Trimesh(vertices=geometry.vertices, faces=geometry.faces, process=False)
        if not boundary.is_watertight or not boundary.is_winding_consistent:
            raise ValueError("fTetWild output has a non-manifold or non-oriented boundary")
        volume = np.linalg.det(vertices[tets[:, 1:]] - vertices[tets[:, :1]])
        total = np.abs(volume).sum() / 6
        if not np.isclose(total, abs(m.volume), rtol=.02, atol=0):
            raise ValueError(f"fTetWild volume changed from {abs(m.volume):.6g} to {total:.6g} m³ (2% tolerance)")
        distance = _boundary_distance(m, boundary)
        if distance > .002 * np.linalg.norm(np.ptp(v, axis=0)):
            raise ValueError(f"fTetWild boundary deviates by {distance:.6g} m (0.2% of bounding-box diagonal tolerance)")
        return geometry

    if m.body_count != 1:
        return general()
    # A point strictly inside every oriented face half-space gives a valid
    # star decomposition, without Delaunay filling the convex hull of a concavity.
    tri = v[f]
    normals = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    center = v.mean(axis=0)
    if np.any(np.einsum("ij,ij->i", normals, center - tri[:, 0]) >= 0):
        from scipy.optimize import linprog

        normals /= np.linalg.norm(normals, axis=1, keepdims=True)
        b = np.einsum("ij,ij->i", normals, tri[:, 0] - center)
        fit = linprog([0, 0, 0, -1], A_ub=np.column_stack((normals, np.ones(len(f)))), b_ub=b,
                      bounds=[(None, None)]*3 + [(0, None)], method="highs")
        if not fit.success or fit.x[3] <= 1e-10 * np.ptp(v, axis=0).max():
            return general()
        center += fit.x[:3]
    return _geometry("volume", np.vstack((v, center)), np.column_stack((f, np.full(len(f), len(v)))))


def _mesh_rest(kind, v, f, seed, count, *, engine=None):
    v, f = _weld(v, f)
    if kind == "cloth":
        return _geometry(kind, v, f)
    if kind == "rod":
        raise ValueError("A rod needs a procedural Rod or NPZ centerline (vertices and edges)")
    tet = _tetrahedralize(v, f, engine)
    if kind == "volume":
        return tet
    rng = np.random.default_rng(seed)
    t = tet.vertices[tet.elements]
    weights = np.abs(np.linalg.det(t[:, 1:] - t[:, :1]))
    ids = rng.choice(len(t), count, p=weights/weights.sum())
    b = rng.dirichlet(np.ones(4), size=count)
    return _geometry(kind, np.einsum("ij,ijk->ik", b, t[ids]))


def prepare_deformable_asset(spec):
    """Resolve a scene's authored source to a canonical cached NPZ and a lightweight IR."""
    from ..scene._codec import encode
    from .asset import Asset
    from .ir import AssetIR, Link

    source, kind = spec.asset, spec.representation
    validate_deformable_spec(spec)
    home = cache_home()
    start_expiry(home)
    base = home / "deformables"
    base.mkdir(parents=True, exist_ok=True)
    count = spec.initial_particles if spec.initial_particles is not None else spec.max_particles
    ir, path, manifest = None, None, None
    if isinstance(source, (str, Path)) and Path(source).suffix.lower() in {".npz", ".obj", ".glb", ".gltf"}:
        path = Path(source).expanduser().absolute()
        if not path.is_file():
            raise FileNotFoundError(path)
        descriptor = _resource_hashes(path, base / ".resources")
    elif isinstance(source, (Rod, ClothGrid, VolumeGrid, ParticleBlock)):
        descriptor = [type(source).__name__, encode(source)]
    else:
        asset = source if isinstance(source, Asset) else Asset.load(source)
        ir, manifest = asset.ir, asset.manifest
        path = resolve(ir, ir.deformable_rest) if ir.deformable_rest else None
        descriptor = fingerprint(ir, resource_cache=base / ".resources")
    engine = None
    surface = (ir is not None or path is not None) and (path is None or path.suffix.lower() != ".npz")
    if kind in ("volume", "particles") and surface:
        from ._tetwild import mesher

        engine = mesher()
    sig = sha256(json.dumps([2, kind, descriptor, spec.topology_seed, count, engine[1:] if engine else None],
                            sort_keys=True).encode()).hexdigest()
    target = base / f"{sig}.npz"
    with lock(entry_lock(target)):
        if not target.is_file():
            if path is not None and path.suffix.lower() == ".npz":
                geometry = _read(path, kind)
            elif ir is not None or path is not None:
                v, f = _surface(path) if path is not None else _surface_ir(ir)
                geometry = _mesh_rest(kind, v, f, spec.topology_seed, max(1, count) if kind == "particles" else None, engine=engine)
            else:
                geometry = _procedural(source, kind, spec.topology_seed, max(1, count) if kind == "particles" else None)
            with NamedTemporaryFile(dir=base, suffix=".npz", delete=False) as temp:
                staged = Path(temp.name)
                try:
                    np.savez(temp, version=1, representation=kind, vertices=geometry.vertices,
                             elements=geometry.elements, faces=geometry.faces)
                    temp.flush()
                    staged.replace(target)
                finally:
                    staged.unlink(missing_ok=True)
        mark_used(target)
    # A single synthetic link/visual identity is reserved for segmentation;
    # no rigid collision or visual geometry is emitted for this asset.
    prepared = AssetIR("deformable", "surface", (Link("surface"),), deformable_rest=target.name)
    asset = Asset(bind(prepared, {target.name: target}))
    asset._manifest = manifest
    return asset


def initial_deformable_state(spec, rest, poses):
    """Build selected rows from the immutable rest geometry and sampled pose."""
    from unienv_interface.backends import NumpyComputeBackend
    from ..state import fields as f
    from ..state.kinematics import rotate

    positions = poses[:, None, :3] + rotate(poses[:, None, 3:], rest.vertices[None], NumpyComputeBackend)
    if spec.representation != "particles":
        return {f.VERTEX_POS: positions, f.VERTEX_VEL: np.zeros_like(positions)}
    n = spec.initial_particles if spec.initial_particles is not None else len(rest.vertices)
    active = np.zeros((len(poses), spec.max_particles), dtype=bool)
    active[:, :n] = True
    pos = np.zeros((*active.shape, 3), dtype=positions.dtype)
    pos[:, :n] = positions[:, :n]
    return {f.PARTICLE_POS: pos, f.PARTICLE_VEL: np.zeros_like(pos), f.PARTICLE_ACTIVE: active}


def cloth_uv(spec, rest):
    """One unwrapped, bottom-left-origin UV per canonical ClothGrid vertex."""
    xy = rest.vertices[:, :2]
    return np.ascontiguousarray((xy - xy.min(axis=0)) / spec.uv_tile_m + spec.uv_offset, dtype=np.float32)


def _validate_visual(spec, prefix):
    def refuse(message):
        from ..errors import unsupported
        from ..world.build_report import OUTPUT_RULES

        raise unsupported(OUTPUT_RULES, "output.cloth_material.unsupported", f"deformable/{spec.name}",
                          f"{prefix}: {message}", subject=spec.name, role="render")

    offset = np.asarray(spec.uv_offset)
    if offset.shape != (2,) or offset.dtype.kind not in "fiu" or not np.isfinite(offset).all():
        raise ValueError(f"{prefix}: uv_offset must be two finite numbers")
    mat = spec.visual_material
    if mat is None:
        if spec.uv_tile_m is not None or np.any(offset):
            raise ValueError(f"{prefix}: uv_tile_m and uv_offset require visual_material")
        return
    if spec.representation != "cloth" or not isinstance(spec.asset, ClothGrid):
        refuse("visual_material requires a ClothGrid cloth")
    if type(spec.uv_tile_m) not in (int, float) or not np.isfinite(spec.uv_tile_m) or spec.uv_tile_m <= 0.:
        raise ValueError(f"{prefix}: visual_material requires a finite positive uv_tile_m in metres")
    from .ir import PBRMaterial
    from .materials import validate_replacement

    if not isinstance(mat, PBRMaterial):
        raise TypeError(f"{prefix}: visual_material must be a PBRMaterial")
    validate_replacement(mat, f"{prefix}: visual_material")
    if mat.transmission or mat.alpha_mode != "opaque" or mat.opacity_texture or mat.base_color[3] != 1.:
        refuse("cloth visual_material supports only opaque materials without transmission")
    if mat.texture_samples:
        refuse("cloth visual_material requires portable maps, not imported texture samples")


def validate_deformable_spec(spec):
    from typing import get_args
    from ..scene.spec import DeformableRepresentation, ParticleKind

    prefix = f"Deformable {spec.name!r}"
    _validate_visual(spec, prefix)
    if spec.representation not in get_args(DeformableRepresentation):
        raise ValueError(f"{prefix}: unknown representation {spec.representation!r}")
    if spec.representation == "particles":
        if type(spec.max_particles) is not int or spec.max_particles < 1:
            raise ValueError(f"{prefix}: particles require a positive integer max_particles")
        count = spec.initial_particles
        if count is not None and (type(count) is not int or not 0 <= count <= spec.max_particles):
            raise ValueError(f"{prefix}: initial_particles must be between zero and max_particles")
        if spec.particle_kind not in get_args(ParticleKind):
            raise ValueError(f"{prefix}: unknown particle_kind {spec.particle_kind!r}")
    elif spec.max_particles is not None or spec.initial_particles is not None:
        raise ValueError(f"{prefix}: particle counts are only for particles")
    if type(spec.topology_seed) is not int or spec.topology_seed < 0:
        raise ValueError(f"{prefix}: topology_seed must be a nonnegative integer")
    if spec.coupling not in {"one_way", "two_way"}:
        raise ValueError(f"{prefix}: coupling must be one_way or two_way")
    if np.asarray(spec.color).shape != (4,) or not np.all((np.asarray(spec.color) >= 0) & (np.asarray(spec.color) <= 1)):
        raise ValueError(f"{prefix}: color must be finite RGBA in [0, 1]")
    material = spec.material
    if material.contact_thickness is not None:
        if spec.representation != "cloth" or material.radius is not None:
            raise ValueError(f"{prefix}: contact_thickness requires cloth without a separate radius")
        size = material.contact_thickness
        if type(size) not in (int, float) or not np.isfinite(size) or size <= 0.:
            raise ValueError(f"{prefix}: contact_thickness must be finite and positive")
    for field in ("density", "youngs_modulus", "thickness", "radius", "damping", "stretch_stiffness",
                  "shear_stiffness", "bend_stiffness", "viscosity", "surface_tension", "cohesion"):
        value = getattr(material, field)
        positive = field in {"density", "youngs_modulus", "thickness", "radius"}
        if value is not None and (not np.isfinite(value) or value < 0 or (positive and value == 0)):
            raise ValueError(f"{prefix}: invalid material {field}")
    if material.poisson_ratio is not None and not -1 < material.poisson_ratio < .5:
        raise ValueError(f"{prefix}: poisson_ratio must be in (-1, .5)")
    if material.friction_angle is not None and not 0 <= material.friction_angle < np.pi/2:
        raise ValueError(f"{prefix}: friction_angle must be in [0, pi/2)")
    if spec.friction is not None and (not np.isfinite(spec.friction) or spec.friction < 0):
        raise ValueError(f"{prefix}: friction must be finite and nonnegative")


def validate_deformable(spec, ir, assets, rigid_entities):
    rest = rest_geometry(ir, spec.representation)
    count = len(rest.vertices)
    if spec.representation == "particles":
        active = spec.initial_particles if spec.initial_particles is not None else count
        if active > count or active > spec.max_particles:
            raise ValueError(f"{spec.name!r}: rest sampling/capacity cannot supply {active} active particles")
        count = active
    used = set()
    for attachment in spec.attachments:
        if not len(attachment.vertex_ids):
            raise ValueError(f"{spec.name!r}: attachment has no vertex IDs")
        if attachment.entity not in rigid_entities:
            raise ValueError(f"{spec.name!r}: attachment needs a rigid robot/object, got {attachment.entity!r}")
        if attachment.link not in {link.name for link in assets[attachment.entity].ir.links}:
            raise ValueError(f"{spec.name!r}: unknown attachment link {attachment.entity}/{attachment.link}")
        for i in attachment.vertex_ids:
            if not isinstance(i, (int, np.integer)) or isinstance(i, bool) or not 0 <= i < count or i in used:
                raise ValueError(f"{spec.name!r}: invalid or repeated attachment vertex ID {i!r}")
            used.add(i)


def surface_mesh(rest, positions, radius=.005, sides=8):
    """Return world-space display vertices and faces without changing the state topology.

    Rod segments use capped tubes; cloth and volume use their canonical surface.
    """
    p = np.asarray(positions)
    if p.shape != rest.vertices.shape:
        raise ValueError(f"Expected vertex_pos shape {rest.vertices.shape}, got {p.shape}")
    if rest.representation != "rod":
        return p, rest.faces
    p0, p1 = p[rest.elements].transpose(1, 0, 2)
    axis = p1 - p0
    length = np.linalg.norm(axis, axis=1, keepdims=True)
    axis = np.where(length > 0, axis / np.maximum(length, 1e-30), (1., 0., 0.))
    u = np.cross(axis, np.eye(3)[np.argmin(np.abs(axis), axis=1)])
    u /= np.linalg.norm(u, axis=1, keepdims=True)
    v = np.cross(axis, u)
    theta = np.arange(sides) * 2*np.pi/sides
    delta = radius * (u[:, None] * np.cos(theta)[None, :, None] + v[:, None] * np.sin(theta)[None, :, None])
    vertices = np.concatenate((p0[:, None] + delta, p1[:, None] + delta, p0[:, None], p1[:, None]), axis=1)
    j = np.arange(sides)
    k = (j + 1) % sides
    triangles = np.column_stack((j, k, j+sides, k, k+sides, j+sides,
                                 k, j, np.full(sides, 2*sides), j+sides, k+sides, np.full(sides, 2*sides+1)))
    triangles = triangles.reshape(-1, 3)
    offsets = np.arange(len(axis)) * (2*sides+2)
    return vertices.reshape(-1, 3), (offsets[:, None, None] + triangles).reshape(-1, 3).astype(np.int32)
