"""Open, turned vessels. +Z up from the underside, handles face +X.

The visual wall follows a normal offset, including on sloping profiles. Only
collision walls thinner than 2 mm are padded inwards. The base collider fills
the shallow recess under a ceramic foot. ``collider_tolerance`` reports the
shell approximation bound, including any relaxation for the piece budget.
"""
from __future__ import annotations

from dataclasses import dataclass, fields, replace
from math import atan2, cos, hypot, isfinite, pi, sin, sqrt
from typing import ClassVar

import numpy as np

from unienv_sim import Asset, Pose
from unienv_sim.assets.ir import (AssetIR, Capsule, CollisionGeom, ContactParams, Frame, Link,
                                  PBRMaterial, TriangleMesh)
from unienv_sim.physics.materials import MATERIALS
from ...scenes._table_parts import _batch
from ._common import (ProceduralInfo, Recipe, composite_inertial, convex_hull, mesh_inertial,
                      metadata, quantize, quantize_info, quantize_ir)


# Physical class, density, wall and solid bottom thickness intervals (SI).
_CERAMIC = ('ceramic', 'stoneware', 'porcelain')
_MATERIALS = {
    'ceramic': ('ceramic_tile', (2200, 2450), (.003, .0055), (.004, .008)),
    'stoneware': ('ceramic_tile', (2200, 2450), (.003, .0055), (.004, .008)),
    'porcelain': ('ceramic_tile', (2350, 2450), (.003, .0055), (.004, .008)),
    'plastic': ('abs', (900, 1000), (.0015, .003), (.0015, .003)),
    'melamine': ('laminate', (1500, 1500), (.0015, .003), (.0015, .003)),
    'stainless': ('steel', (7900, 7900), (.0008, .0015), (.0008, .0015)),
}
_COLORS = {
    'ivory': (.89, .82, .68), 'white': (.94, .93, .90), 'terracotta': (.58, .16, .067),
    'sage': (.30, .46, .31), 'jade': (.052, .32, .28), 'navy': (.029, .075, .19),
    'sky': (.26, .54, .74), 'charcoal': (.064, .061, .06), 'ochre': (.84, .44, .055),
    'rose': (.79, .36, .32), 'silver': (1., 1., 1.),
}


def _range(name, value, limits):
    if (isinstance(value, bool) or not isinstance(value, (float, int)) or not isfinite(value)
            or not limits[0] <= value <= limits[1]):
        raise ValueError(f'{name} must be in {limits}')


@dataclass(frozen=True)
class HandleRecipe:
    """Internal opening width and height, full elliptical section axes, metres."""
    shape: str = 'D'
    width: float = .024
    height: float = .042
    breadth: float = .010
    thickness: float = .006
    corner_radius: float = .012

    def __post_init__(self):
        if self.shape not in ('C', 'D'):
            raise ValueError('handle shape must be C or D')
        _range('width', self.width, (.018, .032))
        _range('height', self.height, (.035, .060))
        _range('breadth', self.breadth, (.006, .012))
        _range('thickness', self.thickness, (.004, min(.008, self.breadth)))
        _range('corner_radius', self.corner_radius, (max(.006, .75 * self.breadth), .015))


@dataclass(frozen=True)
class _VesselRecipe(Recipe):
    profile: str
    diameter: float
    height: float
    base_ratio: float
    wall: float
    base: float
    flare: float
    foot: bool
    material: str
    density: float
    color: str
    roughness: float
    two_tone: bool

    def __post_init__(self):
        cup = self.category == 'cup'
        profiles = ('taper', 'belly', 'tulip') if cup else ('conical', 'superellipse')
        if self.profile not in profiles or self.material not in _MATERIALS or self.color not in _COLORS:
            raise ValueError(f'Unknown {self.category} profile, material or color')
        if type(self.foot) is not bool or type(self.two_tone) is not bool:
            raise ValueError('foot and two_tone must be booleans')
        if self.foot and self.material not in _CERAMIC:
            raise ValueError('Only ceramics have a foot ring')
        if self.material == 'stainless' and (self.color != 'silver' or self.two_tone):
            raise ValueError('Brushed stainless must be untinted')
        _, density, wall, base = _MATERIALS[self.material]
        _range('diameter', self.diameter, (.045, .100) if cup else (.12, .22))
        _range('height', self.height, (.05, .13) if cup else (.3 * self.diameter, .5 * self.diameter))
        _range('base_ratio', self.base_ratio, (.65, 1.) if cup else (.3, .55))
        _range('wall', self.wall, wall)
        _range('base', self.base, base)
        if self.profile == 'superellipse' and self.base < self.wall:
            raise ValueError('A superellipse bottom must be at least as thick as its wall')
        _range('flare', self.flare, (0., .003))
        _range('density', self.density, density)
        _range('roughness', self.roughness, (.05, .25) if self.material in _CERAMIC else (.3, .6))


