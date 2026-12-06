"""Use the core sampler when present; small one-env fallback for the interface-only tree."""
from dataclasses import fields, is_dataclass, replace
from collections.abc import Mapping

import numpy as np

from ..scene.dist import Choice, Dist
from ..scene.sample import SceneSampler
from ..scene.spec import Pose


class OneEnv:
    def __init__(self, scene, env_id, seed):
        if not isinstance(env_id, (int, np.integer)) or env_id < 0:
            raise ValueError("env_id must be a nonnegative integer")
        seq = np.random.SeedSequence(seed, spawn_key=(int(env_id),))
        self._rng = np.random.default_rng(seq)
        mask = np.zeros(env_id+1, dtype=bool)
        mask[-1] = True
        try:
            self.values = SceneSampler(scene, env_id+1, seed=seed).sample("build", mask).values
        except NotImplementedError:
            self.values = {}

    def leaf(self, value, sampled=None):
        if isinstance(value, Dist):
            if sampled is not None:
                x = sampled[0]
                if isinstance(value, Choice) and any(isinstance(o, Pose) for o in value.options):
                    return x if isinstance(x, Pose) else Pose(tuple(x[:3]), tuple(x[3:]))
            else:
                x = value.sample(self._rng, 1)[0]
                if isinstance(value, Choice):
                    return value.options[int(x)]
            return tuple(x.tolist()) if isinstance(x, np.ndarray) else x.item() if isinstance(x, np.generic) else x
        if isinstance(value, Mapping):
            return {k: self.leaf(v, (sampled or {}).get(k)) for k, v in value.items()}
        if isinstance(value, Pose):
            return value
        if is_dataclass(value):
            return replace(value, **{f.name: self.leaf(getattr(value, f.name), (sampled or {}).get(f.name)) for f in fields(value)})
        return value

    def pose(self, value, sampled=None):
        v = self.leaf(value, sampled)
        return v if isinstance(v, Pose) else Pose(tuple(v[:3]), tuple(v[3:]))

    def choice(self, slot):
        if (choice := self.values.get(slot.name, {}).get("choice")) is not None:
            return int(choice[0])
        return int(self._rng.choice(len(slot.choices), p=slot.p))
