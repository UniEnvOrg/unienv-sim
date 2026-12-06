"""Distributions for per-environment variation in a SceneSpec.

Any SceneSpec field typed ``Value[T]`` accepts either a plain value or a ``Dist``.
The core samples every ``Dist`` from per-environment seeded streams (never the
backend), so one seed gives the same sampled scene on every backend. Each spec
says *when* its distributions are redrawn through ``resample_on``.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any, Generic, Literal, Optional, Sequence, TypeVar, Union

import numpy as np

T = TypeVar("T")

#: When a distribution is redrawn: once per full build, at every reload, or at every reset.
ResampleOn = Literal["build", "reload", "reset"]


class Dist(ABC, Generic[T]):
    """A distribution over values of one SceneSpec field.

    ``sample`` draws one value per environment as a numpy array whose first axis
    is the environment (``(n, *shape)``), from the generator it is given.
    """

    @abstractmethod
    def sample(self, rng: np.random.Generator, n: int) -> np.ndarray:
        raise NotImplementedError


@dataclass(frozen=True)
class Fixed(Dist[T]):
    """Always the same value."""
    value: Any

    def sample(self, rng: np.random.Generator, n: int) -> np.ndarray:
        value = np.asarray(self.value)
        return np.broadcast_to(value, (n, *value.shape)).copy()


@dataclass(frozen=True)
class Uniform(Dist[T]):
    """Uniform between ``low`` and ``high`` (scalars or broadcastable arrays)."""
    low: Any
    high: Any

    def sample(self, rng: np.random.Generator, n: int) -> np.ndarray:
        low, high = np.asarray(self.low, dtype=float), np.asarray(self.high, dtype=float)
        return rng.uniform(low, high, size=(n, *np.broadcast_shapes(low.shape, high.shape)))


@dataclass(frozen=True)
class Normal(Dist[T]):
    """Normal with ``mean`` and ``std``, optionally clipped to ``[low, high]``."""
    mean: Any
    std: Any
    low: Optional[Any] = None
    high: Optional[Any] = None

    def sample(self, rng: np.random.Generator, n: int) -> np.ndarray:
        mean, std = np.asarray(self.mean, dtype=float), np.asarray(self.std, dtype=float)
        x = rng.normal(mean, std, size=(n, *np.broadcast_shapes(mean.shape, std.shape)))
        if self.low is not None or self.high is not None:
            x = np.clip(x, -np.inf if self.low is None else self.low, np.inf if self.high is None else self.high)
        return x


@dataclass(frozen=True)
class Choice(Dist[T]):
    """One of ``options`` (any values, e.g. texture paths), with optional probabilities ``p``.

    ``sample`` returns option *indices* (int array of shape ``(n,)``); look values up in ``options``.
    """
    options: Sequence[Any]
    p: Optional[Sequence[float]] = None

    def sample(self, rng: np.random.Generator, n: int) -> np.ndarray:
        return rng.choice(len(self.options), size=n, p=self.p)


#: A field that is either a plain value or a distribution over values.
Value = Union[T, Dist[T]]
