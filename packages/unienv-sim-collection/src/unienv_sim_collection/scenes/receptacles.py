"""Single-body sweep goals. +Y goes from the dustpan's leading edge to its handle."""

from dataclasses import dataclass, replace
from math import atan2, cos, hypot, isfinite, pi, sin
from typing import Literal

import numpy as np

from unienv_sim import Asset, ObjectSpec, Pose
from unienv_sim.assets.ir import AssetIR, Box, CollisionGeom, Link, PBRMaterial
from unienv_sim.assets.repair import inertia_from_collisions

from ._table_mesh import Mesh
from ._table_parts import _batch, _tilt
from .table import Region, _heading, _xy

# Linear tints on the CC0 melamine microtexture (a satin moulded-plastic look).
_COLORS = {'teal': (.044, .38, .37), 'coral': (.90, .143, .087),
           'cobalt': (.05, .168, .615), 'ivory': (.99, .94, .81)}
_FINISHES = ('wood', 'plastic', 'stainless')
_PAN_FLOOR = .0024
_RUN = .032
_TIP = .0004
_SIDE = .0035
_GRIP = .116
_TILT = .28


def _validate(recipe, limits):
    object.__setattr__(recipe, 'size', tuple(recipe.size))
    if len(recipe.size) != 2 or not all(lo <= n <= hi for n, (lo, hi) in zip(recipe.size, limits)):
        raise ValueError(f'Expected width and depth in {limits} metres')
    if recipe.material is not None and not isinstance(recipe.material, PBRMaterial):
        raise TypeError('Material override must be a PBRMaterial')
    if recipe.color not in _COLORS:
        raise ValueError(f'Choose color from {tuple(_COLORS)}')
    if not isfinite(recipe.mass) or recipe.mass <= 0:
        raise ValueError('Expected positive finite mass in kg')


@dataclass(frozen=True)
class DustpanRecipe:
    """Footprint excluding the projecting grip. Height from underside to rear rim."""

    size: tuple[float, float] = (.25, .18)
    height: float = .047
    mass: float = .22
    color: str = 'teal'
    material: PBRMaterial | None = None

    def __post_init__(self):
        _validate(self, ((.18, .36), (.14, .28)))
        if not .035 <= self.height <= .065:
            raise ValueError('Dustpan height must be 35–65 mm')


@dataclass(frozen=True)
class TrayRecipe:
    """Outside dimensions; rim height measured above the inner floor."""

    size: tuple[float, float] = (.30, .21)
    rim: float = .020
    mass: float = .28
    finish: Literal['wood', 'plastic', 'stainless'] = 'wood'
    color: str = 'ivory'
    material: PBRMaterial | None = None

    def __post_init__(self):
        _validate(self, ((.14, .5), (.12, .4)))
        if not .015 <= self.rim <= .025:
            raise ValueError('Tray rim must be 15–25 mm')
        if self.finish not in _FINISHES:
            raise ValueError(f'Choose finish from {_FINISHES}')


def sample_dustpan_recipe(rng) -> DustpanRecipe:
    """Sample a household dustpan; size in metres, mass in kg."""
    return DustpanRecipe((float(rng.uniform(.21, .30)), float(rng.uniform(.16, .22))),
                         height=float(rng.uniform(.04, .055)), mass=float(rng.uniform(.15, .30)),
                         color=str(rng.choice(tuple(_COLORS))))


def sample_tray_recipe(rng) -> TrayRecipe:
    """Sample a shallow serving tray, including its finish."""
    return TrayRecipe((float(rng.uniform(.24, .38)), float(rng.uniform(.16, .24))),
                      rim=float(rng.uniform(.015, .025)), mass=float(rng.uniform(.20, .42)),
                      finish=str(rng.choice(_FINISHES)), color=str(rng.choice(tuple(_COLORS))))


@dataclass(frozen=True)
class ReceptacleHandle:
    entity: str
    #: Conservative flat interior at the initial pose. Not a tracker of free bodies.
    floor: Region


def _box(name, size, pos, tilt=0.):
    return CollisionGeom(name, Box(size), Pose(pos, (cos(tilt/2), sin(tilt/2), 0., 0.)))


