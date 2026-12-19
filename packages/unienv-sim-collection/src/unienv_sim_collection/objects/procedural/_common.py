"""Stable recipe streams and rigid-body geometry shared by procedural objects."""
from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import asdict, dataclass, field, replace
from math import isfinite
from typing import ClassVar

import numpy as np

from unienv_sim.assets import AssetIR, Box, Capsule, Inertial, TriangleMesh

GENERATOR_VERSION = "1"
# Never renumber an existing stream when adding categories.
CATEGORY_ID = {"sponge": 0, "cup": 1, "bowl": 2}
CATEGORIES = tuple(CATEGORY_ID)
Vec3 = tuple[float, float, float]


def _natural(name, value):
    if not isinstance(value, (int, np.integer)) or isinstance(value, bool) or value < 0:
        raise ValueError(f"{name} must be a non-negative integer")
    return int(value)


def recipe_rng(seed: int, category: str, index: int) -> np.random.Generator:
    """A stream local to one item. Generating a slice never consumes earlier items."""
    if category not in CATEGORY_ID:
        raise ValueError(f"Unknown procedural category {category!r}; expected one of {CATEGORIES}")
    return np.random.default_rng([_natural("seed", seed), CATEGORY_ID[category], _natural("index", index)])


class Recipe:
    """Versioned JSON interchange for the frozen recipe dataclasses."""
    category: ClassVar[str]

    def to_dict(self) -> dict:
        return {"category": self.category, "generator_version": GENERATOR_VERSION, **asdict(self)}

    @classmethod
    def from_dict(cls, data: Mapping) -> Recipe:
        from . import _recipe_type

        fields = dict(data)
        if fields.pop("generator_version", None) != GENERATOR_VERSION:
            raise ValueError(f"Expected generator_version {GENERATOR_VERSION!r}")
        category = fields.pop("category", None)
        if cls is not Recipe and category != cls.category:
            raise ValueError(f"Expected category {cls.category!r}")
        return _recipe_type(category)._from_fields(fields)

    @classmethod
    def _from_fields(cls, fields):
        return cls(**fields)


@dataclass(frozen=True)
class ProceduralInfo:
    """SI geometry facts in the object's base frame; aabb is (minimum, maximum).

    Inertia is about the COM in (xx, yy, zz, xy, xz, yz) order. Interior
    volume is in millilitres. Optional fields apply only to the indicated part.
    """
    category: str
    noun: str
    mass: float
    com: Vec3
    inertia: tuple[float, float, float, float, float, float]
    aabb: tuple[Vec3, Vec3]
    collider_count: int
    scour_face: str | None = None
    thickness: float | None = None
    foam_friction: float | None = None
    scour_friction: float | None = None
    rim_height: float | None = None
    rim_inner_radius: float | None = None
    floor_height: float | None = None
    floor_inner_radius: float | None = None
    interior_volume_ml: float | None = None
    handle_axis: Vec3 | None = None
    collider_tolerance: float | None = None
    # Inward allowance at a vessel wall, in metres: sag budget + padding.
    cavity_collider_offset: float | None = None
    cavity_collider_sag: float | None = None
    cavity_collider_padding: float | None = None
    metadata: dict = field(default_factory=dict, hash=False)


def metadata(recipe: Recipe, info: ProceduralInfo, description: str, *, tags=(), collider_note=None) -> dict:
    """Catalogue-style annotations for an inline asset (not a package manifest)."""
    data = dict(noun=info.noun, graspable=True, mass=info.mass,
                language_annotations=[info.noun, description], tags=sorted(set(tags) | {"procedural", info.noun}),
                procedural=recipe.to_dict())
    data["collider_note"] = collider_note
    return data


def _inertial(mass, com, tensor):
    return Inertial(float(mass), tuple(map(float, com)),
                    tuple(float(tensor[i, j]) for i, j in ((0, 0), (1, 1), (2, 2), (0, 1), (0, 2), (1, 2))),
                    source="computed")


def _tensor(second):
    # Convert the second moment ∫ rrᵀ dm to the inertia tensor about the same origin.
    return np.eye(3) * np.trace(second) - second


