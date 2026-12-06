"""Sampling a SceneSpec's distributions per environment.

All scene randomization goes through ``SceneSampler``. Draws are counter-based: every value is a
function of (seed, env index, episode count of that env, field), computed for all selected environments
in one vectorized operation. So a given seed produces the same sampled scene per environment on every
backend, independently of which other environments reset at the same time, at no per-env loop cost.

The simulators' own internal randomness is seeded at the granularity they support
(``PhysicsCapabilities.seeding``: none, one global seed, or per environment); finer seeding is never
emulated, so reproducibility there is best effort.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping, Optional

import numpy as np

from .dist import ResampleOn
from .spec import SceneSpec


@dataclass
class SceneSample:
    """Concrete values for the fields resampled at one phase, for the selected environments.

    ``values[entity_or_camera_name][field]`` is an array whose first axis runs over the selected
    environments (in env order); ``env_ids`` lists them. Slot choices are under
    ``values[slot_name]["choice"]``.
    """
    phase: ResampleOn
    env_ids: np.ndarray
    values: Mapping[str, Mapping[str, Any]]


class SceneSampler:
    """Draws per-environment values for a SceneSpec from per-environment seeded streams."""

    def __init__(self, scene: SceneSpec, num_envs: int, seed: Optional[int] = None):
        self.scene = scene
        self.num_envs = num_envs
        self.seed = seed

    def env_seed(self, env_id: int) -> int:
        """A seed for one environment (handed to backends whose ``seeding`` is "per_env")."""
        raise NotImplementedError

    def sample(self, phase: ResampleOn, mask: Optional[np.ndarray] = None) -> SceneSample:
        """Values of every field whose ``resample_on`` is ``phase`` or an earlier phase being redone
        (a ``"build"`` draws everything, a ``"reload"`` draws reload- and reset-time fields, a
        ``"reset"`` only reset-time ones), for the environments in ``mask`` (``None``: all)."""
        raise NotImplementedError
