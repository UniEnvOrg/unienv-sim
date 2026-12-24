"""Vectorized, counter-based scene sampling, independent of other environments' resets."""

from __future__ import annotations

from dataclasses import dataclass, fields, is_dataclass, replace
from functools import lru_cache
from hashlib import blake2b
from math import prod
from typing import Any, Mapping, Optional

import numpy as np

from .alternatives import as_alternatives
from .dist import Choice, Dist, Fixed, Normal, ResampleOn, Uniform
from .spec import CameraOptics, Pose, SceneSpec

_PHASES = {"build": 0, "reload": 1, "reset": 2}


def camera_optics_row(optics):
    """Numeric snapshot row. EV100 can be zero; focus values must be positive."""
    optics = optics or CameraOptics()
    return np.array([optics.exposure_ev100 is not None, optics.exposure_ev100 or 0.,
                     optics.f_stop or 0., optics.focus_distance or 0.], dtype=np.float64)


def camera_optics_from_row(row):
    override, exposure, f_stop, distance = row
    if override not in (0, 1) or (not override and exposure != 0.):
        raise ValueError("Invalid camera exposure override")
    return CameraOptics(exposure if override else None, f_stop or None, distance or None)


def mask_ids(mask, num_envs):
    """Return selected global row indices in ascending order from a boolean mask."""
    if mask is None:
        return np.arange(num_envs)
    mask = np.asarray(mask)
    if mask.shape != (num_envs,) or mask.dtype != np.bool_:
        raise ValueError(f"Expected a boolean env mask of shape ({num_envs},), got {mask.shape} {mask.dtype}")
    return np.flatnonzero(mask)


def _mix(bits):
    """The SplitMix64 output permutation, with intentional uint64 wraparound."""
    bits = bits ^ (bits >> np.uint64(30))
    bits *= np.uint64(0xBF58476D1CE4E5B9)
    bits ^= bits >> np.uint64(27)
    bits *= np.uint64(0x94D049BB133111EB)
    bits ^= bits >> np.uint64(31)
    return bits


_MAX_SAMPLED_PATHS = 4096


@lru_cache(maxsize=_MAX_SAMPLED_PATHS)
def _field_id(path):
    # The full structured path, not iteration order or Python's randomized hash.
    return np.uint64(int.from_bytes(blake2b(repr(path).encode(), digest_size=8, person=b"unienv-sim").digest(), "little"))


def _key(seed):
    return np.random.SeedSequence(seed).generate_state(1, dtype=np.uint64)[0]


def _uniform01(base, shape=(), lane=0):
    key = _field_id(("lane", lane))
    if not shape:
        bits = _mix(base ^ key)
    else:
        lanes = _mix(np.arange(prod(shape), dtype=np.uint64) ^ key).reshape(shape)
        bits = _mix(base.reshape((-1,) + (1,) * len(shape)) ^ lanes)
    return (bits >> np.uint64(11)).astype(np.float64) * (2.0 ** -53)


def pose_components(value):
    """Return a Pose as a tuple in xyz/wxyz order, leaving other values unchanged."""
    return (*value.position, *value.quat) if isinstance(value, Pose) else value


# The numeric source fields carried in a render state; the authored flags and
# resource paths remain on the spec. Zero kelvin is the serialized "no tint" sentinel.
DOME_FIELDS = ("intensity", "rotation", "color")
LIGHT_FIELDS = ("pose", "color", "temperature_k", "illuminance", "power", "angle", "radius",
                "size", "cone_angle", "cone_softness")


def normalize_pose_rows(rows, path):
    if rows.ndim != 2 or rows.shape[1] != 7:
        raise ValueError(f"{'.'.join(path)}: pose must have 7 components (xyz, wxyz)")
    rows = np.array(rows, dtype=float, copy=True)
    norm = np.linalg.norm(rows[:, 3:], axis=1)
    if np.any(norm == 0) or not np.isfinite(rows).all() or not np.isfinite(norm).all():
        raise ValueError(f"{'.'.join(path)}: nonfinite pose or zero quaternion")
    rows[:, 3:] /= norm[:, None]
    return rows