def _pan_boxes(recipe):
    w, d = recipe.size
    h, t = recipe.height, _PAN_FLOOR
    start, end = -d/2 + _RUN, d/2
    yield _box('floor', (w, d - _RUN, t), (0., _RUN/2, t/2))
    # The *upper* face starts at z=tip and ends exactly at the plate.
    # Offset the centre by half a thickness along the negative face normal,
    # choosing thickness so the lower leading corner sits at z=0.
    angle = atan2(t - _TIP, _RUN)
    thick = _TIP / cos(angle)
    yield _box('lip', (w, hypot(_RUN, t - _TIP), thick),
               (0., (_RUN - d + thick*sin(angle))/2, t/2), angle)
    for name, sign in (('left', -1), ('right', 1)):
        x = sign * (w - _SIDE)/2
        mid = start + (end - _SIDE - start) * .35
        yield _box(name + '_front', (_SIDE, mid - start, .4*h - t), (x, (mid+start)/2, (.4*h+t)/2))
        yield _box(name, (_SIDE, end - _SIDE - mid, h - t), (x, (end-_SIDE+mid)/2, (h+t)/2))
    yield _box('back', (w, _SIDE, h - t), (0., end - _SIDE/2, (h+t)/2))
    yield _box('handle', (.032, _GRIP, .016),
               (0., end + _GRIP*cos(_TILT)/2, h - .010 + _GRIP*sin(_TILT)/2), _TILT)


def _tray_boxes(recipe, t, side):
    w, d = recipe.size
    h = recipe.rim
    yield _box('floor', (w, d, t), (0., 0., t/2))
    for sign, x, y in ((-1, 'left', 'front'), (1, 'right', 'back')):
        yield _box(x, (side, d - 2*side, h), (sign*(w-side)/2, 0., t+h/2))
        yield _box(y, (w, side, h), (0., sign*(d-side)/2, t+h/2))


def _outline(w, d, front, radius):
    """Counterclockwise rounded rectangle, or a U with straight tapered sides."""
    rear = d/2 - radius
    right = w/2 - radius
    if front is not None:
        for y in np.linspace(front, rear, 17)[:-1]:
            yield w/2, y, 1., 0.
    corners = [(right, rear), (-right, rear), (-right, -rear), (right, -rear)]
    for i, (x, y) in enumerate(corners if front is None else corners[:2]):
        for angle in np.linspace(i, i+1, 11) * (pi/2):
            u, v = cos(angle), sin(angle)
            yield x + radius*u, y + radius*v, u, v
    if front is not None:
        for y in np.linspace(rear, front, 17)[1:]:
            yield -w/2, y, -1., 0.


def _rim(mesh, w, d, floor, height, width, front=None):
    """Sweep the rolled rim continuously around the corners, following the scoop rise."""
    path = list(_outline(w, d, front, .014))
    if front is None:
        path.append(path[0])
    r = width/2
    # Profile runs up the outer face, round the crown and down the inside.
    angles = np.linspace(0, pi, 9)
    radial = np.r_[r, r*np.cos(angles), -r]
    rise = np.r_[0., r*np.sin(angles), 0.]
    horizontal = np.r_[1., np.cos(angles), -1.]
    vertical = np.r_[0., np.sin(angles), 0.]
    u = 0.
    for i, (x, y, nx, ny) in enumerate(path):
        z, slope = height, 0.
        if front is not None:
            run = (d/2 - .014 - front) * .85
            t = min(1., (y-front) / run)
            z = .007 + (height-.007) * t*(2-t)
            slope = (height-.007) * 2*(1-t)/run
        zs = z - r + rise
        zs[0] = zs[-1] = floor * .55
        pts = np.column_stack((x + nx*(radial-r), y + ny*(radial-r), zs))
        ns = np.column_stack((nx*horizontal, ny*horizontal - slope*vertical, vertical))
        uv = np.column_stack((radial, zs))
        if front is not None and i in (0, len(path)-1):
            step = -1 if i else 1
            mesh.patch(pts[::step], uv[::step], (0., -1., 0.))
        if i:
            end = u + np.linalg.norm(pts[0] - prev[0])
            for j in range(1, len(pts)):
                k = j-1
                mesh.patch((prev[k], pts[k], pts[j], prev[j]),
                           ((u, prev[k, 2]), (end, zs[k]), (end, zs[j]), (u, prev[j, 2])),
                           (normals[k], ns[k], ns[j], normals[j]))
            u = end
        prev, normals = pts, ns