def mesh_inertial(mesh: TriangleMesh, density: float) -> Inertial:
    """Integrate an outward-wound closed solid. Use density=1 for volume.

    The signed tetrahedron (0,a,b,c) has mean s/4 and raw second moment
    (ssᵀ + aaᵀ + bbᵀ + ccᵀ)/20, s=a+b+c. The reference need not be inside.
    """
    points = np.asarray(mesh.vertices, dtype=float)
    if not mesh.faces or not isfinite(density) or density <= 0:
        raise ValueError("Expected a nonempty mesh and positive density")
    origin = (points.min(0) + points.max(0)) / 2
    corners = (points - origin)[np.asarray(mesh.faces)]
    a, b, c = corners.transpose(1, 0, 2)
    weights = np.einsum("ij,ij->i", a, np.cross(b, c)) * (density / 6)
    mass = weights.sum()
    if not isfinite(mass) or mass <= 0:
        raise ValueError("Expected positive signed volume; check mesh winding")
    s = a + b + c
    com = np.einsum("i,ij->j", weights, s) / (4 * mass)
    second = (np.einsum("i,ij,ik->jk", weights, s, s)
              + np.einsum("i,inj,ink->jk", weights, corners, corners)) / 20
    return _inertial(mass, origin + com, _tensor(second - mass * np.outer(com, com)))


def box_inertial(size: Vec3, density: float, center: Vec3 = (0., 0., 0.)) -> Inertial:
    """Uniform axis-aligned box, full side lengths in metres."""
    if not all(isfinite(x) and x > 0 for x in (*size, density)):
        raise ValueError("Box dimensions and density must be positive")
    mass = np.prod(size) * density
    return _inertial(mass, center, _tensor(np.diag(np.square(size)) * (mass / 12)))


def composite_inertial(parts: Iterable[Inertial]) -> Inertial:
    """Combine parts expressed in one link frame using the parallel-axis theorem."""
    parts = tuple(parts)
    if not parts or any(not isfinite(p.mass) or p.mass <= 0 for p in parts):
        raise ValueError("Expected one or more positive-mass parts")
    mass = sum(p.mass for p in parts)
    com = sum(p.mass * np.asarray(p.com) for p in parts) / mass
    inertia = np.zeros((3, 3))
    for part in parts:
        xx, yy, zz, xy, xz, yz = part.inertia
        inertia += ((xx, xy, xz), (xy, yy, yz), (xz, yz, zz))
        offset = np.asarray(part.com) - com
        inertia += part.mass * _tensor(np.outer(offset, offset))
    return _inertial(mass, com, inertia)


def convex_hull(points) -> TriangleMesh:
    """Compact outward triangles with stable vertex, winding and face order."""
    try:
        from scipy.spatial import ConvexHull, QhullError
    except ImportError as exc:
        raise ImportError("Convex hulls require pip install 'unienv-sim-collection[procedural]'") from exc

    xyz = np.asarray(points, dtype=float)
    if xyz.ndim != 2 or xyz.shape[1] != 3 or not np.isfinite(xyz).all():
        raise ValueError("Expected finite 3D hull points")
    # Normalize signed zero, but do not round the coordinates: a tiny
    # displacement out of a planar wall can turn interior points into
    # apparent extreme vertices and invalidate the planar fan.
    xyz = np.unique(xyz + 0., axis=0)
    try:
        hull = ConvexHull(xyz)
    except QhullError as exc:
        raise ValueError("Expected a non-degenerate 3D hull") from exc
    # Qhull may choose different diagonals on planar faces. Ignore those
    # diagonals: one outward fan per plane, rooted at the lowest kept index.
    keep = np.sort(hull.vertices)
    # Triangles from one Qhull facet have the exact same equation.
    # Rounding can join distinct, almost parallel planes at a single vertex.
    facets = {}
    for plane, triangle in zip(hull.equations, np.searchsorted(keep, hull.simplices)):
        facets.setdefault(tuple(plane), []).append(triangle.tolist())
    xyz = xyz[keep]
    faces = []
    group_sizes = []
    for plane, triangles in facets.items():
        ring = sorted({index for tri in triangles for index in tri})
        radial = xyz[ring] - xyz[ring].mean(axis=0)
        u = radial[0]
        v = np.cross(plane[:3], u)
        order = np.argsort(np.arctan2(radial @ v, radial @ u))
        order = np.roll(order, -order.argmin())
        boundary = [ring[i] for i in order]
        faces.extend((ring[0], a, b) for a, b in zip(boundary[1:], boundary[2:]))
        group_sizes.append(len(ring) - 2)

    def areas(triangles, sizes):
        # Use a consistent apex to minimise cancellation on thin triangles.
        corners = xyz[np.sort(triangles, axis=1)]
        a, b, c = corners.transpose(1, 0, 2)
        twice_area = np.linalg.norm(np.cross(b - a, c - a), axis=1)
        return .5 * np.add.reduceat(twice_area, np.cumsum([0, *sizes[:-1]]))

    original = areas([tri for group in facets.values() for tri in group], list(map(len, facets.values())))
    if not np.allclose(areas(faces, group_sizes), original, rtol=1e-9, atol=1e-18):
        raise ValueError("Canonical hull fan does not preserve facet area")
    return TriangleMesh(tuple(map(tuple, xyz.tolist())), tuple(sorted(faces)))


