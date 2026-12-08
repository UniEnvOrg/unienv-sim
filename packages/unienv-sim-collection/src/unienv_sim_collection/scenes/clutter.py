"""Batched, reset-only placement of catalogue objects."""
from collections.abc import Callable, Sequence
from math import isfinite, pi

import numpy as np
from unienv_interface.backends import NumpyComputeBackend as NP
from unienv_interface.world import WorldNode

from unienv_sim import Pose
from unienv_sim.assets import AssetOverrides, GeomOverride
from unienv_sim.errors import unsupported
from unienv_sim.scene import Choice, Dist, Fixed
from unienv_sim.scene.parity import ParityRule, ParityRules
from unienv_sim.state import fields as f
from unienv_sim.state.kinematics import quaternion_product, rotate

from .table import Footprint, Region, _heading

_PROP_RULES = ParityRules("visual_props", (
    ParityRule("visual_props.articulated", "visual_props.rigid", "refused", "require a rigid visual prop"),
))

_SIGNS = np.array([(x, y, z) for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)])


def _yaw(angle):
    half = angle / 2
    zero = np.zeros_like(half)
    return np.stack((np.cos(half), zero, zero, np.sin(half)), axis=-1)


def _shoemake(draws):
    u, v, w = np.moveaxis(draws, -1, 0)
    a, b = np.sqrt(1 - u), np.sqrt(u)
    v, w = 2 * pi * v, 2 * pi * w
    return np.stack((a * np.cos(v), a * np.sin(v), b * np.cos(w), b * np.sin(w)), axis=-1)


def _rectangle(footprint):
    row = (*footprint.center, *footprint.half, footprint.yaw)
    if len(row) != 5 or not all(map(isfinite, row)) or min(footprint.half) <= 0:
        raise ValueError("Avoid footprints need a finite XY center, positive half extents and finite yaw")
    return row