@dataclass(frozen=True)
class CupRecipe(_VesselRecipe):
    """Outer rim diameter and total height in metres. A handle makes a mug."""
    category: ClassVar[str] = 'cup'
    handle: HandleRecipe | None = None

    def __post_init__(self):
        super().__post_init__()
        if self.handle is not None:
            if not isinstance(self.handle, HandleRecipe):
                raise ValueError('handle must be a HandleRecipe or None')
            if self.handle.height + 2 * self.handle.thickness + .007 > self.height + 1e-12:
                raise ValueError('handle does not fit below rim')

    @classmethod
    def _from_fields(cls, fields):
        if fields.get('handle') is not None:
            fields['handle'] = HandleRecipe(**fields['handle'])
        return cls(**fields)


@dataclass(frozen=True)
class BowlRecipe(_VesselRecipe):
    """Outer rim diameter and total depth in metres; no handle."""
    category: ClassVar[str] = 'bowl'


def _sample(rng, cls, fixed):
    if unknown := fixed.keys() - {f.name for f in fields(cls)}:
        raise ValueError(f'Unknown {cls.category} fields: {sorted(unknown)}')
    data = dict(fixed)

    def pick(key, choices):
        if key not in data:
            if not choices:
                raise ValueError(f'No compatible {key}')
            data[key] = choices[rng.integers(len(choices))]
        return data[key]

    def draw(key, low, high):
        if key not in data:
            data[key] = float(rng.uniform(low, high))
        return data[key]

    candidates = [m for m, (_, densities, walls, bases) in _MATERIALS.items()
                  if (not fixed.get('foot') or m in _CERAMIC)
                  and (m != 'stainless' or not fixed.get('two_tone') and fixed.get('color', 'silver') == 'silver')
                  and all(lo <= fixed.get(key, lo) <= hi for key, (lo, hi) in (
                      ('density', densities), ('wall', walls), ('base', bases),
                      ('roughness', (.05, .25) if m in _CERAMIC else (.3, .6))))]
    material = pick('material', candidates)
    if material not in candidates:
        raise ValueError('Incompatible vessel material or fixed fields')
    ceramic = material in _CERAMIC
    _, density, wall, base = _MATERIALS[material]
    if cls is CupRecipe:
        pick('profile', ('taper', 'belly', 'tulip'))
        diameter = draw('diameter', .045, .100)
        h = data.get('handle')
        low = max(.05, h.height + 2 * h.thickness + .007) if isinstance(h, HandleRecipe) else .05
        height = draw('height', low, .13)
        draw('base_ratio', .65, 1.)
        if 'handle' not in data and rng.random() < .6:
            scale = min(1., diameter / .070, height / .070)
            section = rng.uniform(max(.004, .005 * scale), max(.004, min(.008 * scale, (height - .042) / 2)))
            tall = rng.uniform(.035, max(.035, min(.060, height - 2 * section - .007)))
            wide = rng.uniform(max(.006, .008 * scale, section), max(.006, .012 * scale))
            data['handle'] = HandleRecipe(('C', 'D')[rng.integers(2)], rng.uniform(.018, .030), tall, wide, section)
    else:
        lo, hi = .12, .22
        if 'height' in data:
            lo, hi = max(lo, 2 * data['height']), min(hi, data['height'] / .3)
        diameter = draw('diameter', lo, hi)
        draw('height', .3 * diameter, .5 * diameter)
        draw('base_ratio', .3, .55)
        pick('profile', ('conical', 'superellipse') if fixed.get('wall', wall[0]) <= fixed.get('base', base[1])
             else ('conical',))
    if data['profile'] == 'superellipse':
        wall = wall[0], min(wall[1], data.get('base', base[1]))
    t = draw('wall', *wall)
    draw('base', max(base[0], t) if data['profile'] == 'superellipse' else base[0], base[1])
    draw('density', *density)
    draw('roughness', *(.05, .25) if ceramic else (.3, .6))
    pick('color', ('silver',) if material == 'stainless' else tuple(_COLORS)[:-1])
    data.setdefault('foot', bool(ceramic and rng.random() < .55))
    data.setdefault('two_tone', bool(material != 'stainless' and rng.random() < .3))
    data.setdefault('flare', rng.uniform(0, .003) if rng.random() < .4 else 0.)
    if 'handle' not in fixed and (h := data.get('handle')) and h.shape == 'D':
        data['handle'] = replace(h, corner_radius=rng.uniform(max(.006, .75 * h.breadth), .015))
    return cls(**data)


