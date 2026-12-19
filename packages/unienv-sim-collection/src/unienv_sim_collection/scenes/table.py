"""Z-up support regions and procedural tabletop fixtures."""

from collections.abc import Sequence
from dataclasses import dataclass, replace
from math import atan2, cos, hypot, isfinite, pi, sin
from typing import Literal

from unienv_sim import Asset, ObjectSpec, Pose
from unienv_sim.assets.ir import (
    AssetIR,
    Box,
    CollisionGeom,
    ContactParams,
    Link,
    PBRMaterial,
    Plane,
    SourceLocation,
    VisualGeom,
)
from unienv_sim.assets.overrides import AssetOverrides, GeomOverride
from unienv_sim.physics.materials import MATERIALS
from unienv_sim.scene import Alternatives, Dist, ObjectSlot, PlanarPose, Uniform, Value

from ._media import package_media

_RANDOM_HEADING = Uniform(-pi, pi)
_BASE = Pose()

Side = Literal["north", "south", "east", "west"]


def _heading(pose: Pose) -> float:
    w, x, y, z = pose.quat
    if not all(map(isfinite, (*pose.position, w, x, y, z))) or x or y or not hypot(w, z):
        raise ValueError("Support poses must be finite and upright (rotation about +Z only)")
    return 2 * atan2(z, w)


def _xy(x, y, heading):
    c, s = cos(heading), sin(heading)
    return c * x - s * y, s * x + c * y


@dataclass(frozen=True)
class Region:
    """An upright rectangle of full XY extents, with its surface at pose.z + height."""

    pose: Pose
    size: tuple[float, float]
    height: float = 0.0

    def __post_init__(self):
        _heading(self.pose)
        if (len(self.size) != 2 or min(self.size) <= 0
                or not all(map(isfinite, (*self.size, self.height, self.pose.position[2] + self.height)))):
            raise ValueError("Region needs positive finite XY extents and a finite surface height")

    def inset(self, m: float) -> "Region":
        """Move all four edges inward by ``m`` metres, without changing the centre."""
        if not isfinite(m) or m < 0:
            raise ValueError("Inset must be finite and nonnegative")
        return replace(self, size=(self.size[0] - 2 * m, self.size[1] - 2 * m))

    def pose_dist(self, *, yaw: Value[float] = _RANDOM_HEADING, z: float = 0.0) -> Dist[Pose]:
        """Draw uniform local XY and relative yaw at ``z`` metres above the surface."""
        x, y, base_z = self.pose.position
        return PlanarPose((x, y, base_z + self.height + z), (self.size[0] / 2, self.size[1] / 2),
                          _heading(self.pose), yaw)


@dataclass(frozen=True)
class Footprint:
    """An oriented world-XY rectangle, expressed using half extents and radians."""

    center: tuple[float, float]
    half: tuple[float, float]
    yaw: float = 0.0


Archetype = Literal['office_desk', 'dining', 'kitchen_island', 'workbench', 'lab_bench', 'coffee', 'folding']
LegStyle = Literal['square', 'turned', 'trestle', 'pedestal', 'a_frame', 'folding_x']
Finish = str | PBRMaterial


@dataclass(frozen=True)
class _Design:
    ranges: tuple[tuple[float, float], ...]
    top: float
    leg: float
    apron: float
    radius: float
    style: LegStyle
    finishes: tuple[str, ...]


# Width, depth, surface height; dimensions in metres. Midpoints are the build defaults.
_DESIGNS = {
    'office_desk': _Design(((1.2, 1.8), (.65, .85), (.70, .78)), .026, .065, .045, .002,
                           'trestle', ('laminate', 'oak', 'linoleum')),
    'dining': _Design(((1.4, 2.2), (.78, 1.), (.72, .78)), .032, .068, .082, .006,
                      'turned', ('walnut', 'oak', 'maple')),
    'kitchen_island': _Design(((1.1, 1.9), (.68, .98), (.86, .98)), .045, .072, .14, .004,
                              'square', ('quartz', 'butcher_block', 'granite')),
    'workbench': _Design(((1.2, 2.), (.6, .86), (.82, 1.)), .054, .076, .082, .003,
                         'square', ('maple', 'butcher_block')),
    'lab_bench': _Design(((1.2, 2.), (.68, .9), (.75, .97)), .035, .044, .068, .002,
                         'square', ('stainless', 'linoleum', 'melamine')),
    'coffee': _Design(((.82, 1.34), (.48, .78), (.34, .48)), .025, .053, .054, .009,
                      'turned', ('walnut', 'granite', 'oak')),
    'folding': _Design(((1., 1.8), (.55, .8), (.70, .76)), .032, .03, .036, .009,
                       'folding_x', ('melamine', 'oak')),
}