def _draw(dist, field, count, *, pose=False):
    if pose and isinstance(dist, (Normal, Uniform)):
        dist = replace(dist, **{k: pose_components(getattr(dist, k)) for k in ("low", "high", "mean") if hasattr(dist, k)})
    if isinstance(dist, Fixed):
        a = np.asarray(pose_components(dist.value))
        return np.broadcast_to(a, (count, *a.shape)).copy()
    draws = dist.sample_counter(lambda shape=(), lane=0: _uniform01(field, shape, lane), count)
    if isinstance(dist, Choice):
        draws = np.asarray([pose_components(o) for o in dist.options])[draws]
    return draws


@dataclass
class SceneSample:
    """Values drawn in this phase, for the selected environments in ``env_ids``.

    Arrays have a leading selected-env axis. Poses are ``(n, 7)`` (xyz, wxyz).
    Mappings, e.g. ``initial_joint_positions``, retain their keys. Sampled
    override distributions live under ``values[entity]["overrides"]`` preserving
    the dataclass field names and selectors, e.g. ``["links"]["re:finger.*"]["mass"]``.
    Fixed/structural asset overrides remain on the spec for asset processing.
    Slots expose ``values[slot]["choice"]`` (integer indices) and nested
    per-choice values under ``values[slot]["choices"][choice.name]``. Lights
    are under ``values["_lighting"]["options"][str(index)]["lights"]`` keyed by name.
    Each option also stores its own ``background`` and ``dome`` draws.
    """
    phase: ResampleOn
    env_ids: np.ndarray
    values: Mapping[str, Mapping[str, Any]]