def _wedge(mesh, w, a, b, tip, floor):
    """Soft overmould fills the wedge under the inclined collision plane."""
    section = np.array([(a, 0.), (b, 0.), (b, floor), (a, tip)])
    for sign in (-1, 1):
        face = np.column_stack((np.full(len(section), sign*w/2), section))
        mesh.patch(face[::sign], section[::sign], (sign, 0., 0.))
        if sign < 0:
            left = face
    for j in range(len(section)):
        i = j - 1
        normal = np.cross(left[i]-face[i], face[j]-face[i])
        span = np.linalg.norm(section[i] - section[j])
        mesh.patch((face[i], left[i], left[j], face[j]),
                   ((w, 0.), (0., 0.), (0., span), (w, span)), normal)


def _rear_fillet(body, w, d, floor):
    """Blend the final 23 mm into the rear wall, leaving the sweeping lane flat."""
    # Narrow each span where it intersects the 14 mm rounded corner.
    radius = .014
    for t in np.linspace(0., 1., 13):
        z = floor - .00005 + .003*t**3
        y = d/2 - .025 + .0229*t
        extension = max(0., y - (d/2-radius))
        x = w/2-radius + ((radius-.002)**2 - extension**2)**.5
        span = np.array([(-x, y, z), (x, y, z)])
        normal = (0., -.009*t**2/.023, 1.)
        if t:
            quad = np.vstack((previous, span[::-1]))
            body.patch(quad, quad[:, :2], (last, last, normal, normal))
        previous, last = span, normal


def _grip(body, rubber, root, angle, length):
    rot = _tilt(angle)

    def at(distance, z=0.):
        return root + rot @ (0., distance, z)

    # A flared neck, round-ended handle and a ribbed elastomer thumb pad.
    body.block(at(.008), (.055, .031, .019), .006, rot=rot, rounded=True, corner_radius=.014)
    body.block(at(.045), (.034, .105, .018), .008, rot=rot, rounded=True, corner_radius=.016)
    rubber.block(at(.055, .0075), (.024, .070, .005), .002, rot=rot, rounded=True, corner_radius=.011)
    for y in np.linspace(.035, .075, 9):
        rubber.block(at(y, .010), (.017, .0018, .0012), .0005, rot=rot, rounded=True)
    # Annular hanger eye, with a real opening (solid handle proxy for contacts).
    origin = at(length-.012)
    for a in np.linspace(0., 2*pi, 33):
        radial = rot @ (cos(a), sin(a), 0.)
        ring = [origin + (.009+.004*cos(t))*radial + .004*sin(t)*rot[:, 2]
                for t in np.linspace(0., 2*pi, 13)]
        ns = [(p-origin-.009*radial)/.004 for p in ring]
        if a:
            for j in range(1, len(ring)):
                k = j-1
                quad = np.array((last[k], ring[k], ring[j], last[j]))
                body.patch(quad, quad[:, :2], (normals[k], ns[k], ns[j], normals[j]))
        last, normals = ring, ns