def sample_cup_recipe(rng, **fixed) -> CupRecipe:
    return _sample(rng, CupRecipe, fixed)


def sample_bowl_recipe(rng, **fixed) -> BowlRecipe:
    return _sample(rng, BowlRecipe, fixed)


def _unit(v):
    return v / np.linalg.norm(v, axis=-1, keepdims=True)


def _arc(v):
    return np.r_[0., np.cumsum(np.linalg.norm(np.diff(v, axis=0), axis=1))]


@dataclass
class _Profile:
    outer: np.ndarray  # (radius, height) rows, bottom to lip on both sides
    inner: np.ndarray
    rim: np.ndarray
    underside: np.ndarray

    @property
    def outline(self):
        return np.vstack((self.underside, self.outer, self.rim[1:-1], self.inner[::-1], (0., self.inner[0, 1])))


def _profile(r):
    """Meridian in metres. Fit a tangent semicircle to the *specified* rim envelope."""
    radius, half = r.diameter / 2, r.wall / 2
    bottom = radius * r.base_ratio
    z0 = .0008 if r.foot else 0.
    s = np.linspace(0., 1., 25 if r.profile == 'superellipse' else 13)
    alpha = 0.
    for _ in range(10):
        # At a negatively sloped lip the outermost point is the tangent join.
        span = radius - half * (1 - cos(max(0., alpha))) - bottom - r.flare
        rise = r.height - half * (1 + sin(alpha)) - z0
        if r.profile == 'superellipse':
            theta = s * pi / 2
            x = bottom + span * np.sin(theta)
            z = z0 + rise * (1 - np.cos(theta))
            dx = span * np.cos(theta) * pi / 2
            dz = rise * np.sin(theta) * pi / 2
        else:
            bulge = {'belly': .0025, 'tulip': -.002}.get(r.profile, 0.)
            x = bottom + span * s + 4 * bulge * s * (1 - s)
            z = z0 + rise * s
            dx, dz = span + 4 * bulge * (1 - 2 * s), np.full_like(s, rise)
        x += r.flare * s**6
        dx += 6 * r.flare * s**5
        alpha = atan2(dx[-1], dz[-1])
    outer = np.column_stack((x, z))
    offset = outer - r.wall * _unit(np.column_stack((dz, -dx)))
    floor = z0 + r.base
    # Intersect the offset wall with the flat floor. A very thin conical
    # bottom can meet the extension of the first segment.
    i = max(1, np.searchsorted(offset[:, 1], floor + 1e-10))
    ax, az = offset[i - 1]
    bx, bz = offset[i]
    foot = ax + (bx - ax) * (floor - az) / (bz - az)
    inner = np.vstack(((foot, floor), offset[i:]))
    angle = np.r_[np.linspace(-alpha, pi / 2, 7), np.linspace(pi / 2, pi - alpha, 7)[1:]]
    rim = (outer[-1] + inner[-1]) / 2 + half * np.column_stack((np.cos(angle), np.sin(angle)))
    underside = [(0., z0)]
    if r.foot:
        underside.extend(((bottom - .006, z0), (bottom - .005, 0.),
                          (bottom - .002, 0.), (bottom - .001, z0)))
    return _Profile(outer, inner, rim, np.array(underside))


