"""Parallel-jaw candidates from canonical collision surfaces, without a simulator."""
from dataclasses import dataclass
from hashlib import sha256
from math import isfinite
from types import SimpleNamespace

import numpy as np  # host-only mesh I/O, ray acceleration, and irregular geometric queries
from unienv_sim.assets._kinematics import compose, matrix, quaternion, rotation
from unienv_sim.assets.exporters._mesh import geometry
from unienv_sim.assets.ir import Box, Capsule, Cylinder, Plane
from unienv_sim.state.kinematics import link_pose_map

from .base import GraspSet

CONTACT_INSET = .01
WIDTH_MARGIN = .01
MIN_WIDTH = .0005


def _mesh(ir, scale):
    import trimesh

    # Reuse the exporter decoder (mesh references, native scales and glTF Y-up).
    # It only needs these two members for finite supported IR geometry.
    def fail(code, detail, **context):
        return ValueError(f"Cannot generate grasps for {ir.name!r}: {code}: {detail} ({context.get('element', '')})")

    source = SimpleNamespace(ir=ir, fail=fail)
    poses = link_pose_map(ir)
    shapes = [g for link in ir.links for g in link.collisions]
    parts = []
    for link in ir.links:
        for geom in link.collisions:
            if isinstance(geom.geometry, Plane):
                continue
            transform = matrix(compose(poses[link.name], geom.origin))
            shape = geom.geometry
            if isinstance(shape, Capsule):
                # Fixed rings for the IR capsule: trimesh.creation.capsule has
                # changed how it counts latitude rings between releases.
                angle = np.linspace(0., np.pi / 2., 9)
                r = shape.radius * np.sin(angle)
                z = shape.length / 2 + shape.radius * np.cos(angle)
                profile = np.column_stack((np.r_[r, r[::-1]], np.r_[-z, z[::-1]]))
                native = (trimesh.creation.revolve(profile, sections=32),)
            else:
                native = geometry(source, shape)
            parts.extend(part.apply_transform(transform) for part in native)
    primitive = None
    if len(shapes) == 1 and isinstance(shape := shapes[0].geometry, (Box, Capsule, Cylinder)):
        collision = shapes[0]
        link = next(link for link in ir.links if link.collisions)
        pose = compose(poses[link.name], collision.origin)
        dims = shape.size if isinstance(shape, Box) else (
            2 * shape.radius, 2 * shape.radius, shape.length + (2 * shape.radius if isinstance(shape, Capsule) else 0.))
        primitive = (np.asarray(pose.position), dims, pose.quat)
    if not parts:
        return None, primitive, False
    mesh = trimesh.util.concatenate(parts)
    # Stable triangle order for seeded sampling and deterministic edge ties.
    vertices, indices = np.unique(np.round(mesh.vertices * scale, 12) + 0., axis=0, return_inverse=True)
    faces = indices[mesh.faces]
    faces = np.take_along_axis(faces, (faces.argmin(axis=1)[:, None] + np.arange(3)) % 3, axis=1)
    mesh = trimesh.Trimesh(vertices=vertices, faces=np.unique(faces, axis=0), process=False)
    return mesh, primitive, len(shapes) == 1 and isinstance(shapes[0].geometry, Box)


def _pack(position=(), approach=(), opening=(), width=(), quality=()):
    columns = tuple((np.round(np.asarray(x, dtype=float), 9) + 0.).astype(np.float32).reshape(-1, 3)
                    for x in (position, approach, opening))
    return GraspSet(*columns, np.round(np.asarray(width, dtype=float), 9).astype(np.float32), np.asarray(quality, dtype=np.float32))


