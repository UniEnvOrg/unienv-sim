"""Backend-native scene contributions; the portable form contains only JSON values."""

import re
from collections.abc import Callable
from dataclasses import dataclass, field
from math import isfinite
from typing import Any

_KEY = re.compile(r"(?:[\w-]+(?:\.[\w-]+|:(?:physics|render))?|\*)", re.ASCII)


def _json(value):
    if value is None or type(value) in (bool, int, str) or type(value) is float and isfinite(value):
        return value
    if isinstance(value, (tuple, list)):
        return [_json(item) for item in value]
    if isinstance(value, dict) and all(type(key) is str for key in value):
        return {key: _json(item) for key, item in value.items()}
    raise TypeError(f"expected plain JSON data, got {value!r}")


@dataclass(frozen=True)
class NativeElement:
    name: str
    backend: str
    kind: str
    data: dict[str, Any] = field(default_factory=dict)
    callback: Callable | None = field(default=None, repr=False, compare=False)

    def __post_init__(self):
        if not isinstance(self.backend, str) or not _KEY.fullmatch(self.backend):
            raise ValueError(f"Native element {self.name!r}: invalid backend selector {self.backend!r}")
        if not isinstance(self.kind, str) or not self.kind:
            raise ValueError(f"Native element {self.name!r}: expected a nonempty kind")
        if self.callback is not None and not callable(self.callback):
            raise TypeError(f"Native element {self.name!r}: callback must be callable")
        if not isinstance(self.data, dict):
            raise TypeError(f"Native element {self.name!r}: data must be a JSON object")
        try:
            object.__setattr__(self, "data", _json(self.data))
        except (TypeError, RecursionError) as exc:
            raise TypeError(f"Native element {self.name!r}: {exc}") from exc

    @property
    def recordable(self):
        return self.callback is None


@dataclass(frozen=True)
class NativeBuildContext:
    """Passed to an entry-point handler as ``handler(context, element)`` before compilation."""
    backend: str
    role: str
    builder: Any
    world: Any
    owner: str
    variant: str | None = None


@dataclass(frozen=True)
class AfterCompile:
    """Return from a handler to bind its contribution to the compiled model, not the builder."""
    bind: Callable[[Any], Any]