@dataclass(frozen=True)
class TableRecipe:
    """Full width, depth and height (m), including the top thickness.

    No archetype gives the legacy box model. For detailed tables ``finish`` is
    a preset; explicit materials (package refs or PBRMaterial) override it.
    ``tuned_contact`` uses finish-based sliding friction and a 4 ms MuJoCo
    contact time constant. Set False for the original backend defaults.
    Visual overrides do not change contact parameters.
    UV offsets are fractions of a repeat. Drapes and drawers are visual only.
    """

    size: tuple[float, float, float] | None = None
    top: float | None = None
    leg: float | None = None
    material: PBRMaterial | Alternatives[PBRMaterial] | None = None
    archetype: Archetype | None = None
    finish: str | None = None
    top_material: Finish | None = None
    frame_material: Finish | None = None
    edge_material: Finish | None = None
    layer: Literal['cloth', 'placemat'] | None = None
    layer_material: Finish | None = None
    edge_profile: Literal['bevel', 'round', 'square'] | None = None
    edge_radius: float | None = None
    apron: float | None = None
    leg_style: LegStyle | None = None
    drawers: int | None = None
    modesty_panel: bool | None = None
    uv_offset: tuple[float, float] = (0., 0.)
    tuned_contact: bool = True

    def __post_init__(self):
        if not isinstance(self.tuned_contact, bool):
            raise ValueError('tuned_contact must be a boolean')

        def default(key, value):
            if getattr(self, key) is None:
                object.__setattr__(self, key, value)

        object.__setattr__(self, 'uv_offset', tuple(self.uv_offset))
        if self.archetype is None:
            if self.uv_offset != (0., 0.) or any(v is not None for v in (
                    self.finish, self.top_material, self.frame_material, self.edge_material, self.layer,
                    self.layer_material, self.edge_profile, self.edge_radius, self.apron, self.leg_style,
                    self.drawers, self.modesty_panel)):
                raise ValueError('Detailed table options require an archetype')
            default('size', (1.2, 0.8, 0.75))
            default('top', 0.04)
            default('leg', 0.05)
        else:
            if self.archetype not in _DESIGNS:
                raise ValueError(f'Unknown table archetype: {self.archetype!r}')
            design = _DESIGNS[self.archetype]
            if self.material is not None:
                raise ValueError('Use top_material with archetypes; use TableSet for alternatives')
            default('size', tuple((lo + hi) / 2 for lo, hi in design.ranges))
            default('top', design.top)
            default('leg', design.leg)
            default('finish', design.finishes[0])
            wood = self.finish in ('walnut', 'maple', 'oak', 'butcher_block')
            radius = min(.004, design.radius) if wood else design.radius
            default('edge_profile', 'round' if wood or radius > .003 else 'bevel')
            default('edge_radius', 0. if self.edge_profile == 'square' else min(radius, .45 * self.top))
            default('apron', design.apron)
            default('leg_style', design.style)
            default('drawers', 2 if self.archetype == 'kitchen_island' else 0)
            default('modesty_panel', self.archetype == 'office_desk')
            if self.finish not in {f for d in _DESIGNS.values() for f in d.finishes}:
                raise ValueError(f'Unknown table finish: {self.finish!r}')
            if self.leg_style not in ('square', 'turned', 'trestle', 'pedestal', 'a_frame', 'folding_x'):
                raise ValueError(f'Unknown leg style: {self.leg_style!r}')
            if (self.edge_profile not in ('square', 'bevel', 'round') or self.layer not in (None, 'cloth', 'placemat')
                    or (self.layer is None and self.layer_material is not None)
                    or (self.edge_profile == 'square' and self.edge_radius != 0)
                    or not 0 <= self.edge_radius < self.top / 2 or type(self.drawers) is not int
                    or not 0 <= self.drawers <= 6 or len(self.uv_offset) != 2 or not all(map(isfinite, self.uv_offset))):
                raise ValueError('Invalid edge, layer, drawers or UV offset')
            w, d, h = self.size
            if (min(w, d) < max(.32, 4 * self.leg) or h - self.top < .24 or self.leg < .015
                    or not 0 <= self.apron < (h - self.top) / 2 or self.top < .008 or self.top >= min(w, d) / 2):
                raise ValueError('Detailed table parts must fit inside the table extents')
        w, d, h = self.size
        if not all(map(isfinite, (w, d, h, self.top, self.leg))) or not (
            0 < self.top < h and 0 < 2 * self.leg < min(w, d)
        ):
            raise ValueError("The top and four legs must fit inside the finite table extents")