class Clutter(WorldNode):
    """Sample loose tabletop distractors without overlap, writing once per reset.

    ``region`` describes one or more upright support surfaces. Static avoid
    rectangles and reset-time callbacks can reserve space; a callback returns
    a Footprint or full-batch rectangles ``(N, K, 5)`` in world XY. If the
    attempt budget is exhausted, that slot stays empty, as in legacy clutter.
    """

    # Core has restored initial state before these hooks. Place clutter
    # before sensors/tasks read it, and before props that may avoid it.
    after_reload_priorities = {10}
    after_reset_priorities = {10}
    _floating = False

    def __init__(self, world, name, objects, region: Region | Sequence[Region], *, slots: int,
                 count: Dist[int], unique=True, avoid: Sequence[Footprint | Callable] = (),
                 min_gap=.01, max_tries=64, mode=None):
        self.world, self.name = world, name
        self._slots, self._unique = slots, unique
        self._gap, self._tries = float(min_gap), max_tries
        if type(slots) is not int or slots < 1 or not len(objects):
            raise ValueError("Clutter needs a nonempty catalogue and a positive slot capacity")
        if unique and len({entry.ref for entry in objects}) != len(objects):
            raise ValueError("Unique clutter needs distinct catalogue refs")
        if type(max_tries) is not int or max_tries < 1 or not isfinite(self._gap) or self._gap < 0:
            raise ValueError("Clutter needs a positive attempt budget and a finite nonnegative gap")
        values = (count.value,) if isinstance(count, Fixed) else count.options if isinstance(count, Choice) else ()
        capacity = min(slots, len(objects)) if unique else slots
        if not len(values) or any(isinstance(n, (bool, np.bool_)) or not isinstance(n, (int, np.integer)) or
                                  not 0 <= n <= capacity for n in values):
            raise ValueError(f"Clutter count must be Fixed or Choice of integers between 0 and {capacity}")
        self._avoid = tuple(item for item in avoid if callable(item))
        self._static = np.asarray([_rectangle(item) for item in avoid if not callable(item)], dtype=float).reshape(-1, 5)
        regions = (region,) if isinstance(region, Region) else tuple(region)
        if not regions:
            raise ValueError("Clutter needs at least one placement region")
        self._regions = np.asarray([(*r.pose.position[:2], r.pose.position[2] + r.height, *r.size, _heading(r.pose))
                                    for r in regions], dtype=float)

        self._counts = np.asarray(values, dtype=np.intp)
        self._count_cdf = None
        if isinstance(count, Choice) and count.p is not None:
            count.sample_counter(lambda: np.zeros(0), 0)  # validate weights once up front
            cdf = np.cumsum(count.p, dtype=float)
            self._count_cdf = cdf / cdf[-1]
        self._objects = objects
        centers, half, orientations, standing, radii = [], [], [], [], []
        for entry in objects:
            if entry.obb is None:
                raise ValueError(f"Clutter object {entry.id!r} needs catalogue bounds")
            center, dimensions, axes = entry.obb
            centers.append(np.asarray(center) * entry.scale)
            half.append(np.asarray(dimensions) * (.5 * entry.scale))
            orientations.append(axes)
            standing.append((entry.standing[0] if entry.standing else Pose()).quat)
            radii.append((entry.radius or 0.) * entry.scale)
        self._center = np.asarray(centers)
        self._half = np.asarray(half)
        self._standing = np.asarray(standing)
        self._sphere = np.linalg.norm(self._half, axis=1)
        # Catalogue radii describe the native XY box. For tipped standing poses,
        # expand them if the projected OBB corners would extend farther.
        obb_corners = self._half[:, None, :] * _SIGNS
        corners = rotate(quaternion_product(self._standing, np.asarray(orientations), NP)[:, None, :], obb_corners, NP)
        self._radius = np.maximum(radii, np.linalg.norm(corners[..., :2], axis=-1).max(axis=1))
        self._height = -corners[..., 2].min(axis=1)
        stride = 2 * float(self._sphere.max()) + self._gap + .01
        self._parking = np.zeros((max(len(objects), slots), 7))
        self._parking[:, 0] = np.arange(len(self._parking)) * stride
        self._parking[:, 2] = -1000.
        self._parking[:, 3] = 1.
        self._names = self._contribute(mode)

    def _contribute(self, mode):
        names = tuple(f"{self.name}{i}" for i in range(self._slots))
        for i, name in enumerate(names):
            slot = self._objects.slot(name, mode=mode, allow_empty=True, pose=Pose(tuple(self._parking[i, :3])))
            # C3 handles reset sampling here, not the core per-slot selector.
            slot.resample_on = "build"
            self.world.scene.add_slot(slot, owner=self.name)
        return names

    def after_reload(self, *, priority=0, mask=None):
        initial = not hasattr(self, "_footprints")
        if mask is None or initial:
            xp = self.backend
            self._dtype = {name: self.world.state_space[name][f.ROOT_POSE].dtype for name in self._names}
            self._choice_dtype = {} if self._floating else {
                name: self.world.state_space[name][f.SLOT_CHOICE].dtype for name in self._names}
            self._footprints = xp.zeros((self.world.batch_size, self._slots, 5),
                                        dtype=xp.default_floating_dtype, device=self.device)
        self._place("build" if mask is None or initial else "reload", None if initial else mask)

    def after_reset(self, *, priority=0, mask=None):
        self._place("reset", mask)

    def footprints(self, mask=None):
        """Last sampled (x, y, half-x, half-y, yaw); inactive/unselected rows are zero.

        Masking keeps the full batch shape, with no compacting device readback.
        These are placement footprints, not a live tracker of moved bodies.
        """
        if mask is None:
            return self._footprints
        selected = self.backend.asarray(mask, dtype=self.backend.default_boolean_dtype, device=self.device)
        return self.backend.where(selected[:, None, None], self._footprints, 0.)

    def _avoid_rows(self, ids):
        n = len(ids)
        rows = [np.broadcast_to(self._static, (n, *self._static.shape))]
        for callback in self._avoid:
            value = callback()
            if isinstance(value, Footprint):
                rows.append(np.broadcast_to((*value.center, *value.half, value.yaw), (n, 1, 5)))
            else:
                if self.backend.is_backendarray(value):
                    value = self.backend.to_numpy(value)
                rows.append(np.asarray(value)[ids].reshape(n, -1, 5))
        return np.concatenate(rows, axis=1)

    def _sample(self, phase, mask, ids):
        n, capacity, tries = len(ids), self._slots, self._tries
        sampler = self.world.sampler

        def uniform(label, shape):
            return sampler.uniform(f"{self.name}.{label}", shape, mask, phase=phase)

        if len(self._counts) == 1:
            count = np.broadcast_to(self._counts, (n,))
        else:
            draws = uniform("count", ())
            indices = (draws * len(self._counts)).astype(np.intp) if self._count_cdf is None else np.searchsorted(
                self._count_cdf, draws, side="right")
            count = self._counts[indices]
        pool = len(self._objects)
        if self._unique:
            order = np.argsort(uniform("choice", (pool,)), axis=1, kind="stable")
            choices = order[:, np.arange(capacity) % pool]
        else:
            choices = (uniform("choice", (capacity,)) * pool).astype(np.intp)
        regions = self._regions[(uniform("region", (capacity, tries)) * len(self._regions)).astype(np.intp)]
        xyz = uniform("placement", (capacity, tries, 3))
        radius = (self._sphere if self._floating else self._radius)[choices]
        clearance = self._xy_margin if self._floating else radius[..., None, None]
        room = regions[..., 3:5] * .5 - clearance
        xy = (xyz[..., :2] * 2 - 1) * room
        c, s = np.cos(regions[..., 5]), np.sin(regions[..., 5])
        xy = regions[..., :2] + np.stack((c * xy[..., 0] - s * xy[..., 1], s * xy[..., 0] + c * xy[..., 1]), axis=-1)
        if self._floating:
            z = regions[..., 2] + self._z[0] + xyz[..., 2] * (self._z[1] - self._z[0])
        else:
            z = regions[..., 2] + self._height[choices, None]
        candidates = np.concatenate((xy, z[..., None]), axis=-1)

        avoid = self._avoid_rows(ids)
        if avoid.shape[1]:
            cos_a, sin_a = np.cos(avoid[:, None, :, 4]), np.sin(avoid[:, None, :, 4])
        centers = np.zeros((n, capacity, 3))
        nonempty = np.zeros((n, capacity), dtype=bool)
        headings = np.zeros((n, capacity))
        rows = np.arange(n)
        dims = 3 if self._floating else 2
        for k in range(capacity):
            cand = candidates[:, k]
            good = (room[:, k] > 0).all(axis=-1) & (k < count[:, None])
            if k:
                delta = cand[:, :, None, :dims] - centers[:, None, :k, :dims]
                gap = radius[:, k, None] + radius[:, :k] + self._gap
                good &= ~(((delta * delta).sum(axis=-1) < gap[:, None, :] ** 2) & nonempty[:, None, :k]).any(axis=-1)
            if avoid.shape[1]:
                dx, dy = np.moveaxis(cand[:, :, None, :2] - avoid[:, None, :, :2], -1, 0)
                local = np.stack((cos_a * dx + sin_a * dy, -sin_a * dx + cos_a * dy), axis=-1)
                delta = np.maximum(np.abs(local) - avoid[:, None, :, 2:4], 0.)
                near = (delta * delta).sum(axis=-1) < (radius[:, k, None, None] + self._gap) ** 2
                good &= ~(near & (avoid[:, None, :, 2:4] > 0).all(axis=-1)).any(axis=-1)
            first = good.argmax(axis=1)
            nonempty[:, k] = good[rows, first]
            centers[:, k] = cand[rows, first]
            headings[:, k] = regions[rows, k, first, 5]

        if self._floating:
            q = _shoemake(uniform("rotation", (capacity, 3))) if self._random_quaternion else np.broadcast_to(
                (1., 0., 0., 0.), (n, capacity, 4))
            half = np.broadcast_to(radius[..., None], (n, capacity, 2))
            yaw = np.zeros((n, capacity))
        else:
            yaw = headings + (2 * uniform("rotation", (capacity,)) - 1) * pi
            q = quaternion_product(_yaw(yaw), self._standing[choices], NP)
            # Circumscribed squares keep the returned footprint conservative
            # for unusual standing axes and make it reusable as an avoid input.
            half = np.broadcast_to(radius[..., None], (n, capacity, 2))
        poses = np.concatenate((centers - rotate(q, self._center[choices], NP), q), axis=-1)
        footprint = np.concatenate((centers[..., :2], half, yaw[..., None]), axis=-1)
        return np.where(nonempty, choices, -1), poses, np.where(nonempty[..., None], footprint, 0.)

    def _fields(self, choices, poses):
        fields = {}
        for k, name in enumerate(self._names):
            fields[name] = {f.SLOT_CHOICE: choices[:, k].copy(),
                            f.ROOT_POSE: np.where(choices[:, k, None] >= 0, poses[:, k], self._parking[k])}
        return fields

    def _place(self, phase, mask):
        world = self.world
        ids = world.env_ids(mask)
        if not len(ids):
            return
        # The sampler is CPU-side. Use the same host mask for C3 and the
        # single public state write rather than reading a device mask twice.
        host = None
        if mask is not None:
            host = np.zeros(world.batch_size, dtype=bool)
            host[ids] = True
        choices, poses, footprints = self._sample(phase, host, ids)
        xp = self.backend
        fields = self._fields(choices, poses)
        world.write_state({name: {field: xp.asarray(value, device=self.device, dtype=(self._dtype[name]
                                  if field == f.ROOT_POSE else self._choice_dtype[name]))
                                  for field, value in values.items()} for name, values in fields.items()}, mask=host)
        packed = xp.asarray(footprints, dtype=self._footprints.dtype, device=self.device)
        self._footprints = packed if mask is None else xp.at(self._footprints)[
            xp.asarray(ids, dtype=xp.default_index_dtype, device=self.device)].set(packed, copy=True)


