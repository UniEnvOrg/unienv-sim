"""Exterior and opening witnesses for collider fitting. All coordinates here are mm."""

from dataclasses import dataclass
from itertools import combinations

import numpy as np
from scipy import ndimage
from scipy.sparse.csgraph import minimum_spanning_tree
from scipy.spatial import ConvexHull


@dataclass(frozen=True)
class Quality:
    """Worst surface errors and open seam in mm, through-hole clear fractions, witness pairs in mm."""

    missing: float
    excess: float
    gap: float
    openings: tuple[float, ...]
    pieces: int
    witnesses: dict[str, list]

    @property
    def worst(self) -> float:
        return max(self.missing, self.excess)


def hull_mesh(points):
    """Triangulate with the outward winding required by signed surface comparisons."""
    import trimesh

    hull = ConvexHull(points)
    faces = hull.simplices.copy()
    a, b, c = points[faces].transpose(1, 0, 2)
    reverse = (np.cross(b - a, c - a) * hull.equations[:, :3]).sum(1) < 0
    faces[reverse] = faces[reverse, ::-1]
    return trimesh.Trimesh(points, faces, process=False), hull.equations


def ray_scene(mesh):
    import open3d as o3d

    scene = o3d.t.geometry.RaycastingScene(nthreads=1)
    scene.add_triangles(mesh.vertices.astype(np.float32), mesh.faces.astype(np.uint32))
    return scene


def axes(mesh):
    # Exact surface-area moments, independent of the density of triangulation.
    triangles = mesh.triangles - mesh.centroid
    sums = triangles.sum(1)
    weights = mesh.area_faces / mesh.area
    moments = (sums.T * weights) @ sums + sum(
        (v.T * weights) @ v for v in triangles.transpose(1, 0, 2)
    )
    return np.vstack([np.eye(3), np.linalg.eigh(moments)[1].T[::-1]])


def _openings(scene, mesh, direction):
    """Return rays in bounded silhouette holes fitting a tool wider than 3 mm."""
    pixel = 1.0 if mesh.extents.max() > 1000 else 0.5
    u = np.cross(direction, np.eye(3)[abs(direction).argmin()])
    u /= np.linalg.norm(u)
    v = np.cross(direction, u)
    bounds = mesh.vertices @ np.array([u, v, direction]).T
    mid = (bounds.min(0) + bounds.max(0)) / 2
    width, height = np.ceil(np.ptp(bounds, axis=0)[:2] / pixel).astype(int) + 20
    # Stagger the grid away from exact edges on axis-aligned CAD meshes.
    origin = (
        (mid[0] - (width * 0.5 - 0.401) * pixel) * u
        + (mid[1] - (height * 0.5 - 0.607) * pixel) * v
        + (bounds[:, 2].min() - max(100, mesh.scale)) * direction
    )

    def rays(y, x):
        starts = origin + pixel * (x[..., None] * u + y[..., None] * v)
        return np.concatenate((starts, np.broadcast_to(direction, starts.shape)), axis=-1).astype(
            "f"
        )

    mask = np.zeros((height, width), bool)
    for y in range(0, height, 192):
        grid = np.mgrid[y : min(y + 192, height), :width]
        mask[y : y + 192] = np.isfinite(scene.cast_rays(rays(*grid), nthreads=1)["t_hit"].numpy())
    labels, _ = ndimage.label(ndimage.binary_fill_holes(mask) & ~mask)
    for label, region in enumerate(ndimage.find_objects(labels), 1):
        hole = labels[region] == label
        if hole.sum() * pixel**2 < 5 or min(hole.shape) * pixel < 2:
            continue
        if (ndimage.distance_transform_edt(np.pad(hole, 1)).max() * 2 - 1) * pixel > 3:
            y, x = np.nonzero(hole)
            yield rays(y + region[0].start, x + region[1].start)


class _Exterior:
    """Reachable centres of a 3 mm probe. Unlike parity, works on overlapping solids."""

    def __init__(self, mesh):
        import open3d as o3d

        pitch = float(
            np.clip(np.ceil(((mesh.extents + 30).prod() / 32e6) ** (1 / 3) * 4) / 4, 1, 1.5)
        )
        origin = mesh.bounds[0] - 14.356 * pitch
        size = np.ceil(mesh.extents / pitch + 30).astype(int)
        if size.prod() > 450_000_000:
            raise ValueError("Visual too large for the reachability grid")
        grid = o3d.geometry.VoxelGrid.create_from_triangle_mesh_within_bounds(
            o3d.geometry.TriangleMesh(
                o3d.utility.Vector3dVector(mesh.vertices),
                o3d.utility.Vector3iVector(mesh.faces),
            ),
            pitch,
            origin,
            origin + size * pitch,
        )
        shell = np.zeros(size, bool)
        shell[tuple(np.asarray([voxel.grid_index for voxel in grid.get_voxels()]).T)] = True
        del grid
        # The distance transform's working set is much larger than the final mask.
        # A halo of one probe radius suffices when processing slabs independently.
        blocked = np.zeros_like(shell)
        halo = int(np.ceil(3 / pitch)) + 2
        for first in range(0, len(shell), 48):
            start = max(0, first - halo)
            section = shell[start : first + 48 + halo]
            if section.any():
                distance = ndimage.distance_transform_edt(~section)[
                    first - start : first - start + 48
                ]
                blocked[first : first + 48] = distance * pitch < 3 - 0.49 * pitch
        self.grid = ~ndimage.binary_fill_holes(blocked)
        self.origin = origin + 0.5 * pitch
        self.pitch = pitch

    def reached(self, centres):
        # A continuous rolling centre can be on any corner of its enclosing cell.
        cell = np.floor((centres - self.origin) / self.pitch).astype(int)
        cell = np.clip(cell, 0, np.array(self.grid.shape) - 2)
        result = np.zeros(len(cell), bool)
        for corner in np.ndindex(2, 2, 2):
            result |= self.grid[tuple((cell + corner).T)]
        return result


