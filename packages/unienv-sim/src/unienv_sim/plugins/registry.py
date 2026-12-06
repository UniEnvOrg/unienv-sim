"""Discovery and resolution of plugins (backends, components, importers, exporters, solvers).

Rules: two packages registering the same backend name is an error naming both distributions; two
providers of one component (``"<backend>:<Kind>"``) are an error unless the user picks one
(``impl=`` or ``[components]`` in ``unienv_sim.toml``); a contract mismatch disables what it covers
(the whole backend for World / Renderer, one component otherwise) with the reason shown;
``UNIENV_SIM_DISABLE`` lists plugins never to import.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping, Optional, Tuple

from .spec import BackendSpec


@dataclass(frozen=True)
class BackendStatus:
    spec: BackendSpec
    distribution: str
    enabled: bool
    reason: str = ""


def backends() -> Mapping[str, BackendStatus]:
    """Every installed backend (from entry points and ``register``), enabled or not, without importing any simulator."""
    raise NotImplementedError


def get_backend(name: str) -> BackendSpec:
    """The enabled backend ``name``; raises with the reason if it is disabled or unknown (listing installed ones)."""
    raise NotImplementedError


def register(spec: BackendSpec) -> None:
    """Register a backend at run time (quick experiments); same checks, marked "unregistered" in listings."""
    raise NotImplementedError


def resolve_component(backend: str, kind: str, impl: Optional[str] = None) -> Any:
    """The component class for ``kind`` on ``backend``: the backend's own, or a third party's from the
    ``unienv_sim.components`` group; ``impl`` (a distribution name) picks among several providers."""
    raise NotImplementedError


def resolve_override(backend: str, kind: str) -> Optional[Any]:
    """The backend's native replacement of generic node ``kind``, if any."""
    raise NotImplementedError


def families() -> Mapping[str, Tuple[str, ...]]:
    """Family name -> backends in it (for asset source keys)."""
    raise NotImplementedError
