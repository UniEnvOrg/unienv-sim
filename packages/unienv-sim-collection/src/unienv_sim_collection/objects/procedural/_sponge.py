"""Compliant dry kitchen pads. Geometry in metres; +Z is the scour side."""
from colorsys import hsv_to_rgb, rgb_to_hsv
from dataclasses import dataclass, replace
from math import pi, sqrt
from typing import ClassVar

import numpy as np

from unienv_sim import Asset, Pose
from unienv_sim.assets import AssetIR, Box, CollisionGeom, ContactParams, Frame, Inertial, Link
from unienv_sim.physics.materials import apply_physics

from ...scenes._table_parts import _batch
from ._common import ProceduralInfo, Recipe, box_inertial, composite_inertial, metadata, quantize_info, quantize_ir

_PINS = {
    'cellulose': 'sponge_cellulose@0.1.0#sha256:52eec8825500f97ab763b1e87a93c3d99a54776f0756b5584e1773262a10df5a',
    'polyurethane': 'sponge_polyurethane@0.1.0#sha256:c2493b5fd2bb35a96c3f33edc653c139a7492e5c8c393c949a0f1d671f1c5e7e',
    'scour': 'scour_nonwoven@0.1.0#sha256:f64df0b25807b10007c044b14be7679ffd0769dd596eaeb13bc46d8d2584464e',
}
_FOAM = {'yellow': (1., .77, .025), 'blue': (.08, .49, .94), 'pink': (1., .32, .51),
         'green': (.29, .81, .10), 'orange': (1., .38, .04), 'purple': (.55, .25, .87),
         'natural_tan': (.81, .63, .38), 'grey': (.56, .57, .56)}
_SCOUR = {'dark_green': (.017, .16, .063), 'green': (.035, .39, .12), 'grey': (.21, .23, .24),
          'white': (.94, .95, .96), 'blue': (.03, .19, .61)}
# Nine catalogue compliance declarations: k_point * points_at_5_mm ≈ 1700 N/m.
# Inward-rounded range of E = k_total * thickness / (length * width), in Pa.
_MODULUS = (3590., 8892.)
_NOTE = ('One box per layer gives four flat contact points on MuJoCo and MJWarp. '
         'Rounding is visual only: plan-view box corners extend by up to 0.42 × '
         'the corner radius (at most 3.4 mm) beyond the rounded outline.')


@dataclass(frozen=True)
class SpongeRecipe(Recipe):
    """A box or rounded_box, optionally with a scour layer on +Z.

    Length, width, total thickness and radii are in metres. ``modulus`` is
    the effective compressive modulus (Pa); densities are in kg/m³. Rounding
    affects appearance and mass, not contacts: one box per layer gives four
    flat contact points. At a rounded corner the box sticks out in plan by
    at most 0.42 × corner_radius (3.4 mm). The visual does not deform.
    """
    category: ClassVar[str] = 'sponge'
    length: float = .11
    width: float = .07
    thickness: float = .025
    kind: str = 'cellulose'
    shape: str = 'box'
    corner_radius: float | None = None
    edge_radius: float | None = None
    color: str = 'yellow'
    scour: bool = False
    scour_color: str | None = None
    scour_thickness: float | None = None
    foam_density: float = 40.
    scour_density: float = 120.
    modulus: float = 6200.
    damping_ratio: float = 3.
    foam_friction: float = .8
    hsv_jitter: tuple[float, float, float] = (0., 0., 0.)

    def __post_init__(self):
        if self.kind not in ('cellulose', 'polyurethane') or self.shape not in ('box', 'rounded_box'):
            raise ValueError('Invalid sponge kind or shape')
        if self.color not in _FOAM or type(self.scour) is not bool:
            raise ValueError('Expected a foam color and a boolean scour flag')
        rounded = self.shape == 'rounded_box'
        if self.corner_radius is None:
            object.__setattr__(self, 'corner_radius', .005 if rounded else 0.)
        if self.edge_radius is None:
            object.__setattr__(self, 'edge_radius', .0015 if rounded else 0.)
        if self.scour_thickness is None:
            object.__setattr__(self, 'scour_thickness', .003 if self.scour else 0.)
        if self.scour and self.scour_color is None:
            object.__setattr__(self, 'scour_color', 'dark_green')
        if self.scour_color not in (_SCOUR if self.scour else (None,)):
            raise ValueError('scour_color must match the presence of the scour layer')
        for key, lo, hi in (
            ('length', .060, .150), ('width', .035, min(.110, .85 * self.length)), ('thickness', .010, .045),
            ('corner_radius', .002 if rounded else 0., .008 if rounded else 0.),
            ('edge_radius', .001 if rounded else 0., .003 if rounded else 0.),
            ('scour_thickness', .003 if self.scour else 0., _scour_max(self.thickness) if self.scour else 0.),
            ('foam_density', 25., 60.), ('scour_density', 80., 160.), ('modulus', *_MODULUS),
            ('damping_ratio', 1., 3.), ('foam_friction', .6, 1.),
        ):
            value = getattr(self, key)
            if isinstance(value, bool) or not lo <= value <= hi:
                raise ValueError(f'{key} must be in [{lo}, {hi}]')
            object.__setattr__(self, key, float(value))
        if rounded and self.edge_radius >= self.corner_radius:
            raise ValueError('edge_radius must be smaller than corner_radius')
        jitter = tuple(map(float, self.hsv_jitter))
        if len(jitter) != 3 or not all(abs(x) <= limit for x, limit in zip(jitter, (.025, .08, .08))):
            raise ValueError('Invalid hsv_jitter')
        object.__setattr__(self, 'hsv_jitter', jitter)


