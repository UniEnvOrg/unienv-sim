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
    Link,
    PBRMaterial,
    Plane,
    SourceLocation,
    VisualGeom,
)
from unienv_sim.assets.overrides import AssetOverrides, GeomOverride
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


@dataclass(frozen=True)
class TableRecipe:
    """Overall width, depth and height (m), with top thickness and square leg width."""

    size: tuple[float, float, float] = (1.2, 0.8, 0.75)
    top: float = 0.04
    leg: float = 0.05
    material: PBRMaterial | Alternatives[PBRMaterial] | None = None

    def __post_init__(self):
        w, d, h = self.size
        if not all(map(isfinite, (w, d, h, self.top, self.leg))) or not (
            0 < self.top < h and 0 < 2 * self.leg < min(w, d)
        ):
            raise ValueError("The top and four legs must fit inside the finite table extents")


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


def _table_spec(name, recipe, pose):
    w, d, h = recipe.size
    lh, t = h - recipe.top, recipe.leg
    alternatives = recipe.material if isinstance(recipe.material, Alternatives) else None
    material = recipe.material if isinstance(recipe.material, PBRMaterial) else _TOP

    pieces = [("top", Box((w, d, recipe.top)), material, Pose((0, 0, h - recipe.top / 2)))]
    for ns, sy in (("s", -1), ("n", 1)):
        for ew, sx in (("w", -1), ("e", 1)):
            pieces.append((f"leg_{ns}{ew}", Box((t, t, lh)), _LEGS, Pose((sx * (w - t) / 2, sy * (d - t) / 2, lh / 2))))
    link = Link("base", visuals=tuple(VisualGeom(label, shape, origin, finish) for label, shape, finish, origin in pieces),
                collisions=tuple(CollisionGeom(label, shape, origin) for label, shape, _, origin in pieces))
    asset = Asset(AssetIR(name, "base", (link,)))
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