@dataclass
class _Surface:
    """One closed solid before splitting UV seams and batching materials."""
    points: np.ndarray
    faces: np.ndarray
    uv: np.ndarray
    normals: np.ndarray
    strips: np.ndarray

    def inertial(self, density):
        mesh = TriangleMesh(tuple(map(tuple, self.points.tolist())), tuple(map(tuple, self.faces.tolist())))
        return mesh_inertial(mesh, density)

    def visual(self, batch, select):
        # Bulk path for triangles entirely within one repeat. Reuse the
        # table's polygon splitter on texture boundaries only.
        faces, uv, normals = self.faces[select], self.uv[select], self.normals[select]
        coords = np.round(uv / batch.tile + batch.offset, 10)
        local = coords - np.floor(coords.mean(axis=1, keepdims=True))
        keep = ((local >= 0.) & (local <= 1.)).all(axis=(1, 2))
        for i in np.flatnonzero(~keep):
            batch.patch(self.points[faces[i]], uv[i], normals[i])
        points = self.points
        triangles = faces[keep]
        if batch.faces:
            triangles = np.vstack((triangles, np.asarray(batch.faces) + len(points)))
            points = np.vstack((points, batch.points))
        # Face-varying UVs: positions stay welded even at repeat boundaries.
        points, indices = np.unique(np.round(points[triangles.ravel()], 12), axis=0, return_inverse=True)
        batch.points = list(map(tuple, points.tolist()))
        batch.faces = list(map(tuple, indices.reshape(-1, 3).tolist()))
        batch.uv = [tuple(map(tuple, row)) for row in local[keep].tolist()] + batch.uv
        batch.normals = [tuple(map(tuple, row)) for row in normals[keep].tolist()] + batch.normals
        return batch.visual()


