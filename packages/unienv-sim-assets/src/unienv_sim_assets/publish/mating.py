"""Mesh-section metrology for bolted mating faces, not a fabrication or strength check.

A caller selects the *visual* mesh, an approximate outward seating plane in
geom coordinates, an inward section (below chamfers), and a radius window to
separate fastener openings from the rim, dowels, and cable apertures. No bolt
centres or pitch circle are supplied. All positions/lengths are in metres.
"""
from __future__ import annotations

from dataclasses import dataclass
from types import SimpleNamespace

import numpy as np
from scipy.optimize import least_squares, linear_sum_assignment

from unienv_sim.assets._kinematics import matrix
from unienv_sim.assets.exporters._mesh import geometry
from unienv_sim.assets.ir import Mesh, TriangleMesh
from unienv_sim.state.kinematics import link_pose_map


@dataclass(frozen=True)
class Face:
    link: str
    visual: str
    plane: tuple[tuple[float, float, float], tuple[float, float, float]]  # (point, outward normal) in geom coordinates
    inset: float
    radius_range: tuple[float, float]
    profile: str = 'circle'  # 'circle' or 'slot' (straight capsule)
    plane_search: float = 0.0003


@dataclass(frozen=True)
class Opening:
    center: np.ndarray  # assembled coordinates, projected onto the seating plane
    radius: float  # bore or slot half width
    half_travel: np.ndarray  # vector from centre to one end of the slot centreline
    outline: np.ndarray  # measured tessellation, also on the seating plane
    fit_error: float  # RMS profile-fit residual


@dataclass(frozen=True)
class Pattern:
    normal: np.ndarray  # outward
    openings: tuple[Opening, ...]
    face_triangles: np.ndarray  # assembled triangles at the seating plane

    @property
    def centers(self):
        return np.stack([opening.center for opening in self.openings])

    @property
    def center(self):
        return self.centers.mean(axis=0)

    @property
    def pitch_diameter(self):
        """Mean pitch diameter about the centroid (exact for regular patterns)."""
        return 2 * float(np.linalg.norm(self.centers - self.center, axis=1).mean())


def _unit(vector):
    vector = np.asarray(vector, dtype=float)
    length = np.linalg.norm(vector)
    if not np.isfinite(length) or length == 0.:
        raise ValueError('Expected finite nonzero outward normal')
    return vector / length


def _basis(normal):
    seed = np.eye(3)[np.argmin(np.abs(normal))]
    u = _unit(seed - (seed @ normal) * normal)
    return np.column_stack((u, np.cross(normal, u)))


def _segment_distance(points, start, segment):
    denom = segment @ segment
    fraction = np.clip((points - start) @ segment / denom, 0., 1.) if denom else 0.
    return np.linalg.norm(points - start - np.asarray(fraction)[..., None] * segment, axis=-1)


def _profile(loop, kind):
    # Uniform arclength resampling prevents tessellation density from biasing the fit.
    arc = np.r_[0., np.cumsum(np.linalg.norm(np.diff(loop, axis=0), axis=1))]
    xy = np.stack([np.interp(np.linspace(0., arc[-1], 96, endpoint=False), arc, c) for c in loop.T], axis=1)
    origin = xy.mean(axis=0)
    scale = np.linalg.norm(xy - origin, axis=1).max()
    if scale <= 1e-9:
        return None
    xy = (xy - origin) / scale
    if kind == 'circle':
        c = np.linalg.lstsq(np.c_[2*xy, np.ones(len(xy))], (xy**2).sum(axis=1), rcond=None)[0][:2]
        radius = np.linalg.norm(xy - c, axis=1).mean()
        error = np.linalg.norm(xy - c, axis=1) - radius
        travel = np.zeros(2)
    else:
        _, _, axes = np.linalg.svd(xy, full_matrices=False)
        axis, cross = axes
        radius = np.ptp(xy @ cross) / 2
        half = max(0., np.ptp(xy @ axis) / 2 - radius)

        def direction(angle):
            return np.array([np.cos(angle), np.sin(angle)])

        def err(params):
            mid, rad, length, ang = params[:2], *params[2:]
            tip = length * direction(ang)
            return _segment_distance(xy, mid - tip, 2*tip) - rad

        fit = least_squares(err, (0., 0., radius, half, np.arctan2(axis[1], axis[0])),
                            bounds=([-2., -2., 0., 0., -np.inf], [2., 2., 2., 3., np.inf]), max_nfev=80)
        c, radius, half, angle = fit.x[:2], *fit.x[2:]
        if not fit.success or half < .1 * radius:
            return None  # do not classify an effectively circular opening as a slot
        travel, error = half * direction(angle), fit.fun
    return c * scale + origin, float(radius * scale), travel * scale, float(np.sqrt(np.mean(error**2)) * scale)