class SceneSampler:
    """Sample keyed by (seed, env index, episode, field), without per-env generators.

    Reset episodes start at zero and advance only on a reset of that env.
    Build and reload are separate draw domains, with per-env counters so
    repeated builds/reloads also resample without advancing reset episodes.
    """

    def __init__(self, scene: SceneSpec, num_envs: int, seed: Optional[int] = None):
        if not isinstance(num_envs, (int, np.integer)) or num_envs < 1:
            raise ValueError("num_envs must be a positive integer")
        self.scene = scene
        self.asset_overrides = {}  # composer supplies the effective, merged patches
        self.root_offsets = {}
        self.slot_modes = {}  # composer can supply backend-resolved defaults
        self.num_envs = num_envs
        self.seed = seed
        self._world_key = _key(seed)
        self._seeds = np.full(num_envs, self._world_key, dtype=np.uint64)
        self._runtime_counts = {}
        self._counts = np.zeros((len(_PHASES), num_envs), dtype=np.uint64)
        self._batch_build = 0

    def configure(self, *, slot_modes, asset_overrides, root_offsets=None):
        """Supply resolved slot modes, merged patches and object placement offsets."""
        self.slot_modes, self.asset_overrides = slot_modes, asset_overrides
        self.root_offsets = {key: pose for key, pose in (root_offsets or {}).items() if pose != Pose()}

    @property
    def global_seed(self) -> int:
        """A single deterministic seed derived from the world seed, for global backends."""
        return int(_mix(np.asarray([self._world_key ^ _field_id(("simulator", "global"))]))[0])

    def env_seeds(self, env_ids: np.ndarray) -> np.ndarray:
        """Packed uint64 simulator seeds in the supplied environment order."""
        ids = np.asarray(env_ids, dtype=np.intp)
        return _mix(self._seeds[ids] ^ _mix(ids.astype(np.uint64) ^ _field_id(("simulator", "env"))))

    def env_seed(self, env_id: int) -> int:
        """A seed for one environment (for simulators whose ``seeding`` is ``per_env``)."""
        if not 0 <= env_id < self.num_envs:
            raise IndexError(env_id)
        return int(self.env_seeds([env_id])[0])

    def _reseed(self, seed, ids):
        key = _key(seed)
        self._seeds[ids] = key
        self._counts[:, ids] = 0
        for counter in self._runtime_counts.values():
            counter[ids] = 0
        if len(ids) == self.num_envs:
            self.seed = seed
            self._world_key = key
            self._batch_build = 0

    def draw_runtime_values(self, distributions, ids, validate):
        """Draw independent per-field runtime streams, committing counters after validation."""
        fields = {}
        count = len(ids)
        for path, dist in distributions.items():
            counter = self._runtime_counts.setdefault(path, np.zeros(self.num_envs, dtype=np.uint64))
            keys = _mix(self._seeds[ids] ^ _mix(ids.astype(np.uint64) ^ _field_id(("runtime", "env")))
                        ^ _mix(counter[ids]) ^ _field_id(("runtime", *path)))
            fields[path] = _draw(dist, keys, count, pose=path[-1] == "pose")
        result = validate(fields)
        for path in distributions:
            self._runtime_counts[path][ids] += np.uint64(1)
        return result

    draw_render_values = draw_runtime_values  # original public name

    def _phase_keys(self, phase, ids, episodes):
        return _mix(self._seeds[ids] ^ _mix(ids.astype(np.uint64) ^ _field_id(("env",)))
                    ^ _mix(episodes ^ _field_id(("episode", phase))))

    def _draw_keys(self, scope, mask, phase):
        ids = mask_ids(mask, self.num_envs)
        episodes = self._counts[_PHASES[phase], ids]
        # sample() advances only the selected rows. Nodes read the episode
        # just sampled, or preview episode zero before the first sample.
        episodes -= episodes != 0
        return self._phase_keys(phase, ids, episodes) ^ _field_id(("user_draw", scope))

    def draw(self, dist: Dist, scope: str, mask=None, *, phase: ResampleOn = "reset", pose=False) -> np.ndarray:
        """Draw packed distribution values for the selected environments.

        The scope identifies the stream within a phase episode. Repeating a
        call in that episode returns the same values, independent of other
        streams or of the mask, and does not advance any counters. Before the
        first sample of a phase, draws preview that phase's first episode.
        ``Choice`` returns the selected values, as in scene fields. With
        ``pose=True``, values are normalized xyz/wxyz poses, as for scene poses.
        """
        keys = self._draw_keys(scope, mask, phase)
        rows = _draw(dist, keys, len(keys), pose=pose)
        return normalize_pose_rows(rows, (scope,)) if pose else rows

    def uniform(self, scope: str, shape: tuple[int, ...], mask=None, *, phase: ResampleOn = "reset") -> np.ndarray:
        """Draw a packed ``(n, *shape)`` array of uniforms on ``[0, 1)`` in the phase episode."""
        return _uniform01(self._draw_keys(scope, mask, phase), shape)

    def sample(self, phase: ResampleOn, mask: Optional[np.ndarray] = None) -> SceneSample:
        """Build draws everything; reload also redraws reset fields; reset draws only reset fields."""
        if phase not in _PHASES:
            raise ValueError(f"Unknown sampling phase: {phase!r}")
        ids = mask_ids(mask, self.num_envs)
        result = SceneSample(phase, ids, {})
        if not len(ids):
            return result
        values = result.values
        counter = self._counts[_PHASES[phase]]
        base = self._phase_keys(phase, ids, counter[ids])
        batch_slot_draw = phase == "build" or (phase == "reload" and mask is None)
        batch_base = None

        def sample_dist(dist, path, keys=base):
            # Slots draw indices rather than Choice values.
            field = keys ^ _field_id(path)
            return dist.sample_counter(lambda shape=(), lane=0: _uniform01(field, shape, lane), len(keys))

        def leaf(value, path):
            if isinstance(value, Mapping):
                return {k: leaf(v, (*path, k)) for k, v in value.items() if v is not None}
            pose = path[-1] in ("pose", "base_pose")
            if isinstance(value, Dist):
                a = _draw(value, base ^ _field_id(path), len(ids), pose=pose)
                return normalize_pose_rows(a, path) if pose else a
            a = np.asarray(pose_components(value), dtype=float if pose else None)
            return np.broadcast_to(a, (len(ids), *a.shape)).copy()

        def override_draws(value, path):
            if isinstance(value, Dist):
                return leaf(value, path)
            if is_dataclass(value):
                value = {f.name: getattr(value, f.name) for f in fields(value)}
            if isinstance(value, Mapping):
                return {k: v for k, child in value.items()
                        if (v := override_draws(child, (*path, k))) is not None} or None
            return None

        def read(spec, path, keys):
            data = {key: leaf(value, (*path, key)) for key in keys
                    if (value := getattr(spec, key)) is not None}
            key = f"{path[0]}/{path[2]}" if len(path) == 3 and path[1] == "choices" else path[0]
            if key in self.root_offsets:
                from ..state.kinematics import compose_pose

                # The former world joint is local to each sampled placement.
                # Compose on build/reload/reset, never on writes of physical state.
                local = np.empty_like(data["pose"], dtype=float)
                local[:] = pose_components(self.root_offsets[key])
                local[:, :3] *= data["scale"].reshape(len(ids), -1)
                data["pose"] = compose_pose(data["pose"], local)
            patch = self.asset_overrides.get(key)
            if patch is None:
                patch = getattr(spec, "overrides", None) or getattr(getattr(spec, "asset", None), "overrides", None)
            overrides = override_draws(patch, (*path, "overrides"))
            if overrides is not None:
                data["overrides"] = overrides
            return data

        def due(spec):
            return _PHASES[spec.resample_on] >= _PHASES[phase]

        object_fields = ("pose", "scale", "mass", "friction", "restitution")
        for group, keys in (
            (self.scene.robots, ("base_pose", "initial_joint_positions")),
            (self.scene.objects, object_fields),
            (self.scene.deformables, ("pose",)),
            (self.scene.cameras, ("pose",)),
        ):
            for spec in group:
                if due(spec):
                    values[spec.name] = read(spec, (spec.name,), keys)
        for slot in self.scene.slots:
            mode = self.slot_modes.get(slot.name, slot.mode)
            choice = Choice(range(len(slot.choices)), slot.p)
            sampled = {}
            path = (slot.name, "choice")
            if due(slot):
                sampled["pose"] = leaf(slot.pose, (slot.name, "pose"))
                if mode != "reload":
                    sampled["choice"] = sample_dist(choice, path)
            if mode == "reload" and batch_slot_draw and (phase == "build" or due(slot)):
                if batch_base is None:
                    batch_base = _mix(np.array([self._world_key ^ np.uint64(self._batch_build)
                                                ^ _field_id(("whole batch",))]))
                sampled["choice"] = np.full(len(ids), sample_dist(choice, path, batch_base)[0])
            choices = {obj.name: read(obj, (slot.name, "choices", obj.name), object_fields)
                       for obj in slot.choices if due(obj)}
            if choices:
                sampled["choices"] = choices
            if sampled:
                values[slot.name] = sampled
        if phase == "build":
            for splat in self.scene.splats:
                values[splat.name] = read(splat, (splat.name,), ("pose",))
        if phase in ("build", "reload"):
            options = {}
            for index, option in enumerate(as_alternatives(self.scene.lighting).options):
                lighting = option.value
                path = ("_lighting", "options", str(index))
                values_by_name = {}
                for part in ("background", "dome"):
                    spec = getattr(lighting, part)
                    keys = ("texture", *DOME_FIELDS) if part == "dome" else ("texture", "rotation", "intensity")
                    values_by_name[part] = {} if spec is None else read(spec, (*path, part), keys)
                light_values = values_by_name["lights"] = {}
                for light in lighting.lights:
                    keys = tuple(k for k in LIGHT_FIELDS if hasattr(light, k))
                    data = read(light, (*path, "lights", light.name), keys)
                    data.setdefault("temperature_k", np.zeros(len(ids)))
                    light_values[light.name] = data
                options[str(index)] = values_by_name
            values["_lighting"] = {"options": options}
        counter[ids] += np.uint64(1)
        if batch_base is not None:
            self._batch_build += 1
        return result