def quantize(vertices, grid=1e-7):
    """Snap final coordinates, not construction inputs. Normalize signed zero."""
    values = np.rint(np.asarray(vertices, dtype=float) / grid) * grid + 0.
    return tuple(map(tuple, values.tolist()))


def _significant(x):
    return float(f'{x:.10g}')


def _mass_properties(row):
    # Symmetry residues from signed tetrahedra scale with the body. Compare
    # products of inertia to the diagonal, not a fixed SI cutoff.
    threshold = 1e-9 * max(row.inertia[:3])
    return dict(mass=_significant(row.mass), com=quantize((row.com,))[0],
                inertia=tuple(0. if abs(x) < threshold else _significant(x) for x in row.inertia))


def quantize_info(info: ProceduralInfo) -> ProceduralInfo:
    """Report the same final coordinates and inertial as the inline IR."""
    heights = {key: quantize(((value,),))[0][0] for key in ('thickness', 'rim_height', 'floor_height')
               if (value := getattr(info, key)) is not None}
    return replace(info, **_mass_properties(info), aabb=quantize(info.aabb), **heights)


def _pose(pose):
    q = np.asarray(pose.quat)
    return replace(pose, position=quantize((pose.position,))[0],
                   quat=quantize((q / np.linalg.norm(q),), 1e-9)[0])


def _corners(rows):
    if not rows:
        return ()
    values = quantize(np.asarray(rows).reshape(-1, len(rows[0][0])))
    return tuple(zip(values[::3], values[1::3], values[2::3]))


def _geom(geom):
    shape = geom.geometry
    if isinstance(shape, TriangleMesh):
        shape = replace(shape, vertices=quantize(shape.vertices), normals=_corners(shape.normals),
                        texcoords=_corners(shape.texcoords))
    elif isinstance(shape, Capsule):
        shape = replace(shape, radius=_significant(shape.radius), length=_significant(shape.length))
    elif isinstance(shape, Box):
        shape = replace(shape, size=tuple(map(_significant, shape.size)))
    return replace(geom, geometry=shape, origin=_pose(geom.origin))


def quantize_ir(ir: AssetIR) -> AssetIR:
    """Canonicalize final generated geometry after meshing and mass integration.

    Vectorized trigonometry can vary by a few ulps between CPU dispatch paths.
    All per-corner attributes must use the same precision contract as vertices.
    """
    links = []
    for link in ir.links:
        inertial = replace(link.inertial, **_mass_properties(link.inertial))
        links.append(replace(link, inertial=inertial, visuals=tuple(map(_geom, link.visuals)),
                             collisions=tuple(map(_geom, link.collisions))))
    return replace(ir, links=tuple(links), frames=tuple(replace(f, origin=_pose(f.origin)) for f in ir.frames))
