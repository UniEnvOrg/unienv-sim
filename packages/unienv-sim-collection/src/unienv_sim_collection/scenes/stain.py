"""Wipeable stains on fixed, upright support regions."""
from dataclasses import dataclass
from math import cos, isfinite, sin
from typing import Literal

import numpy as np
from unienv_interface.world import WorldNode
from unienv_sim import Pose
from unienv_sim.scene.spec import STAIN_CELL_SIZE, StainSpec
from unienv_sim.scene.stains import footprint
from unienv_sim.state.fields import ROOT_POSE
from unienv_sim.state.kinematics import rotate
from unienv_sim.world import _stains

from .table import Region, _heading, _xy


@dataclass(frozen=True)
class StainRecipe:
    kind: Literal["coffee_ring", "sauce_smear", "water_spill"] = "coffee_ring"
    size: tuple[float, float] = (.12, .12)
    seed: int = 0
    tint: tuple[float, float, float] = (1., 1., 1.)
    strength: float = 1.

    def __post_init__(self):
        self.spec("stain", Pose())

    def spec(self, name, pose):
        return StainSpec(name, pose, self.kind, tuple(self.size), self.seed, tuple(self.tint), self.strength)


def sample_stain_recipe(rng, kind=None):
    sizes = {"coffee_ring": (.12, .12), "sauce_smear": (.23, .14), "water_spill": (.27, .24)}
    if kind is None:
        kind = str(rng.choice(tuple(sizes)))
    scale = rng.uniform(.78, 1.23)
    return StainRecipe(kind, tuple(scale * x for x in sizes[kind]), int(rng.integers(2**32)),
                       tuple(map(float, rng.uniform(.77, 1, 3))))


def _rows(world, lanes):
    if lanes is None:
        return slice(None)
    rows = world.backend.asarray(lanes, device=world.device)
    if rows.ndim != 1 or (rows.dtype == world.backend.bool and len(rows) != world.batch_size):
        raise ValueError("lanes must be a boolean batch mask or a vector of lane indices")
    return rows


class _Raster:
    """Scan-convert the convex hull without lane-wise sorting or host round trips."""
    def __init__(self, world, shape, origin, yaw, count):
        xp = self.xp = world.backend
        h, w = shape
        self.origin = xp.asarray(origin, dtype=xp.float32, device=world.device)
        c, s = cos(yaw), sin(yaw)
        self.axes = xp.asarray([[c, -s], [s, c]], dtype=xp.float32, device=world.device)
        self.x = (xp.arange(w, device=world.device, dtype=xp.float32) + .5) * STAIN_CELL_SIZE
        self.y = (xp.arange(h, device=world.device, dtype=xp.float32)[:, None] + .5) * STAIN_CELL_SIZE
        self.i, self.j = xp.asarray(np.stack(np.triu_indices(count, 1)), device=world.device)

    def covered(self, points):
        # Each horizontal slice of the convex hull is an interval. Its extrema
        # occur on edges between input vertices. Testing all chords includes
        # every hull edge, and no chord can extend outside that interval.
        xp = self.xp
        local = (xp.astype(points, xp.float32) - self.origin) @ self.axes
        a, b = local[:, None, self.i], local[:, None, self.j]
        dy = b[..., 1] - a[..., 1]
        t = (self.y - a[..., 1]) / xp.where(dy == 0, 1., dy)
        valid = (dy != 0) & (t >= -1.e-6) & (t <= 1.000001)
        x = a[..., 0] + t * (b[..., 0] - a[..., 0])
        lo = xp.min(xp.where(valid, x, xp.inf), axis=-1, keepdims=True)
        hi = xp.max(xp.where(valid, x, -xp.inf), axis=-1, keepdims=True)
        return (self.x >= lo - 1.e-7) & (self.x <= hi + 1.e-7)


@dataclass(frozen=True)
class StainHandle:
    """Origin is the lower-left corner of cell (0, 0), in the surface frame."""
    entity: str
    origin: tuple[float, float]
    yaw: float
    surface: Region
    stain_cells: np.ndarray
    cell_size = STAIN_CELL_SIZE

    def mask(self, world, *, lanes=None):
        return world.backend.asarray(world._stain_masks[self.entity][_rows(world, lanes)], copy=True)

    def clear(self, world, cells_bool, *, lanes=None):
        xp = world.backend
        rows = _rows(world, lanes)
        cells = xp.asarray(cells_bool, device=world.device)
        masks = world._stain_masks[self.entity]
        current = masks[rows]
        if cells.dtype != xp.bool or cells.shape not in (current.shape, current.shape[1:], (1, *current.shape[1:])):
            raise ValueError(f"Expected boolean cells with shape {current.shape} or {current.shape[1:]}")
        masks[rows] = xp.where(cells, 0, current)
        _stains.dirty(world, self.entity)

    def wipe(self, world, polygon_xy_surface_frame, *, lanes=None):
        """Clear cell centres in a convex polygon (shared or one per selected lane)."""
        xy = world.backend.asarray(polygon_xy_surface_frame, dtype=world.backend.float32, device=world.device)
        if xy.ndim == 2:
            xy = xy[None]
        if xy.ndim != 3 or xy.shape[1] < 3 or xy.shape[2] != 2:
            raise ValueError("Expected convex polygon vertices with shape (lanes, K>=3, 2)")
        raster = _Raster(world, self.stain_cells.shape, self.origin, self.yaw, xy.shape[1])
        self.clear(world, raster.covered(xy), lanes=lanes)

    def removed_fraction(self, world):
        xp = world.backend
        active = xp.asarray(self.stain_cells, device=world.device)
        removed = xp.sum((world._stain_masks[self.entity] == 0) & active, axis=(1, 2))
        return removed / int(self.stain_cells.sum())