def _box(bounds, scale, gripper, down):
    center, dims, q = bounds
    center, dims, frame = np.asarray(center) * scale, np.asarray(dims) * scale, rotation(q)
    pos, approach, opening, widths = [], [], [], []
    for i, width in enumerate(dims):
        if not MIN_WIDTH <= width < gripper.width - WIDTH_MARGIN:
            continue
        for j in range(3):
            if i == j or dims[j] <= 0:
                continue
            for sign in (1, -1):
                a = sign * frame[:, j]
                offset = dims[j] * .5 - min(gripper.depth, dims[j] * .5)
                # Preserve the legacy top-entry correction: a downward
                # approach starts below the top, not deep inside a tall box.
                p = center + (-offset if a @ down > .5 else offset) * a
                for roll in (1, -1):
                    pos.append(p)
                    approach.append(a)
                    opening.append(roll * frame[:, i])
                    widths.append(width)
    return _pack(pos, approach, opening, widths, np.zeros(len(widths)))


@dataclass(frozen=True)
class GeometryGraspProvider:
    """Deterministic antipodal rays, clearance/recontact and legacy box entries.

    An S2 entry marked non-graspable yields no candidates, regardless of width.
    For non-box objects the OBB is a fallback when the antipodal pass is empty.
    Set ``bbox_min_fill_ratio=.6`` to also append OBB grasps to sufficiently
    box-like objects, matching the legacy provider's optional box proposals.
    Articulated geometry is evaluated at the reference configuration.
    """
    samples: int = 1000
    clearance_samples: int = 4000
    bbox_min_fill_ratio: float | None = None

    def __post_init__(self):
        if (type(self.samples) is not int or self.samples < 1 or type(self.clearance_samples) is not int
                or self.clearance_samples < 1 or
                (self.bbox_min_fill_ratio is not None and not 0 <= self.bbox_min_fill_ratio <= 1)):
            raise ValueError("Grasp sampling requires positive sample counts and a fill ratio in [0, 1]")

    @property
    def key(self):
        return f"geometry-v5:{self.samples}:{self.clearance_samples}:{self.bbox_min_fill_ratio}"

    def candidates(self, asset, scale, gripper, *, entry=None):
        import trimesh

        if not isfinite(scale) or scale <= 0:
            raise ValueError("Grasp scale must be finite and positive")
        if (entry is not None and not entry.graspable) or gripper.width - WIDTH_MARGIN <= MIN_WIDTH:
            return _pack()
        ir = asset.ir
        mesh, primitive, box = _mesh(ir, scale)
        if mesh is None or not mesh.area > 0:
            return _pack()
        standing = entry.standing[0].quat if entry is not None and entry.standing else (1., 0., 0., 0.)
        down = -rotation(standing)[2]
        if not box:
            # Only the canonical scaled collision surface drives sampling.
            # Derived inertials or other unrelated IR fields can differ for a
            # previously loaded Asset and a fresh import of the same surface.
            digest = sha256(np.asarray(mesh.vertices, dtype='<f8').tobytes())
            digest.update(np.asarray(mesh.faces, dtype='<i8').tobytes())
            sampled = self._antipodal(mesh, down, gripper, int.from_bytes(digest.digest()[:8], 'big'))
            if len(sampled.width) and self.bbox_min_fill_ratio is None:
                return sampled
        if entry is not None and entry.obb is not None:
            bounds, bounds_scale = entry.obb, scale
        elif primitive is not None:
            bounds, bounds_scale = primitive, scale
        else:
            # Oriented bounds are already in scaled metres. Fix the principal
            # axes for authored boxes via the collision mesh's OBB transform.
            try:
                transform, extents = trimesh.bounds.oriented_bounds(mesh, ordered=True)
            except ValueError:
                return sampled  # no box proposals from a degenerate bound
            frame = np.linalg.inv(transform)
            bounds, bounds_scale = (frame[:3, 3], extents, quaternion(frame[:3, :3])), 1.
        bbox = _box(bounds, bounds_scale, gripper, down)
        if box or not len(sampled.width):
            return bbox
        volume = float(np.prod(bounds[1])) * bounds_scale**3
        if volume <= 0 or abs(mesh.volume) / volume < self.bbox_min_fill_ratio:
            return sampled
        return GraspSet(*(np.concatenate((getattr(sampled, key), getattr(bbox, key)))
                          for key in GraspSet.__dataclass_fields__))

    def _antipodal(self, mesh, down, gripper, seed):
        import trimesh

        points, faces = trimesh.sample.sample_surface(mesh, self.samples, seed=seed)
        normals = mesh.face_normals[faces]
        origins = points - 1e-6 * normals
        # The triangle intersector keeps edge ties when locations are not
        # requested. Compute their distances from the hit planes, then choose
        # the nearest forward triangle with canonical face order as tiebreaker.
        intersector = trimesh.ray.ray_triangle.RayMeshIntersector(mesh)
        triangles, rays = intersector.intersects_id(origins, -normals, multiple_hits=True)
        plane_normal = mesh.face_normals[triangles]
        direction = -normals[rays]
        numerator = np.sum((mesh.triangles[triangles, 0] - origins[rays]) * plane_normal, axis=-1)
        denominator = np.sum(direction * plane_normal, axis=-1)
        distance = np.divide(numerator, denominator, out=np.zeros_like(numerator), where=denominator != 0.)
        kept = distance > 1e-8
        rays, triangles, distance = rays[kept], triangles[kept], distance[kept]
        if not len(rays):
            return _pack()
        order = np.lexsort((triangles, np.round(distance, 10), rays))
        _, first = np.unique(rays[order], return_index=True)
        keep = order[first]
        rays, triangles = rays[keep], triangles[keep]
        ends = np.round(origins[rays] - distance[keep, None] * normals[rays], 12)
        start, n0, n1 = points[rays], normals[rays], mesh.face_normals[triangles]
        width = np.linalg.norm(ends - start, axis=-1)
        max_width = gripper.width - WIDTH_MARGIN
        fit = ((width >= MIN_WIDTH) & (width <= max_width) &
               (np.sum(n0*n1, axis=-1) <= -np.cos(np.deg2rad(20))))
        mid, closing = (start[fit] + ends[fit]) * .5, n1[fit] - n0[fit]
        closing /= np.linalg.norm(closing, axis=-1, keepdims=True)
        feasible = np.abs(closing @ down) <= np.sin(np.deg2rad(60)) + 1e-9
        mid, closing = mid[feasible], closing[feasible]
        selected = _spread_pairs(mid, closing, .01, 128, np.random.default_rng(seed))
        if not len(selected):
            return _pack()
        mid, closing = mid[selected], closing[selected]
        approach, keep = _approaches(closing, down, (-60., -30., 0., 30., 60.), 60.)
        pair, tilt = np.nonzero(keep)
        approach, opening = approach[pair, tilt], closing[pair]
        tip = mid[pair] + CONTACT_INSET * approach
        level, jaws, lifted = _levelled(mid, closing, down, mesh.vertices, rest_clearance=.007,
                                         contact_inset=CONTACT_INSET)
        approach, opening, tip = (np.concatenate((a, b)) for a, b in zip((approach, opening, tip), (level, jaws, lifted)))
        cloud, ids = trimesh.sample.sample_surface(mesh, self.clearance_samples, seed=seed + 1)
        tip, clear = _clear_or_slide(cloud, tip, approach, opening, gripper_width=gripper.width,
                                     gripper_depth=gripper.depth, finger_width=gripper.finger_width,
                                     finger_thickness=gripper.finger_thickness)
        radius = 1.5 * np.sqrt(mesh.area / self.clearance_samples)
        contact, width = _closes_on_surface(cloud, mesh.face_normals[ids], tip - CONTACT_INSET * approach,
                                             approach, opening, radius, np.cos(np.deg2rad(15)), MIN_WIDTH, max_width)
        ok = clear & contact
        p, a, o = (np.repeat(x[ok], 2, axis=0) for x in (tip, approach, opening))
        o[1::2] *= -1  # same contact, two wrist rolls
        return _pack(p, a, o, np.repeat(width[ok], 2), np.zeros(len(p)))