def extract(ir, face, *, poses=None):
    """Measure closed round bores or straight capsule slots and transform through assembled FK.

    Only loops internal to the selected mesh cross-section are accepted. Empty
    or unrepresented geometry raises ``ValueError`` rather than passing by default.
    """
    import trimesh

    if (face.profile not in {'circle', 'slot'} or not 0. < face.inset < np.inf
            or not 0. < face.radius_range[0] < face.radius_range[1] < np.inf
            or not 0. < face.plane_search < np.inf):
        raise ValueError('Invalid section selection')
    if poses is None:
        poses = link_pose_map(ir, ir.keyframes.get(ir.default_keyframe or 'home', {}))
    visual = next((g for link in ir.links if link.name == face.link
                   for g in link.visuals if g.name == face.visual), None)
    if visual is None or not isinstance(visual.geometry, (Mesh, TriangleMesh)):
        raise ValueError(f'Mating face requires a named visual triangle mesh: {face.link}/{face.visual}')
    mesh = trimesh.util.concatenate(geometry(SimpleNamespace(ir=ir), visual.geometry))
    mesh.merge_vertices(merge_tex=True, merge_norm=True)
    seed, outward = np.asarray(face.plane[0], dtype=float), _unit(face.plane[1])
    if seed.shape != (3,) or outward.shape != (3,) or not np.all(np.isfinite(seed)):
        raise ValueError('Expected finite 3D plane point and outward normal')
    tri = mesh.triangles
    # First select near-facing facets with similar normals, then use only a
    # coplanar layer. No inferred outer extremum (e.g. pilot) is used as datum.
    projected = (tri - seed) @ outward
    selection = (np.max(np.abs(projected), axis=1) <= face.plane_search) & (mesh.face_normals @ outward > .995)
    if not np.any(selection):
        raise ValueError('No outward seating facets near the nominated plane')
    candidates = np.flatnonzero(selection)
    idx = candidates[np.argmax(mesh.area_faces[candidates])]
    normal = mesh.face_normals[idx]
    point = tri[idx, 0]
    section_plane = point - normal * face.inset
    selected = selection & (np.max(np.abs((tri - point) @ normal), axis=1) < 1e-6)
    path = mesh.section(plane_origin=section_plane, plane_normal=normal)
    if path is None:
        raise ValueError('No material at the requested inward section')
    basis = _basis(normal)
    loops = [(poly - section_plane) @ basis for poly in path.discrete
             if len(poly) >= 9 and np.linalg.norm(poly[0] - poly[-1]) < 1e-7]
    # The outer contour and nested islands are not screw openings. Using odd
    # containment depth avoids relying on the winding chosen by the slicer.
    transform = matrix(poses[face.link]) @ matrix(visual.origin)

    def placed(p):
        return np.asarray(p) @ transform[:3, :3].T + transform[:3, 3]

    openings = []
    for i, loop in enumerate(loops):
        if sum(_inside(loop[0], other) for j, other in enumerate(loops) if j != i) % 2 != 1:
            continue
        fit = _profile(loop, face.profile)
        if fit is None:
            continue
        centre, radius, travel, error = fit
        if face.radius_range[0] <= radius <= face.radius_range[1] and error <= .035 * radius:
            openings.append(Opening(placed(point + basis @ centre), radius, transform[:3, :3] @ basis @ travel,
                                    placed(point + loop @ basis.T), error))
    if not openings:
        raise ValueError('No internal openings with the selected profile and radius at the chosen section')
    return Pattern(transform[:3, :3] @ normal, tuple(openings), placed(tri[selected]))


def _clocking(a, b):
    def rot(theta):
        s, c = np.sin(theta), np.cos(theta)
        return np.array([[c, -s], [s, c]])

    def assign(src):
        i, j = linear_sum_assignment(((src[:, None] - a[None])**2).sum(axis=2))
        return i, j

    # Hypothesise every pairing as an azimuth match, then solve globally for
    # unique hole associations and refine with the planar Procrustes angle.
    angles = np.arctan2(a[:, 1], a[:, 0])[None] - np.arctan2(b[:, 1], b[:, 0])[:, None]
    options = []
    for guess in angles.ravel():
        i, j = assign(b @ rot(guess).T)
        p, q = b[i], a[j]
        angle = np.arctan2(np.sum(p[:, 0]*q[:, 1] - p[:, 1]*q[:, 0]), np.sum(p*q))
        residual = float(np.sqrt(np.mean(np.sum((p @ rot(angle).T-q)**2, axis=1))))
        options.append((float(np.degrees(angle)), residual))
    best = min(row[1] for row in options)
    # Treat tessellation-scale differences as symmetric; collapse numerical
    # duplicates, including the periodic -180/180 seam.
    equivalent = sorted({round((angle + 180.) % 360. - 180., 4)
                         for angle, err in options if err <= best + 5e-6})
    return min(equivalent, key=lambda angle: (abs(angle), angle)), equivalent, best