def _rings(points, normals, uv):
    """Join angular samples, closing both ends with single-vertex fans.

    Input includes both sides of the UV cut, and a collapsed ring at each
    pole. The indexing, not floating-point coordinate equality, seals them.
    """
    rows, cols = points.shape[:2]
    idx = np.arange(rows * cols).reshape(rows, cols)
    a, b = idx[:-1, :-1].ravel(), idx[1:, :-1].ravel()
    faces = np.vstack((np.column_stack((a, a + 1, b + 1)), np.column_stack((a, b + 1, b))))
    idx[:, -1] = idx[:, 0]
    idx[0, :] = 0
    idx[-1, :] = idx[-1, 0]
    mapped = idx.ravel()[faces]
    keep = np.all(np.diff(np.sort(mapped, axis=1)) != 0, axis=1)
    vertices, ids = np.unique(mapped[keep], return_inverse=True)
    f = faces[keep]
    return _Surface(points.reshape(-1, 3)[vertices], ids.reshape(-1, 3), uv.reshape(-1, 2)[f],
                    normals.reshape(-1, 3)[f], f[:, 0] // cols)


def _lathe(profile):
    p = profile.outline
    theta = np.linspace(-pi, pi, 65)
    radial = np.stack((np.cos(theta), np.sin(theta), np.zeros_like(theta)), axis=1)
    vertical = np.array([0., 0., 1.])
    tangent = _unit(np.diff(p, axis=0))
    dr, dz = _unit(np.vstack((tangent[0], tangent[:-1] + tangent[1:], tangent[-1]))).T
    points = p[:, 0, None, None] * radial + p[:, 1, None, None] * vertical
    normals = dz[:, None, None] * radial - dr[:, None, None] * vertical
    u = p[:, 0, None] * theta
    uv = np.stack((u, np.broadcast_to(_arc(p)[:, None], u.shape)), axis=2)
    return _rings(points, normals, uv)


def _handle(r, profile):
    """Rounded D or continuous C, with elliptical cross section and buried ends."""
    h = r.handle
    a, b = h.breadth / 2, h.thickness / 2
    grip = max(profile.outer[:, 0]) + h.width + b
    mid, extent = r.height / 2, h.height / 2 + b
    bend = h.corner_radius if h.shape == 'D' else min(extent, h.width * .85)
    rise = bend if h.shape == 'D' else extent
    alpha = np.linspace(0., pi / 2, 11)
    upper = np.stack((grip - bend + bend * np.sin(alpha), extent - rise + rise * np.cos(alpha)), axis=1)
    lower = upper[::-1] * (1, -1)
    path = np.vstack((upper, lower[1:] if rise == extent else lower))
    path[:, 1] += mid

    def wall(y, z):
        radius = np.interp(z, profile.outer[:, 1], profile.outer[:, 0])
        return np.sqrt(radius**2 - y**2) - .4 * r.wall

    path = np.vstack(((wall(0., mid + extent), mid + extent), path,
                      (wall(0., mid - extent), mid - extent)))
    # A fired-in root flares over the last ~6 mm. Keep the centreline
    # used for the capsules separate: the glaze fillet is visual only.
    centerline = path
    root = min(.006, .95 * (path[[1, -2], 0] - path[[0, -1], 0]).min())
    t = np.linspace(0., 1., 8, endpoint=False)
    step = np.column_stack((t * root, np.zeros_like(t)))
    path = np.vstack((path[0] + step, path[1:-1], path[-1] + step[::-1]))
    scale = 1 + .40 * (1 - t)**2
    scale = np.r_[scale, np.ones(len(centerline) - 2), scale[::-1]]
    dx, dz = _unit(np.gradient(path, axis=0)).T
    dx[[0, -1]], dz[[0, -1]] = (1., -1.), 0.
    theta = np.linspace(-pi, pi, 25)
    y = np.cos(theta)[:, None] * (0., 1., 0.)
    across = np.column_stack((-dz, np.zeros_like(dx), dx))[:, None, :] * np.sin(theta)[:, None]
    line = np.insert(path, 1, 0., axis=1)
    tube = line[:, None, :] + scale[:, None, None] * (a * y + b * across)
    # Conform the full flare to the sloped, curved wall, blending to the
    # straight tube without exposing a cap or crossing the inner wall.
    for i, factor in enumerate((1 - t)**2):
        for k in (i, -1 - i):
            yk, zk = tube[k, :, 1], tube[k, :, 2]
            tube[k, :, 0] += factor * (wall(yk, zk) - wall(0., path[k, 1]))
    circum = np.gradient(tube, axis=1)
    circum[:, 0] = circum[:, -1] = tube[:, 1] - tube[:, -2]
    normal = _unit(np.cross(circum, np.gradient(tube, axis=0)))
    points = np.concatenate((tube[:1] * 0 + line[0], tube, tube[-1:] * 0 + line[-1]))
    normals = np.concatenate((normal[:1] * 0 - (1., 0., 0.), normal, normal[-1:] * 0 - (1., 0., 0.)))
    u = _arc(tube[len(tube) // 2])
    uv = np.stack(np.broadcast_arrays(u, np.r_[0., _arc(path), _arc(path)[-1]][:, None]), axis=2)
    return _rings(points, normals, uv), centerline


def _bowl_partition(r, p):
    """Minimax convex wall approximation, allocating sectors separately per band.

    A horizontal floor needs almost no angular resolution. Near the lip,
    however, a broad vertical wall needs many sectors even for a short band.
    Search all contiguous bands of the sampled inner meridian, rather than
    choosing uniform cuts and then relaxing the whole shell to the rim error.
    """
    budget = 63  # plus one base prism
    target = max(.0015, .4 * r.wall)
    extra = max(0., .002 - r.wall)
    q = p.inner
    start = len(p.outer) - len(q)
    # Map each possible cut to its matching outer row. Where a thick
    # floor overhangs the base, include that flat annulus in the search.
    indices = np.arange(start, len(p.outer))
    indices[0] = 0
    if q[0, 0] > p.outer[0, 0] + .0001:
        q = np.vstack(((p.outer[0, 0], q[0, 1]), q))
        indices = np.r_[0, indices]
        indices[1] = max(start, 1)

    # Each pair (a, b) is one candidate band. For n sectors, projection
    # onto the sector bisector foreshortens radius by cos(pi/n) at the
    # two sides. Measure from the visual profile to that convex envelope
    # along the projected chord normal. Extremes occur at sample points;
    # no convex combination can extend further along that normal.
    m = len(q)
    a, b = np.triu_indices(m, 1)
    n = np.arange(6, budget + 1)
    c = np.cos(pi / n)
    dx, dz = (q[b] - q[a]).T
    angle = np.arctan2(dx[:, None] * c, dz[:, None])
    nx, nz = np.cos(angle), -np.sin(angle)

    def project(scale):
        return q[:, 0] * scale * nx[:, :, None] + q[:, 1] * nz[:, :, None]

    k = np.arange(m)
    keep = (k >= a[:, None]) & (k <= b[:, None])
    hi = np.where(keep[:, None], project(1.), -np.inf).max(2)
    lo = np.where(keep[:, None], project(c[:, None]), np.inf).min(2)
    cost = np.maximum(target, hi - lo + extra)

    # best[j,k] is the least worst error up to row j with exactly k
    # pieces. Try every preceding cut i and sector count n for [i,j].
    # Treat all fits within target as equal; argmin then picks the
    # smallest total piece count for the complete wall.
    best = np.full((m, budget + 1), np.inf)
    best[0, 0] = 0.
    prev = np.zeros((m, budget + 1), int)
    rest = np.arange(budget + 1)[:, None] - n
    remaining = rest.clip(min=0)
    for j in range(1, m):
        values = np.maximum(best[:j, remaining], cost[b == j, None, :])
        values[:, rest < 0] = np.inf
        values = values.transpose(1, 0, 2).reshape(budget + 1, -1)
        best[j] = values.min(1)
        prev[j] = values.argmin(1)

    j = m - 1
    k = best[j].argmin()
    tolerance = best[j, k]
    sectors, patches = [], []
    while j:
        i, t = divmod(prev[j, k], len(n))
        count = int(n[t])
        outer = p.outer[indices[i]:indices[j] + 1]
        dx, dz = q[j] - q[i]
        normal = _unit(np.array((dz, -dx * cos(pi / count))))
        inside = q[i:j + 1] - extra * normal
        if r.profile == 'conical' and not r.flare:
            # A straight meridian only needs endpoints. Keep the first
            # intermediate row for the tucked toe / flat floor junction.
            # Snapping redundant collinear rows would create sliver faces.
            if len(outer) > 3:
                outer = outer[[0, 1, -1]]
            if len(inside) > 3:
                inside = inside[[0, 1, -1]]
        patch = np.vstack((outer, inside))
        if j == m - 1:
            patch = np.vstack((patch, p.rim[[3, 6, 9]]))
        patch[:, 1] = np.maximum(patch[:, 1], min(.00065, p.inner[0, 1] * .65))
        patches.append(patch)
        sectors.append(count)
        j, k = i, k - count
    return sectors[::-1], patches[::-1], float(tolerance)


def _partition(r, p):
    """Smallest feasible shell. Bound arc sag by the sum in both directions.

    The meridian contribution is the range of signed distances to the
    band chord. Convex combinations of the patch cannot exceed that range.
    If no subdivision meets the target, minimise error within the budget.
    """
    if isinstance(r, BowlRecipe):
        return _bowl_partition(r, p)
    budget = 34 if r.handle else 39  # one base, five capsules if handled
    target = max(.0015, .4 * r.wall)
    extra = max(0., .002 - r.wall)
    radius = p.outline[:, 0].max()
    choices = []
    for bands in range(1, 5):
        cuts = np.rint(np.linspace(0, len(p.outer) - 1, bands + 1)).astype(int)
        bands_rz = []
        sag = 0.
        for j, (a, b) in enumerate(zip(cuts, cuts[1:])):
            section = p.outer[a:b + 1]
            nx, nz = _unit((section[-1] - section[0])[::-1] * (1., -1.))
            sag = max(sag, np.ptp(section @ (nx, nz)))
            # Sample both sides of the same normal section. Include the
            # exact joints between bands, floor, and crown of the rim.
            sample = np.unique(np.rint(np.linspace(a, b, 5)).astype(int))
            start = len(p.outer) - len(p.inner)
            inside = p.inner[np.maximum(sample - start, 0)].copy()
            inside += extra * np.array((-nx, -nz))
            inside[:, 1] = np.maximum(inside[:, 1], p.inner[0, 1])
            patch = np.vstack((p.outer[sample], inside))
            if j == 0:
                # When a thick floor meets a shallow cone, the floor radius
                # may exceed the prism. Bound the convex bridge at its edge.
                sag = max(sag, (inside[0, 0] - p.outer[0, 0]) * nx)
                patch = np.vstack((patch, (min(p.outer[0, 0], inside[0, 0]), p.inner[0, 1])))
            if j == bands - 1:
                patch = np.vstack((patch, p.rim[[3, 6, 9]]))
            # The base alone should bear the load on a flat support. Tuck
            # the bottom edge inside the prism so overlapping sectors do
            # not generate a manifold of redundant support contacts.
            patch[:, 1] = np.maximum(patch[:, 1], min(.00065, p.inner[0, 1] * .65))
            bands_rz.append(patch)
        for n in range(8, budget // bands + 1):
            error = sag + radius * (1 - cos(pi / n)) + extra
            choices.append((max(target, error), n * bands, n, bands_rz))
    tolerance, _, n, patches = min(choices, key=lambda c: c[:2])
    return [n] * len(patches), patches, float(tolerance)


def _hull(points):
    # The final snap must be a no-op: moving vertices of an already
    # triangulated planar facet can leave a slightly concave collider.
    return convex_hull(quantize(points))


def _colliders(r, p, sectors, patches, path):
    contact = ContactParams(friction=MATERIALS[_MATERIALS[r.material][0]].dynamic_friction)
    floor = p.inner[0, 1]
    base = p.outer[0, 0]
    n = sectors[0]
    ring = (2 * np.arange(n) - 1) * pi / n
    disk = [(base * cos(t), base * sin(t), z) for z in (0., floor) for t in ring]
    yield CollisionGeom('bottom', _hull(disk), contact=contact, mesh_approximation='convex_hull')
    # One canonical mesh per band. The lowest band and prism share
    # their angular boundaries. Higher bands share the same cut rows.
    for j, (n, patch) in enumerate(zip(sectors, patches, strict=True)):
        hull = _hull([(x * cos(t), x * sin(t), z) for x, z in patch for t in (-pi / n, 0., pi / n)])
        for i in range(n):
            angle = i * pi / n
            pose = Pose((0., 0., 0.), (cos(angle), 0., 0., sin(angle)))
            yield CollisionGeom(f'wall_{j}_{i}', hull, pose, contact, mesh_approximation='convex_hull')
    if path is not None:
        radius = (r.handle.breadth + r.handle.thickness) / 4
        # Keep rounded capsule tips in the wall, not inside the cavity.
        line = path[[0, 5, 9, -10, -6, -1]].copy()
        line[[0, -1], 0] += radius
        for i, (a, b) in enumerate(zip(line, line[1:])):
            x, z = (a + b) / 2
            dx, dz = b - a
            angle = atan2(dx, dz) / 2
            pose = Pose((x, 0., z), (cos(angle), 0., sin(angle), 0.))
            yield CollisionGeom(f'grip_{i}', Capsule(radius, hypot(dx, dz)), pose, contact)


_STONEWARE = ('hf://UniEnvOrg/unienv-sim-assets/material/stoneware_speckle@0.1.0#'
              'sha256:0f50ebcad51c0d611fe36e6279dae93263cd689c193c1718cd9e00226c73e75a')


def _visuals(r, p, body, tube):
    phase = (.5, .09)
    gloss = (.56, .63, 0.)
    tint = _COLORS[r.color]

    def finish(name):
        match r.material:
            case 'stainless':
                return _batch(name, 'brushed_stainless', phase)
            case 'melamine':
                return _batch(name, 'melamine', phase, tint)
            case 'stoneware':
                batch = _batch(name, _STONEWARE, phase, tint)
                batch.material = replace(batch.material, classic=gloss, roughness=r.roughness / .25)
                return batch
            case _:
                mat = PBRMaterial(name, (*tint, 1.), roughness=r.roughness, classic=gloss)
                return _batch(name, mat, phase)

    outside = finish('body')
    remaining = np.ones(len(body.faces), dtype=bool)
    # All regions share tile cuts so positions match across material seams.
    if r.two_tone:
        lining = PBRMaterial('lining', (*_COLORS['ivory'], 1.), roughness=r.roughness, classic=gloss)
        batch = _batch('lining', lining, phase)
        batch.tile = outside.tile
        inner = body.strips >= len(p.underside) + len(p.outer) - 1 + len(p.rim) // 2
        yield body.visual(batch, inner)
        remaining &= ~inner
    if r.foot:
        foot = PBRMaterial('clay', (.56, .36, .22, 1.), roughness=.87)
        batch = _batch('foot', foot, phase)
        batch.tile = outside.tile
        clay = (body.strips >= 1) & (body.strips <= 3)
        yield body.visual(batch, clay)
        remaining &= ~clay
    yield body.visual(outside, remaining)
    if tube is not None:
        yield tube.visual(finish('handle'), slice(None))


def _geometry(r):
    p = _profile(r)
    body = _lathe(p)
    parts = [body.inertial(r.density)]
    tube = path = None
    if isinstance(r, CupRecipe) and r.handle:
        tube, path = _handle(r, p)
        parts.append(tube.inertial(r.density))
    sectors, patches, tolerance = _partition(r, p)
    return p, body, tube, path, parts, sectors, patches, tolerance


def vessel_info(recipe) -> ProceduralInfo:
    r = recipe
    p, body, tube, _, parts, sectors, patches, tolerance = _geometry(r)
    inertia = composite_inertial(parts)
    points = body.points if tube is None else np.vstack((body.points, tube.points))
    inside = np.vstack((p.inner, p.rim[-2:len(p.rim) // 2 - 1:-1]))
    a, b = inside[:-1, 0], inside[1:, 0]
    volume = pi / 3 * np.sum(np.diff(inside[:, 1]) * (a * a + a * b + b * b))
    noun = 'mug' if tube is not None else r.category
    padding = max(0., .002 - r.wall)
    info = ProceduralInfo(
        r.category, noun, inertia.mass, inertia.com, inertia.inertia,
        (tuple(points.min(0).tolist()), tuple(points.max(0).tolist())),
        1 + sum(sectors) + (5 if tube is not None else 0),
        rim_height=r.height, rim_inner_radius=float(p.rim[6:, 0].min()),
        floor_height=float(p.inner[0, 1]), floor_inner_radius=float(p.inner[0, 0]),
        interior_volume_ml=float(volume * 1e6), collider_tolerance=tolerance,
        cavity_collider_offset=tolerance, cavity_collider_sag=tolerance - padding,
        cavity_collider_padding=padding,
        handle_axis=(1., 0., 0.) if tube is not None else None)
    info = quantize_info(info)
    note = f'{sectors} sectors per band, tolerance {tolerance * 1000:.3f} mm; solid base prism.'
    if r.wall < .002:
        note += f' Wall thickened inward from {r.wall * 1000:.3f} to 2 mm for collision only.'
    if tube is not None:
        note += ' Five capsules approximate the elliptical handle.'
    finish = {'stoneware': 'speckled stoneware', 'ceramic': 'glazed ceramic',
              'stainless': 'brushed stainless steel'}.get(r.material, r.material)
    label = f'{r.color} {finish} {noun}'
    return replace(info, metadata=metadata(r, info, label, tags=(r.material, r.color), collider_note=note))


def vessel_asset(recipe, *, name) -> Asset:
    p, body, tube, path, parts, sectors, patches, _ = _geometry(recipe)
    frames = [Frame('rim_center', 'base', Pose((0., 0., recipe.height)))]
    if tube is not None:
        frames.append(Frame('handle', 'base', Pose(parts[1].com)))
    link = Link('base', inertial=composite_inertial(parts), visuals=tuple(_visuals(recipe, p, body, tube)),
                collisions=tuple(_colliders(recipe, p, sectors, patches, path)))
    return Asset(quantize_ir(AssetIR(name, 'base', (link,), frames=tuple(frames))))