def _scour_max(thickness):
    return .003 if thickness < .014 else min(.008, .4 * thickness)


def sample_sponge_recipe(rng, **fixed) -> SpongeRecipe:
    """Sample missing fields. About one in five pads is narrow and thin for pinching."""
    args = dict(fixed)

    def uniform(key, lo, hi):
        if key not in args:
            if hi < lo:
                raise ValueError(f'No feasible {key} for fixed dimensions')
            args[key] = float(rng.uniform(lo, hi))
        return args[key]

    def choose(key, values):
        return args.setdefault(key, str(rng.choice(tuple(values))))

    # Unconditioned draws also put about 6% in the pinch corner.
    pinch = rng.random() < .15
    length = uniform('length', max(.060, args.get('width', .035) / .85), .150)
    uniform('width', .035, min(.050 if pinch else .110, .85 * length))
    pad = args.get('scour_thickness') or 0.
    thickness = uniform('thickness', max(.014, pad / .4) if pad > .003 else .010,
                        .018 if pinch and pad <= .0072 else .045)
    choose('kind', ('cellulose', 'polyurethane'))
    choose('color', _FOAM)
    if 'shape' not in args and ('corner_radius' in args or 'edge_radius' in args):
        args['shape'] = 'rounded_box' if args.get('corner_radius') or args.get('edge_radius') else 'box'
    if choose('shape', ('box', 'rounded_box')) == 'rounded_box':
        corner = uniform('corner_radius', max(.002, args.get('edge_radius', 0.) + .0001), .008)
        uniform('edge_radius', .001, min(.003, corner - .0001))
    if 'scour' not in args:
        if 'scour_color' in args or 'scour_thickness' in args:
            args['scour'] = bool(pad or args.get('scour_color'))
        else:
            args['scour'] = bool(rng.random() < .5)
    if args['scour']:
        choose('scour_color', _SCOUR)
        uniform('scour_thickness', .003, _scour_max(thickness))
        uniform('scour_density', 80., 160.)
    uniform('foam_density', 25., 60.)
    uniform('modulus', *_MODULUS)
    uniform('foam_friction', .6, 1.)
    args.setdefault('hsv_jitter', tuple(rng.uniform(-1, 1, 3) * (.018, .055, .055)))
    return SpongeRecipe(**args)


def _layers(r):
    foam = r.thickness - r.scour_thickness
    yield 'foam', r.kind, foam, foam / 2, r.foam_density, r.foam_friction, _FOAM[r.color]
    if r.scour:
        yield 'scour', 'scour', r.scour_thickness, (r.thickness + foam) / 2, r.scour_density, 1., _SCOUR[r.scour_color]


