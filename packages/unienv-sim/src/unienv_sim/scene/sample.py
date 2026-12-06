"""Sampling a SceneSpec's distributions per environment.

All scene randomization goes through ``SceneSampler``: each environment has its own
random stream derived from the global seed and its index, so a given seed produces the
same sampled scene on every backend (best effort: backends may still differ in their own
internal randomness, which they seed from the same per-environment seeds where they can).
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
        """The seed of one environment's stream (also handed to backends that accept per-env seeds)."""
        raise NotImplementedError

    def sample(self, phase: ResampleOn, mask: Optional[np.ndarray] = None) -> SceneSample:
        """Values of every field whose ``resample_on`` is ``phase`` or an earlier phase being redone
        (a ``"build"`` draws everything, a ``"reload"`` draws reload- and reset-time fields, a
        ``"reset"`` only reset-time ones), for the environments in ``mask`` (``None``: all)."""
        raise NotImplementedError