def _visuals(recipe, floor, side):
    w, d = recipe.size
    pan = isinstance(recipe, DustpanRecipe)
    plastic = pan or recipe.finish == 'plastic'
    finish = recipe.material or ('melamine' if plastic else 'oak' if recipe.finish == 'wood' else 'stainless')
    body = _batch('shell', finish, (.42, .35), _COLORS[recipe.color] if plastic else None)
    if plastic and recipe.material is None:
        body.material = replace(body.material, roughness=.70, classic=(.47, .52, 0.))
    run = _RUN if pan else 0.
    body.block((0., run/2, floor/2), (w-.0001, d-run-.0001, floor), floor*.4,
               rounded=True, corner_radius=.014)
    if not pan:
        _rim(body, w, d, floor, floor+recipe.rim, side)
        return (body.visual(),)

    front = -d/2 + run
    _rim(body, w, d, floor, recipe.height, side, front)
    _rear_fillet(body, w, d, floor)
    rubber = Mesh('rubber', PBRMaterial('rubber', (.043, .054, .061, 1.), roughness=.48,
                                       classic=(.37, .45, 0.)), 1., (.5, .5))
    # A 12 mm flexible leading edge meets the sloping hard shell. A short
    # overlap hides the join at the rounded corners of the plate.
    mid = -d/2 + .012
    rise = _TIP + (floor-_TIP)*.012/run
    _wedge(rubber, w, -d/2, mid, _TIP, rise)
    _wedge(body, w, mid, front, rise, floor)
    _wedge(body, w, front, front+.014, floor, floor+.0001)
    for y in (.007, .010):
        z = _TIP + (floor-_TIP)*y/run
        rubber.block((0., -d/2+y, z), (w-.005, .001, .00032), .00013)
    # Brush-cleaning teeth moulded along the rear edge.
    for sign in (-1, 1):
        for x in np.arange(.038, w/2-.019, .005):
            body.block((sign*x, d/2-side/2, recipe.height+.0014), (.0028, .003, .0055), .0006)
    # Shallow longitudinal stiffeners leave a wide clear centre lane.
    for sign in (-1, 1):
        for i in range(3):
            body.block((sign*(w/2-.015-.009*i), .021, floor),
                       (.0032, d-.066-.016*i, .0016), .00072, rounded=True, corner_radius=.00155)
    _grip(body, rubber, np.array((0., d/2, recipe.height-.010)), _TILT, _GRIP)
    return body.visual(), rubber.visual()


def _build(world, name, recipe, pose, fixed, owner):
    w, d = recipe.size
    yaw = _heading(pose)
    if isinstance(recipe, DustpanRecipe):
        boxes = tuple(_pan_boxes(recipe))
        t, side = _PAN_FLOOR, _SIDE
        # Clear the lip, ribs and rear fillet. The grip box encloses a hollow
        # moulding, so give it a third of the density of the solid sheet.
        left, front, back = .038, _RUN + .010, .025
        densities = {g.name: 300. if g.name == 'handle' else 900. for g in boxes}
    else:
        t, side = {'wood': (.005, .007), 'plastic': (.003, .004), 'stainless': (.002, .003)}[recipe.finish]
        boxes = tuple(_tray_boxes(recipe, t, side))
        left = front = back = .014
        densities = None
    x, y, z = pose.position
    dx, dy = _xy(0., (front - back)/2, yaw)
    floor = Region(Pose((x+dx, y+dy, z+t), pose.quat), (w-2*left, d-front-back))
    inertial, _ = inertia_from_collisions(boxes, None, mass=recipe.mass, densities=densities)
    meshes = _visuals(recipe, t, side)
    link = Link("base", inertial, visuals=meshes, collisions=boxes)
    spec = ObjectSpec(name, Asset(AssetIR(name, 'base', (link,))), pose=pose, fixed=fixed)
    world.scene.add_object(spec, owner='base' if owner is None else owner)
    return ReceptacleHandle(name, floor)


def dustpan(world, name: str, recipe: DustpanRecipe = DustpanRecipe(), pose: Pose = Pose(), *,
            fixed: bool = True, owner=None) -> ReceptacleHandle:
    """Place the scoop underside at pose; handle projects beyond its +Y edge."""
    if not isinstance(recipe, DustpanRecipe):
        raise TypeError("Expected a DustpanRecipe")
    return _build(world, name, recipe, pose, fixed, owner)


def tray(world, name: str, recipe: TrayRecipe = TrayRecipe(), pose: Pose = Pose(), *,
         fixed: bool = True, owner=None) -> ReceptacleHandle:
    """Place a shallow, open-topped tray at the centre of its underside."""
    if not isinstance(recipe, TrayRecipe):
        raise TypeError("Expected a TrayRecipe")
    return _build(world, name, recipe, pose, fixed, owner)
