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

    def sample_counter(self, uniform01, n: int) -> np.ndarray:
        """Draw a batch from the scene's counter-based sampler.

        ``uniform01(shape=(), lane=0)`` returns independent uniforms with shape
        ``(n, *shape)``. Use distinct lanes for independent draws. This hook is
        required for custom distributions used in scenes; ``sample`` remains
        available for callers with an ordinary NumPy generator.
        """
        raise NotImplementedError(f"{type(self).__name__} must implement vectorized sample_counter()")


@dataclass(frozen=True)
class Fixed(Dist[T]):
    """Always the same value."""
    value: Any

    def sample(self, rng: np.random.Generator, n: int) -> np.ndarray:
        value = np.asarray(self.value)
        return np.broadcast_to(value, (n, *value.shape)).copy()

    def sample_counter(self, uniform01, n: int) -> np.ndarray:
        return self.sample(None, n)


@dataclass(frozen=True)
class Uniform(Dist[T]):
    """Uniform between ``low`` and ``high`` (scalars or broadcastable arrays)."""
    low: Any
    high: Any

    def sample(self, rng: np.random.Generator, n: int) -> np.ndarray:
        low, high = np.asarray(self.low, dtype=float), np.asarray(self.high, dtype=float)
        return rng.uniform(low, high, size=(n, *np.broadcast_shapes(low.shape, high.shape)))

    def sample_counter(self, uniform01, n: int) -> np.ndarray:
        low, high = np.broadcast_arrays(np.asarray(self.low, dtype=float), np.asarray(self.high, dtype=float))
        if not np.all(np.isfinite(low) & np.isfinite(high) & (low <= high)):
            raise ValueError("Uniform requires finite bounds with low <= high")
        return low + uniform01(low.shape) * (high - low)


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
        return self._clip(x)

    def _clip(self, x):
        if self.low is not None or self.high is not None:
            x = np.clip(x, -np.inf if self.low is None else self.low, np.inf if self.high is None else self.high)
        return x

    def sample_counter(self, uniform01, n: int) -> np.ndarray:
        mean, std = np.broadcast_arrays(np.asarray(self.mean, dtype=float), np.asarray(self.std, dtype=float))
        if not np.all(np.isfinite(mean) & np.isfinite(std) & (std >= 0)):
            raise ValueError("Normal requires finite mean and nonnegative finite std")
        radius = np.sqrt(-2 * np.log1p(-uniform01(mean.shape, lane=0)))
        return self._clip(mean + std * radius * np.cos(2 * np.pi * uniform01(mean.shape, lane=1)))


@dataclass(frozen=True)
class Choice(Dist[T]):
    """One of ``options`` (any values, e.g. texture paths), with optional probabilities ``p``.

    ``sample`` returns option *indices* (int array of shape ``(n,)``); look values up in ``options``.
    """
    options: Sequence[Any]
    p: Optional[Sequence[float]] = None

    def sample(self, rng: np.random.Generator, n: int) -> np.ndarray:
        return rng.choice(len(self.options), size=n, p=self.p)

    def sample_counter(self, uniform01, n: int) -> np.ndarray:
        count = len(self.options)
        if not count:
            raise ValueError("Choice needs at least one option")
        u = uniform01()
        if self.p is None:
            return (u * count).astype(np.intp)
        p = np.asarray(self.p, dtype=float)
        if p.shape != (count,) or not np.all(np.isfinite(p) & (p >= 0)) or not np.isclose(p.sum(), 1):
            raise ValueError("Choice probabilities must be nonnegative, sum to one, and match options")
        cdf = np.cumsum(p)
        return np.searchsorted(cdf / cdf[-1], u, side="right")


#: A field that is either a plain value or a distribution over values.
Value = Union[T, Dist[T]]