def _rounded(size, center, density, corner, edge):
    """Exact moments of a rounded rectangular prism with circular edge rolls.

    Every slice has a fixed a × b core inflated by a disk of radius r. On
    each end roll r = corner - edge + edge*cos(theta), dz = edge*cos(theta)
    dtheta. Integrate the resulting polynomials using cosine-power moments.
    """
    length, width, height = size
    a, b = length - 2 * corner, width - 2 * corner
    h = height / 2 - edge
    # ∫ cos(theta)^n from 0 to pi/2 for n = 1..5.
    moments = np.array([1., pi/4, 2/3, 3*pi/16, 8/15])
    radius = np.polynomial.Polynomial((corner - edge, edge))

    def integrate(poly):
        p = poly(radius).coef
        return 2 * (h * poly(corner) + edge * sum(p * moments[:len(p)]))

    def x2(x, y):
        # Centre strip, two side rectangles, four quarter-disks.
        return integrate(np.polynomial.Polynomial((x**3*y/12, x**2*y/2 + x**3/6, x*y + pi*x**2/4,
                                                   2*y/3 + 4*x/3, pi/4)))

    area = np.polynomial.Polynomial((a*b, 2*(a+b), pi))
    volume = integrate(area)
    # z = h + edge*sin(theta) on the upper roll, mirrored below.
    z_moments = (h*h * moments[:3] + 2*h*edge / np.arange(2, 5) + edge**2 * (moments[:3] - moments[2:]))
    zz = 2 * (h**3/3 * area(corner) + edge * sum(area(radius).coef * z_moments))
    xx, yy = x2(a, b), x2(b, a)
    diag = tuple(float(density * v) for v in (yy + zz, xx + zz, xx + yy))
    return Inertial(float(volume * density), center, (*diag, 0., 0., 0.), source='computed')


def _inertial(r):
    parts = []
    for _, _, height, z, density, _, _ in _layers(r):
        size, center = (r.length, r.width, height), (0., 0., z)
        if r.shape == 'box':
            parts.append(box_inertial(size, density, center))
        else:
            parts.append(_rounded(size, center, density, r.corner_radius, min(r.edge_radius, .46 * height)))
    return composite_inertial(parts)


def sponge_info(recipe):
    r = recipe
    body = _inertial(r)
    half_x, half_y = r.length / 2, r.width / 2
    info = ProceduralInfo('sponge', 'sponge', body.mass, body.com, body.inertia,
                          ((-half_x, -half_y, 0.), (half_x, half_y, r.thickness)), 1 + int(r.scour),
                          scour_face='+z' if r.scour else None, thickness=r.thickness,
                          foam_friction=r.foam_friction, scour_friction=1. if r.scour else None)
    info = quantize_info(info)
    text = f'{r.color} {r.kind} sponge'
    if r.scour:
        text += f' with {r.scour_color} scour pad'
    return replace(info, metadata=metadata(r, info, text.replace('_', ' '), tags=(r.kind, r.color), collider_note=_NOTE))


def _visual(r, label, finish, size, center, color):
    hsv = np.add(rgb_to_hsv(*color), r.hsv_jitter)
    tint = hsv_to_rgb(hsv[0] % 1, *np.clip(hsv[1:], 0., 1.))
    ref = f'hf://UniEnvOrg/unienv-sim-assets/material/{_PINS[finish]}'
    # The entire sponge fits inside one 160 mm tile, even on the edge rolls.
    mesh = _batch(label, ref, (.5, .5), tuple(map(float, tint)))
    mesh.block(center, size, r.edge_radius, rounded=r.shape == 'rounded_box', corner_radius=r.corner_radius, axis=2)
    visual = mesh.visual()
    # Mesh emits per-panel points. Weld only positions; normals and UVs are
    # per face corner, and the material seam remains sharp.
    vertices = {}
    ids = [vertices.setdefault(tuple(round(x, 13) + 0. for x in v), len(vertices)) for v in mesh.points]
    faces = tuple(tuple(ids[i] for i in face) for face in mesh.faces)
    return replace(visual, geometry=replace(visual.geometry, vertices=tuple(vertices), faces=faces))


def sponge_asset(recipe, *, name):
    r = recipe
    body = _inertial(r)
    visuals, collisions = [], []
    for label, finish, height, z, _, friction, color in _layers(r):
        size, center = (r.length, r.width, height), (0., 0., z)
        visuals.append(_visual(r, label, finish, size, center, color))
        collisions.append(CollisionGeom(f'{label}_box', Box(size), Pose(center), ContactParams(friction, 0.)))
    frames = (Frame('scour_face', 'base', Pose((0., 0., r.thickness))),) if r.scour else ()
    link = Link('base', body, tuple(visuals), tuple(collisions))
    ir = quantize_ir(AssetIR(name, link.name, (link,), frames=frames))
    body = ir.links[0].inertial
    stiffness = r.modulus * r.length * r.width / r.thickness
    damping = 2 * r.damping_ratio * sqrt(stiffness * body.mass)
    ir, _ = apply_physics(ir, {'compliance': dict(stiffness=stiffness / 4, damping=damping / 4,
                                                priority=2, impedance=.6)})
    return Asset(ir)