def sample_table_recipe(rng, *, archetype: Archetype = 'office_desk', finish: str | None = None,
                        size: tuple[float, float] | None = None, height: float | None = None, **details) -> TableRecipe:
    """Sample missing dimensions, finish and UV phase using a caller-owned RNG.

    ``size`` here is the footprint. Pass ``archetype='coffee'`` explicitly for
    the low (0.34–0.48 m) distribution. Use e.g. ``numpy.random.default_rng``.
    """
    if archetype not in _DESIGNS:
        raise ValueError(f'Unknown table archetype: {archetype!r}')
    design = _DESIGNS[archetype]
    if size is None:
        size = tuple(float(rng.uniform(*span)) for span in design.ranges[:2])
    if height is None:
        height = float(rng.uniform(*design.ranges[2]))
    if finish is None:
        finish = str(rng.choice(design.finishes))
    return TableRecipe((*size, height), archetype=archetype, finish=finish,
                       uv_offset=(float(rng.random()), float(rng.random())), **details)


@dataclass(frozen=True)
class TableHandle:
    entity: str
    top: Region
    footprint: Footprint

    def edge_pose(self, side: Side, inset: float) -> Pose:
        """Place a base on an edge's midpoint, facing inward (+X in the base frame)."""
        x, y = self.footprint.half
        match side:
            case "north":
                dx, dy, angle, span = 0.0, y - inset, -pi / 2, 2 * y
            case "south":
                dx, dy, angle, span = 0.0, -y + inset, pi / 2, 2 * y
            case "east":
                dx, dy, angle, span = x - inset, 0.0, pi, 2 * x
            case "west":
                dx, dy, angle, span = -x + inset, 0.0, 0.0, 2 * x
            case _:
                raise ValueError(f"Unknown table side {side!r}")
        if not isfinite(inset) or not 0 <= inset <= span:
            raise ValueError("Inset must leave the base on the tabletop")
        heading = self.footprint.yaw
        dx, dy = _xy(dx, dy, heading)
        x, y, z = self.top.pose.position
        a = (heading + angle) / 2
        return Pose((x + dx, y + dy, z + self.top.height), (cos(a), 0, 0, sin(a)))


# Original UniEnv scalar finishes; see "Material provenance" in the collection README.
_SOURCE = "unienv_sim_collection/scenes/table.py"
_TOP = PBRMaterial(name="satin_wood", base_color=(0.51, 0.31, 0.16, 1), metallic=0, roughness=.62,
                   source=SourceLocation(file=_SOURCE, element_path="_TOP"))
_LEGS = PBRMaterial(name="powdercoated_steel", base_color=(0.15, 0.16, 0.17, 1), metallic=0, roughness=.53,
                    source=SourceLocation(file=_SOURCE, element_path="_LEGS"))
_FLOOR = PBRMaterial(name="concrete", base_color=(0.52, 0.55, 0.58, 1), metallic=0, roughness=.81,
                     source=SourceLocation(file=_SOURCE, element_path="_FLOOR"))


def tabletop_material(ref: str, *, roughness: float = .62) -> PBRMaterial:
    """Resolve a texture package into an untinted diffuse tabletop material.

    The texture affects the visual only; the S1 tabletop remains a native box.
    """
    path, metadata = package_media(ref, "texture")
    return PBRMaterial(name=metadata.get("name", path.stem), base_color_texture=str(path), roughness=roughness)


def _table_handle(name, recipe, pose):
    heading = _heading(pose)
    x, y, z = pose.position
    w, d, h = recipe.size
    top = Region(Pose((x, y, z + h), pose.quat), (w, d))
    return TableHandle(name, top, Footprint((x, y), (w / 2, d / 2), heading))


# Dry sliding priors only: importing restitution would override standard
# MuJoCo contacts with a direct spring/damper. Visual finish maps are optional.
_TOP_CLASS = {
    None: 'wood',
    'oak': 'hardwood', 'walnut': 'hardwood', 'maple': 'hardwood', 'butcher_block': 'hardwood',
    'laminate': 'laminate', 'melamine': 'laminate', 'linoleum': 'laminate',
    'granite': 'ceramic_tile', 'quartz': 'ceramic_tile', 'stainless': 'steel',
}