# Coverage, upright tilts and sampled clearance below are adapted from the
# Apache-2.0 UniEnv Genesis MeshObject provider.
def _spread_pairs(
    midpoints: np.ndarray,
    axes: np.ndarray,
    voxel_size: float,
    max_pairs: int,
    np_rng: np.random.Generator,
) -> np.ndarray:
    """Indices of at most ``max_pairs`` pairs spread over the object.

    One pair per (midpoint voxel, ~30° closing-direction bin) bucket, chosen at
    random within the bucket; then a random subset of the buckets.
    """
    if len(midpoints) == 0:
        return np.zeros(0, dtype=np.int64)
    # Sign-canonical closing direction: its largest component positive.
    dominant = np.abs(axes).argmax(axis=-1)
    sign = np.sign(axes[np.arange(len(axes)), dominant])
    direction_bin = np.round(axes * sign[:, None] * 2.0).astype(np.int64)
    voxel = np.floor(np.round(midpoints / voxel_size, 9)).astype(np.int64)
    buckets = np.concatenate([voxel, direction_bin], axis=-1)
    order = np_rng.permutation(len(midpoints))
    _, first = np.unique(buckets[order], axis=0, return_index=True)
    chosen = order[first]
    if len(chosen) > max_pairs:
        chosen = np_rng.choice(chosen, size=max_pairs, replace=False)
    return np.sort(chosen)