def _inside(point, polygon):
    # Even-odd winding, skipping horizontal edges before dividing.
    a, b = polygon[:-1], polygon[1:]
    x, y = point
    mask = (a[:, 1] > y) != (b[:, 1] > y)
    a, b = a[mask], b[mask]
    return np.count_nonzero(x < a[:, 0] + (y-a[:, 1]) * (b[:, 0]-a[:, 0]) / (b[:, 1]-a[:, 1])) % 2 == 1


def _clearance(point, polygon):
    # Signed distance to the actual faceted opening, before subtracting the
    # fastener radius. Nominal capsule fits alone may overstate clearance.
    a, segments = polygon[:-1], np.diff(polygon, axis=0)
    lengths2 = np.einsum('ij,ij->i', segments, segments)
    offsets = point - a
    along = np.einsum('ij,ij->i', offsets, segments)
    fraction = np.divide(along, lengths2, out=np.zeros_like(along), where=lengths2 > 0.)
    distance = np.linalg.norm(offsets - np.clip(fraction, 0., 1.)[:, None]*segments, axis=1).min()
    return float(distance if _inside(point, polygon) else -distance)


def compare(flange, tool, *, fastener_radius):
    """Measure assembled offset, signed axial gap, tilt, best clocking and bolt clearance.

    Positive clock corrections rotate the tool about the flange's outward
    normal. Clearance refers to the actual section, not thread engagement or
    full solid contact; callers must apply appropriate dimensional tolerances.
    """
    if len(flange.openings) != len(tool.openings) or len(flange.openings) < 2:
        raise ValueError('Need the same number of identified fastener openings (at least two)')
    if not np.isfinite(fastener_radius) or fastener_radius <= 0.:
        raise ValueError('Expected positive fastener shank radius')
    basis = _basis(flange.normal)
    a = (flange.centers-flange.center) @ basis
    b = (tool.centers-tool.center) @ basis
    clock, equivalent, residual = _clocking(a, b)
    delta = tool.center - flange.center
    tilt = float(np.degrees(np.arctan2(np.linalg.norm(np.cross(flange.normal, tool.normal)),
                                      -flange.normal @ tool.normal)))
    normal_dot = tool.normal @ flange.normal
    if normal_dot >= -1e-8:
        raise ValueError('Mating faces must oppose each other')
    # Each flange bore axis intersects the tool plane at its actual assembled
    # location. Pair by best available aperture clearance, including slots.
    points = flange.centers + np.outer((tool.center-flange.centers) @ tool.normal / normal_dot, flange.normal)
    # Project along the bolt axis (not the tool normal). A round section of
    # the shank here corresponds to an ellipse in a tilted tool's surface.
    apertures = [(opening.outline-tool.center) @ basis for opening in tool.openings]
    clearances = np.array([[_clearance(p, ap)-fastener_radius for ap in apertures]
                           for p in (points-tool.center) @ basis])
    # Find the largest feasible minimum clearance, not just the smallest mean error.
    thresholds = np.unique(clearances)
    lo, hi = 0, len(thresholds)
    while hi-lo > 1:
        mid = (lo+hi)//2
        good = clearances >= thresholds[mid]
        i, j = linear_sum_assignment(~good)
        if good[i, j].all():
            lo = mid
        else:
            hi = mid
    i, j = linear_sum_assignment(clearances < thresholds[lo])
    return {
        'count': len(a), 'flange_pitch_m': flange.pitch_diameter, 'tool_pitch_m': tool.pitch_diameter,
        'in_plane_offset_m': float(np.linalg.norm(delta @ basis)), 'axial_gap_m': float(delta @ flange.normal),
        'tilt_deg': tilt, 'clock_correction_deg': clock, 'equivalent_clock_corrections_deg': equivalent,
        'best_clock_center_residual_m': residual, 'min_fastener_clearance_m': float(clearances[i, j].min()),
    }