def stain(world, name: str, surface: Region, recipe: StainRecipe, xy=(0., 0.), yaw=0., *, owner="base"):
    if len(xy) != 2 or not all(map(isfinite, (*xy, yaw))):
        raise ValueError("Expected finite surface coordinates and yaw")
    heading = _heading(surface.pose)
    x, y, z = surface.pose.position
    dx, dy = _xy(*xy, heading)
    a = (heading + yaw) / 2
    pose = Pose((x + dx, y + dy, z + surface.height + .0006), (cos(a), 0., 0., sin(a)))
    spec = recipe.spec(name, pose)
    h, w = spec.shape
    ox, oy = _xy(w * STAIN_CELL_SIZE / 2, h * STAIN_CELL_SIZE / 2, yaw)
    world.scene.add(spec, owner=owner)
    return StainHandle(name, (xy[0] - ox, xy[1] - oy), yaw, surface, footprint(spec))


class Wiper(WorldNode):
    """Clear the swept body-frame rectangle only on force-bearing control steps."""
    after_reload_priorities = {0}
    after_reset_priorities = {0}
    pre_environment_step_priorities = {-100}
    post_environment_step_priorities = {-100}

    def __init__(self, world, stain: StainHandle, wiper_entity, wiper_footprint, surface_entity,
                 min_force=.5, *, name=None):
        if len(wiper_footprint) != 2 or not all(isfinite(v) and v > 0 for v in (*wiper_footprint, min_force)):
            raise ValueError("Expected positive finite footprint dimensions and force threshold")
        self.world, self.name = world, name or f"wipe_{stain.entity}"
        self.stain, self.wiper, self.surface = stain, wiper_entity, surface_entity
        self.footprint, self.min_force = wiper_footprint, min_force
        self.control_timestep = world.scene.control_dt
        world.scene.require_union_forces(owner=self)

    def after_reload(self, *, priority=0, mask=None):
        names = [e for e, _, _ in self.world.contact_pair_names]
        if self.wiper not in names or self.surface not in names or self.surface == self.wiper:
            raise ValueError("Wiper requires two distinct entities with collision geometry")
        tags = [1 if e == self.wiper else 2 if e == self.surface else 0 for e in names]
        self.tags = self.backend.asarray(tags + [0], dtype=self.backend.int32, device=self.device)
        w, d = self.footprint
        self.corners = self.backend.asarray([(i*w/2, j*d/2, 0.) for i in (-1, 1) for j in (-1, 1)],
                                            dtype=self.backend.float32, device=self.device)
        pose = self.stain.surface.pose
        heading = _heading(pose)
        dx, dy = _xy(*self.stain.origin, heading)
        origin = (pose.position[0] + dx, pose.position[1] + dy)
        self.raster = _Raster(self.world, self.stain.stain_cells.shape, origin, self.stain.yaw + heading, 8)
        self.after_reset(mask=mask)

    def _rectangle(self):
        pose = self.world.state()[self.wiper][ROOT_POSE][:, None, :]
        return (pose[..., :3] + rotate(pose[..., 3:], self.corners, self.backend))[..., :2]

    def after_reset(self, *, priority=0, mask=None):
        now = self._rectangle()
        if mask is None or not hasattr(self, "previous"):
            self.previous = now
        else:
            rows = _rows(self.world, mask)
            self.previous[rows] = now[rows]

    def pre_environment_step(self, dt, *, priority=0):
        # Start the interval here, so multiple stains can read the same union.
        self.world.contact_pairs(clear_union=True)

    def post_environment_step(self, dt, *, priority=0):
        xp = self.backend
        pairs = self.world.contact_pairs(clear_union=False).union
        match = (self.tags[pairs.a] * self.tags[pairs.b] == 2)
        force = xp.sum(xp.where(match, pairs.normal_force, 0.), axis=1)
        current = self._rectangle()
        swept = self.raster.covered(xp.concat((self.previous, current), axis=1))
        self.stain.clear(self.world, swept & (force >= self.min_force)[:, None, None])
        self.previous = current