def _tuned_top_contact(contact):
    native = dict(contact.backends.get('mujoco', {}), solref=(.004, 1.), solimp=(.95, .99, .001, .5, 2.))
    return replace(contact, backends=dict(contact.backends, mujoco=native))


def _table_asset(name, recipe, link, *, box_finish=None):
    if recipe.tuned_contact:
        def tune(geom):
            # Steel and wood support frames share the same sliding prior.
            material = _TOP_CLASS[box_finish or recipe.finish] if geom.name == 'top' else 'steel'
            contact = ContactParams(friction=MATERIALS[material].dynamic_friction)
            return replace(geom, contact=_tuned_top_contact(contact))

        link = replace(link, collisions=tuple(map(tune, link.collisions)))
    return Asset(AssetIR(name, 'base', (link,)))


def _table_spec(name, recipe, pose, *, box_finish=None):
    if recipe.archetype is not None:
        from ._table_parts import table_link
        return ObjectSpec(name, _table_asset(name, recipe, table_link(recipe)), pose=pose, fixed=True)

    w, d, h = recipe.size
    lh, t = h - recipe.top, recipe.leg
    alternatives = recipe.material if isinstance(recipe.material, Alternatives) else None
    material = recipe.material if isinstance(recipe.material, PBRMaterial) else _TOP

    legs, finish = _LEGS, None
    if box_finish is not None:
        finish, materials = box_finish
        material, legs = materials['top'], materials['*']
    pieces = [("top", Box((w, d, recipe.top)), material, Pose((0, 0, h - recipe.top / 2)))]
    for ns, sy in (("s", -1), ("n", 1)):
        for ew, sx in (("w", -1), ("e", 1)):
            pieces.append((f"leg_{ns}{ew}", Box((t, t, lh)), legs, Pose((sx * (w - t) / 2, sy * (d - t) / 2, lh / 2))))
    link = Link("base", visuals=tuple(VisualGeom(label, shape, origin, finish) for label, shape, finish, origin in pieces),
                collisions=tuple(CollisionGeom(label, shape, origin) for label, shape, _, origin in pieces))
    asset = _table_asset(name, recipe, link, box_finish=finish)
    overrides = AssetOverrides(geoms={"base/top": GeomOverride(material=alternatives)}) if alternatives else None
    return ObjectSpec(name, asset, pose=pose, fixed=True, overrides=overrides)


def table(world, name: str, recipe: TableRecipe = TableRecipe(), pose: Pose = _BASE, *, owner=None) -> TableHandle:
    """Add one fixed compound of native boxes. The pose is at the centre of its base."""
    handle = _table_handle(name, recipe, pose)
    world.scene.add_object(_table_spec(name, recipe, pose), owner="base" if owner is None else owner)
    return handle


class TableSet:
    """Prebuild fixed tables at one support height and choose a variant on reset.

    ``variants[i]`` describes the support for canonical ``state[entity]['choice'] == i``.
    The ordinary scene sampler and park slot handle masked resets and inactive
    variants; no component or action is needed. Use ``table`` in a fresh world
    to change the support height or when the backend does not support park slots.
    """

    def __init__(self, world, name: str, recipes: Sequence[TableRecipe], pose: Pose = _BASE,
                 *, p: Sequence[float] | None = None, owner=None):
        recipes = tuple(recipes)
        if not recipes:
            raise ValueError("TableSet needs at least one table recipe")
        if any(recipe.size[2] != recipes[0].size[2] for recipe in recipes):
            raise ValueError("TableSet variants must share a support height; build a new world to change the height")
        self.entity = name
        self.variants = tuple(_table_handle(name, recipe, pose) for recipe in recipes)
        # The slot carries the base pose; the S1 table compound is slot-local.
        choices = tuple(_table_spec(f"variant{i}", recipe, _BASE) for i, recipe in enumerate(recipes))
        slot = ObjectSlot(name, choices, mode="park", pose=pose, p=None if p is None else tuple(p))
        world.scene.add_slot(slot, owner="base" if owner is None else owner)


def plane(world, name: str = "floor", *, material: PBRMaterial | None = None, owner=None) -> str:
    """Add a 12 m × 12 m ground plane at z=0. Backends resolve native plane parity."""
    link = Link("base", visuals=(VisualGeom("surface", Plane((12, 12)), material=material or _FLOOR),),
                collisions=(CollisionGeom("surface", Plane((12, 12))),))
    world.scene.add_object(ObjectSpec(name, Asset(AssetIR(name, "base", (link,))), fixed=True),
                           owner="base" if owner is None else owner)
    return name