def _approaches(
    closing: np.ndarray,
    down: np.ndarray,
    tilts_deg: tuple[float, ...],
    max_tilt_deg: float,
) -> tuple[np.ndarray, np.ndarray]:
    """Approach directions ``(P, K, 3)`` perpendicular to each closing axis.

    Rotated by ``tilts_deg`` about the closing axis from its most downward
    perpendicular (any perpendicular when the axis is vertical); the mask
    ``(P, K)`` marks the ones within ``max_tilt_deg`` of ``down``.
    """
    u = down[None, :] - (closing @ down)[:, None] * closing
    vertical = np.linalg.norm(u, axis=-1) < 1e-3
    if vertical.any():
        helper = np.where(np.abs(closing[vertical, :1]) < 0.9, [[1.0, 0.0, 0.0]], [[0.0, 1.0, 0.0]])
        u[vertical] = helper - (closing[vertical] * helper).sum(-1, keepdims=True) * closing[vertical]
    u /= np.linalg.norm(u, axis=-1, keepdims=True)
    v = np.cross(closing, u)
    tilts = np.radians(np.asarray(tilts_deg, dtype=float))
    approach = (
        np.cos(tilts)[None, :, None] * u[:, None, :]
        + np.sin(tilts)[None, :, None] * v[:, None, :]
    )
    within = approach @ down >= np.cos(np.radians(max_tilt_deg)) - 1e-9
    return approach, within