def _sample(mesh, seed):
    import trimesh

    points, faces = trimesh.sample.sample_surface(mesh, 25000, seed=seed)
    centres = mesh.triangles_center
    ids = (
        np.arange(len(centres))
        if len(centres) <= 30000
        else np.random.default_rng(seed).choice(len(centres), 30000, replace=False)
    )
    return (
        np.vstack([points, centres[ids], mesh.vertices]),
        np.vstack([mesh.face_normals[faces], mesh.face_normals[ids], mesh.vertex_normals]),
    )


def _depth(points, hulls):
    """Negative inside the union: use the deepest containing piece, not internal faces."""
    result = np.full(len(points), np.inf)
    for mesh, planes in hulls:
        lo, hi = mesh.bounds
        nearby = np.flatnonzero(((lo - 0.001 <= points) & (points <= hi + 0.001)).all(1))
        for start in range(0, len(nearby), 2048):
            ids = nearby[start : start + 2048]
            result[ids] = np.minimum(
                result[ids], (points[ids] @ planes[:, :3].T + planes[:, 3]).max(1)
            )
    return result


def numbers(values):
    return " ".join(f"{x:.10g}" for x in np.asarray(values).ravel())


def mesh_xml(pieces):
    assets = "".join(
        f'<mesh name="p{i}" inertia="shell" vertex="{numbers(v)}"/>' for i, v in enumerate(pieces)
    )
    geoms = "".join(f'<geom type="mesh" mesh="p{i}"/>' for i in range(len(pieces)))
    return f"<asset>{assets}</asset>", geoms


def _gap(pieces):
    """Bottleneck distance needed to connect all pieces; inputs in metres."""
    if len(pieces) == 1:
        return 0.0, []
    import mujoco as mj

    assets, geoms = mesh_xml(pieces)
    model = mj.MjModel.from_xml_string(
        f'<mujoco><option ccd_tolerance="1e-12"/>{assets}<worldbody>{geoms}</worldbody></mujoco>'
    )
    data = mj.MjData(model)
    mj.mj_forward(model, data)
    distances = np.zeros((len(pieces), len(pieces)))
    ends = np.zeros(6)
    pairs = {}
    for i, j in combinations(range(len(pieces)), 2):
        # Zero in a sparse graph means no edge.
        distances[i, j] = max(1e-7, 1000 * mj.mj_geomDistance(model, data, i, j, 10.0, ends))
        pairs[i, j] = (ends.reshape(2, 3) * 1000).tolist()
    tree = minimum_spanning_tree(distances).toarray()
    return float(tree.max()), pairs[np.unravel_index(tree.argmax(), tree.shape)]


class Surface:
    """Cache only the visual side for the lifetime of a fit."""

    def __init__(self, visual):
        import trimesh

        self.mesh = trimesh.Trimesh(visual.vertices * 1000, visual.faces, process=False)
        self.scene = ray_scene(self.mesh)
        self.exterior = _Exterior(self.mesh)
        points, normals = _sample(self.mesh, 329)
        centres = points + 3 * normals
        clear = self.scene.compute_distance(centres.astype("f"), nthreads=1).numpy() >= 2.995
        self.points = points[clear & self.exterior.reached(centres)]
        if not len(self.points):
            raise ValueError("No accessible visual surface")
        self.rays = [r for d in axes(self.mesh) for r in _openings(self.scene, self.mesh, d)]

    def score(self, pieces):
        import trimesh

        hulls = [hull_mesh(v * 1000) for v in pieces]
        mesh = trimesh.util.concatenate([m for m, _ in hulls])
        scene = ray_scene(mesh)
        # Visual to collider: distance outside, penetration into convex pieces inside.
        p = self.points
        nearest = scene.compute_closest_points(p.astype("f"), nthreads=1)["points"].numpy()
        error = np.linalg.norm(p - nearest, axis=1)
        depth = _depth(p, hulls)
        error[depth < 0] = depth[depth < 0]
        # Reverse direction catches bridges. Ignore internal joins and nearest
        # visual witnesses in sealed cavities (e.g. the dropper in a bottle).
        points, normals = _sample(mesh, 874)
        outer = _depth(points, hulls) > -0.002
        points = points[outer]
        centres = points + 3 * normals[outer]
        hits = self.scene.compute_closest_points(points.astype("f"), nthreads=1)
        visual = hits["points"].numpy().astype(float)
        normal = hits["primitive_normals"].numpy()
        keep = scene.compute_distance(centres.astype("f"), nthreads=1).numpy() >= 2.995
        keep &= _depth(centres, hulls) > -0.002
        keep &= self.exterior.reached(visual + 3 * normal)
        delta = points - visual
        reverse = np.linalg.norm(delta, axis=1)
        reverse[(delta * normal).sum(1) < 0] *= -1
        signed = np.r_[error, -reverse[keep]]
        witnesses = np.stack(
            [np.vstack([p, visual[keep]]), np.vstack([nearest, points[keep]])], axis=1
        )
        gap, pair = _gap(pieces)
        openings = tuple(
            float(np.mean(np.isinf(scene.cast_rays(r, nthreads=1)["t_hit"].numpy())))
            for r in self.rays
        )
        return Quality(
            max(0.0, float(signed.max())),
            max(0.0, float(-signed.min())),
            gap,
            openings,
            len(pieces),
            {
                "missing": witnesses[signed.argmax()].tolist(),
                "excess": witnesses[signed.argmin()].tolist(),
                "gap": pair,
            },
        )
