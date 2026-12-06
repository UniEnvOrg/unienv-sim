"""Sampling a SceneSpec's distributions per environment.

All scene randomization goes through ``SceneSampler``. Draws are counter-based: every value is a
function of (seed, env index, episode count of that env, field), computed for all selected environments
in one vectorized operation. So a given seed produces the same sampled scene per environment on every
backend, independently of which other environments reset at the same time, at no per-env loop cost.

The simulators' own internal randomness is seeded at the granularity they support
(``PhysicsCapabilities.seeding``: none, one global seed, or per environment); finer seeding is never
emulated, so reproducibility there is best effort.

Implementation note: draws currently loop over per-environment numpy Generators; they are being
replaced by the vectorized counter-based draws described above.
"""

from __future__ import annotations

from dataclasses import dataclass, fields, is_dataclass
from typing import Any, Mapping, Optional

import numpy as np

from .dist import Choice, Dist, ResampleOn
from .spec import Pose, SceneSpec

_PHASES = {"build": 0, "reload": 1, "reset": 2}
_BUILD_ONLY = {"resample_on", "name", "asset", "choices", "p", "mode"}


def _mask_ids(mask, num_envs):
    if mask is None:
        return np.arange(num_envs)
    mask = np.asarray(mask)
    if mask.shape != (num_envs,) or mask.dtype != np.bool_:
        raise ValueError(f"Expected a boolean env mask of shape ({num_envs},), got {mask.shape} {mask.dtype}")
    return np.flatnonzero(mask)


@dataclass
class SceneSample:
    """Values drawn in this phase, for the selected environments in ``env_ids``.

    Arrays have a leading selected-env axis. Poses are ``(n, 7)`` (xyz, wxyz).
    Mappings, e.g. ``initial_joint_positions`` and ``overrides``, retain their
    keys. Absent overrides (``None``) and static schema fields are not sampled.
    Slots expose ``values[slot]["choice"]`` (integer indices) and nested
    per-choice values under ``values[slot]["choices"][choice.name]``. Lights
    are under ``values["_lighting"]["lights"]`` keyed by stringified index.
    """
    phase: ResampleOn
    env_ids: np.ndarray
    values: Mapping[str, Mapping[str, Any]]


class SceneSampler:
    """Draws per-environment values for a SceneSpec from per-environment seeded streams."""

    def __init__(self, scene: SceneSpec, num_envs: int, seed: Optional[int] = None):
        if not isinstance(num_envs, (int, np.integer)) or num_envs < 1:
            raise ValueError("num_envs must be a positive integer")
        self.scene = scene
        self.num_envs = num_envs
        self.seed = seed
        sequence = np.random.SeedSequence(seed)
        self._seeds = [int(s.generate_state(1, dtype=np.uint64)[0]) for s in sequence.spawn(num_envs)]
        self._streams = [np.random.default_rng(s) for s in self._seeds]
        self._batch_rng = self._batch_stream(sequence)

    def env_seed(self, env_id: int) -> int:
        """The seed of one environment's stream (also handed to backends that accept per-env seeds)."""
        if not 0 <= env_id < self.num_envs:
            raise IndexError(env_id)
        return self._seeds[env_id]

    @staticmethod
    def _batch_stream(sequence):
        return np.random.default_rng(np.random.SeedSequence(sequence.entropy, spawn_key=(2**32 - 1,)))

    def _reseed(self, seed, ids):
        sequence = np.random.SeedSequence(seed)
        for i in ids:
            child = np.random.SeedSequence(sequence.entropy, spawn_key=(int(i),))
            self._seeds[i] = int(child.generate_state(1, dtype=np.uint64)[0])
            self._streams[i] = np.random.default_rng(self._seeds[i])
        if len(ids) == self.num_envs:
            self.seed = seed
            self._batch_rng = self._batch_stream(sequence)

    def sample(self, phase: ResampleOn, mask: Optional[np.ndarray] = None) -> SceneSample:
        """Build draws everything; reload also redraws reset fields; reset draws only reset fields."""
        if phase not in _PHASES:
            raise ValueError(f"Unknown sampling phase: {phase!r}")
        ids = _mask_ids(mask, self.num_envs)
        values = {}
        if not len(ids):
            return SceneSample(phase, ids, values)
        streams = [self._streams[i] for i in ids]

        def leaf(value):
            if isinstance(value, Mapping):
                return {k: leaf(v) for k, v in value.items() if v is not None}
            if is_dataclass(value) and not isinstance(value, (Pose, Dist)):
                return read(value)  # asset overrides (AssetOverrides and its *Override dataclasses)
            if isinstance(value, Choice):
                return np.asarray([plain(value.options[value.sample(rng, 1)[0]]) for rng in streams])
            if isinstance(value, Dist):
                return np.asarray([plain(value.sample(rng, 1)[0]) for rng in streams])
            a = np.asarray(plain(value))
            return np.broadcast_to(a, (len(ids), *a.shape)).copy()

        def plain(value):
            return (*value.position, *value.quat) if isinstance(value, Pose) else value

        def read(spec, keys=None):
            return {f.name: leaf(getattr(spec, f.name)) for f in fields(spec)
                    if (f.name in keys if keys is not None else f.name not in _BUILD_ONLY)
                    and getattr(spec, f.name) is not None}

        def due(spec):
            return _PHASES[spec.resample_on] >= _PHASES[phase]

        for group, keys in (
            (self.scene.robots, {"base_pose", "initial_joint_positions", "overrides"}),
            (self.scene.objects, {"pose", "scale", "mass", "friction", "restitution", "overrides"}),
            (self.scene.deformables, {"pose"}),
            (self.scene.cameras, {"pose"}),
        ):
            for spec in group:
                if due(spec):
                    values[spec.name] = read(spec, keys)
        for slot in self.scene.slots:
            choice = Choice(range(len(slot.choices)), slot.p)
            sampled = {}
            if due(slot):
                sampled["pose"] = leaf(slot.pose)
                if slot.mode != "reload":
                    sampled["choice"] = np.asarray([choice.sample(rng, 1)[0] for rng in streams])
            if slot.mode == "reload" and (phase == "build" or (phase == "reload" and mask is None and due(slot))):
                sampled["choice"] = np.full(len(ids), choice.sample(self._batch_rng, 1)[0])
            choices = {obj.name: read(obj, {"pose", "scale", "mass", "friction", "restitution"})
                       for obj in slot.choices if due(obj)}
            if choices:
                sampled["choices"] = choices
            if sampled:
                values[slot.name] = sampled
        if phase == "build":
            for splat in self.scene.splats:
                values[splat.name] = read(splat, {"pose"})
            lighting = read(self.scene.lighting, {"env_map", "env_map_intensity", "env_map_rotation"})
            lighting["lights"] = {str(i): read(light, {"pose", "color", "intensity"})
                                  for i, light in enumerate(self.scene.lighting.lights)}
            values["_lighting"] = lighting
        return SceneSample(phase, ids, values)