class VisualProps(Clutter):
    """Fixed, collision-free catalogue props, floating above the placement regions."""

    after_reload_priorities = {5}
    after_reset_priorities = {5}
    _floating = True

    def __init__(self, world, name, objects, region, *, slots, count, unique=True, avoid=(),
                 z_offset_range=(.15, .65), xy_margin=.05, min_gap=.10, max_tries=64, random_quaternion=True):
        zmin, zmax = z_offset_range
        if not all(map(isfinite, (zmin, zmax, xy_margin))) or not 0 <= zmin <= zmax or xy_margin < 0:
            raise ValueError("Visual props need ordered nonnegative heights and a finite nonnegative XY margin")
        self._z, self._xy_margin = (zmin, zmax), xy_margin
        self._random_quaternion = random_quaternion
        if not unique:
            raise ValueError("Visual props are fixed prebuilt choices, each used at most once per row")
        super().__init__(world, name, objects, region, slots=slots, count=count, unique=True, avoid=avoid,
                         min_gap=min_gap, max_tries=max_tries)
        world._scene_checks.append(self._check_rigid)

    def _check_rigid(self, scene, assets):
        for name in self._names:
            if assets[name].ir.movable_joints:
                raise unsupported(_PROP_RULES, "visual_props.articulated", f"entity/{name}",
                                  f"VisualProps {name!r} needs a rigid asset, not movable joints",
                                  consumer=f"{self.world.backend_name}:physics", role="physics")

    def _contribute(self, mode):
        overrides = AssetOverrides(geoms={"re:.*": GeomOverride(enabled=False, collision_only=True)})
        names = tuple(f"{self.name}{i}" for i in range(len(self._objects)))
        for i, name in enumerate(names):
            pose = Pose(tuple(self._parking[i, :3] - self._center[i]))
            self.world.scene.add_object(self._objects.spec(i, name, pose=pose, fixed=True, mass=None,
                                                          overrides=overrides, resample_on="build"), owner=self.name)
        return names

    def _fields(self, choices, poses):
        out = np.broadcast_to(self._parking[:len(self._names)], (len(choices), len(self._names), 7)).copy()
        out[..., :3] -= self._center
        rows, slots = np.nonzero(choices >= 0)
        out[rows, choices[rows, slots]] = poses[rows, slots]
        return {name: {f.ROOT_POSE: out[:, i].copy()} for i, name in enumerate(self._names)}