def _levelled(
    midpoints: np.ndarray,
    closing: np.ndarray,
    down: np.ndarray,
    vertices: np.ndarray,
    *,
    rest_clearance: float,
    contact_inset: float,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Clean top-down variants of the pairs: ``(approach, opening, fingertip)``.

    The approach is ``down``, the closing axis is made horizontal (pairs whose
    axis is near-vertical are skipped), and the grasp is lifted so the
    fingertips sit ``rest_clearance`` above the resting plane — the mesh's
    lowest point along ``-down``.  A vertical approach with a horizontal closing
    axis keeps every finger corner at fingertip height.  Variants identical to
    an existing straight-down candidate (horizontal pair, no lift) are left out.
    """
    up = -down
    horizontal = closing - (closing @ down)[:, None] * down
    norm = np.linalg.norm(horizontal, axis=-1)
    keep = norm > 0.3
    horizontal = horizontal[keep] / norm[keep, None]
    fingertip = midpoints[keep] + contact_inset * down
    rest = float((np.asarray(vertices) @ up).min())
    lift = np.clip(rest + rest_clearance - fingertip @ up, 0.0, None)
    fingertip = fingertip + lift[:, None] * up
    new = (np.abs(closing[keep] @ down) > 1e-6) | (lift > 0.0)
    approach = np.broadcast_to(down, fingertip.shape)
    return approach[new].copy(), horizontal[new], fingertip[new]


def _gripper_frame(cloud, origin, approach, opening):
    """Cloud coordinates in each grasp frame: ``(s_a, |s_o|, |s_b|)``, each ``(C, M)``."""
    rel = cloud[None, :, :] - origin[:, None, :]
    lateral = np.cross(approach, opening)
    s_a = np.einsum("cmi,ci->cm", rel, approach)
    s_o = np.einsum("cmi,ci->cm", rel, opening)
    s_b = np.einsum("cmi,ci->cm", rel, lateral)
    return s_a, s_o, s_b


def _clear_or_slide(
    cloud: np.ndarray,
    fingertip: np.ndarray,
    approach: np.ndarray,
    opening: np.ndarray,
    *,
    gripper_width: float,
    gripper_depth: float,
    finger_width: float,
    finger_thickness: float,
) -> tuple[np.ndarray, np.ndarray]:
    """Self-collision check of the open gripper, sliding back to clear the palm.

    Returns the (possibly slid) fingertips and a mask of the collision-free
    grasps.  In each grasp frame, ``s_a`` runs along the approach (0 at the
    fingertip, negative toward the palm), ``s_o`` along the closing axis and
    ``s_b`` across the finger width.
    """
    half_open = gripper_width / 2.0
    reach = half_open + finger_thickness

    def blocked(tip):
        s_a, s_o, s_b = _gripper_frame(cloud, tip, approach, opening)
        s_o, s_b = np.abs(s_o), np.abs(s_b)
        behind = (s_b <= finger_width / 2.0) & (s_a <= 0.0)
        in_finger = behind & (s_o > half_open) & (s_o <= reach)
        in_palm = behind & (s_a < -gripper_depth) & (s_o <= reach)
        return in_finger, in_palm, s_a

    in_finger, in_palm, s_a = blocked(fingertip)
    # Slide back just past the deepest palm intrusion (+1 mm).
    intrusion = np.where(in_palm, -gripper_depth - s_a, 0.0).max(axis=-1)
    slide = np.where(intrusion > 0.0, intrusion + 1e-3, 0.0)
    slid = fingertip - slide[:, None] * approach
    in_finger, in_palm, _ = blocked(slid)
    clear = ~(in_finger | in_palm).any(axis=-1)
    return slid, clear


def _closes_on_surface(
    cloud: np.ndarray,
    cloud_normals: np.ndarray,
    contact_mid: np.ndarray,
    approach: np.ndarray,
    opening: np.ndarray,
    radius: float,
    cos_cone: float,
    min_width: float,
    max_width: float,
) -> tuple[np.ndarray, np.ndarray]:
    """Whether the jaws, closing along ``opening`` through ``contact_mid``, pinch surface.

    On each side the outermost cloud point within ``radius`` of the closing
    line (where that jaw touches first) must face outward within the friction
    cone, and the two contacts must be ``min_width`` .. ``max_width`` apart.
    """
    s_a, s_o, s_b = _gripper_frame(cloud, contact_mid, approach, opening)
    near = (np.abs(s_a) <= radius) & (np.abs(s_b) <= radius) & (np.abs(s_o) <= max_width / 2.0 + radius)
    facing = cloud_normals @ opening.T                                 # (M, C)
    ok = np.ones(len(contact_mid), dtype=bool)
    outer = np.zeros((2, len(contact_mid)))
    for side, sign in enumerate((1.0, -1.0)):
        on_side = near & (sign * s_o > 0.0)
        depth = np.where(on_side, sign * s_o, -np.inf)
        first = depth.argmax(axis=-1)
        rows = np.arange(len(contact_mid))
        found = on_side[rows, first]
        outward = sign * facing[first, rows] >= cos_cone
        ok &= found & outward
        outer[side] = depth[rows, first]
    width = outer[0] + outer[1]
    return ok & (width >= min_width) & (width <= max_width), width
