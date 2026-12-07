"""Lazy plugin discovery and resolution; importing specs never imports a simulator."""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass
from functools import lru_cache
from importlib import import_module, metadata
from pathlib import Path
from typing import Any

from packaging.specifiers import InvalidSpecifier, SpecifierSet
from packaging.utils import canonicalize_name
from packaging.version import Version

from ._metadata import installed_entries
from .spec import (
    BACKENDS_GROUP,
    COMPONENTS_GROUP,
    EXPORTERS_GROUP,
    IMPORTERS_GROUP,
    SOLVERS_GROUP,
    BackendSpec,
)

# Current contract versions (there is no previous major version yet).
_CONTRACTS = dict.fromkeys(("World", "Renderer", "Contact", "IMU", "BodyProperties",
                            "Deformables", "Particles", "VisualMaterials"), "1.0")
_RUNTIME: dict[str, BackendSpec] = {}


@dataclass(frozen=True)
class BackendStatus:
    spec: BackendSpec
    distribution: str
    enabled: bool
    reason: str = ""


def _distribution(ep):
    return ep.dist.name if ep.dist is not None else ep.module


def _disabled(*names):
    off = {canonicalize_name(s.strip()) for s in os.environ.get("UNIENV_SIM_DISABLE", "").split(",") if s.strip()}
    return any(canonicalize_name(name) in off for name in names)


def _load(path):
    module, sep, attr = path.partition(":")
    if not sep or not attr:
        raise ValueError(f"Expected 'module:attribute', got {path!r}")
    value = import_module(module)
    for part in attr.split("."):
        value = getattr(value, part)
    return value


@lru_cache(maxsize=64)
def _compatible_version(core, plugin):
    try:
        return plugin is not None and Version(core) in SpecifierSet(plugin)
    except InvalidSpecifier:
        return False


def _supports(spec, kind):
    return _compatible_version(_CONTRACTS[kind], spec.contracts.get(kind))


def _status(spec, dist):
    if not (spec.physics or spec.render):
        return BackendStatus(spec, dist, False, "declares neither a physics nor a render role")
    for kind, role in (("World", spec.physics), ("Renderer", spec.render)):
        if role and not _supports(spec, kind):
            return BackendStatus(spec, dist, False, f"{kind} contract: core {_CONTRACTS[kind]}, "
                                 f"plugin declares {spec.contracts.get(kind, '<missing>')}")
    return BackendStatus(spec, dist, True)


def backends() -> Mapping[str, BackendStatus]:
    """Discover installed backend specs, including disabled ones, without importing simulators.

    An entry disabled by environment variable has a name-only spec: even loading
    the entry point's spec module is forbidden in that case.
    """
    providers = {name: ("unregistered", spec) for name, spec in _RUNTIME.items()}
    for ep in installed_entries(BACKENDS_GROUP, source=metadata.entry_points):
        dist = _distribution(ep)
        if ep.name in providers:
            raise ValueError(f"Backend {ep.name!r} is provided by both {providers[ep.name][0]!r} and {dist!r}")
        providers[ep.name] = (dist, ep)

    result = {}
    for name, (dist, entry) in sorted(providers.items()):
        if _disabled(name, dist):
            spec = entry if isinstance(entry, BackendSpec) else BackendSpec(name, {})
            result[name] = BackendStatus(spec, dist, False, "disabled by UNIENV_SIM_DISABLE")
            continue
        spec = entry if isinstance(entry, BackendSpec) else entry.load()
        if not isinstance(spec, BackendSpec) or spec.name != name:
            raise ValueError(f"{dist!r} entry {name!r} must export a BackendSpec with that name")
        result[name] = _status(spec, dist)
    return result


def get_backend(name: str, *, _installed=None) -> BackendSpec:
    """The enabled backend ``name``; raises with reason or lists installed names."""
    installed = backends() if _installed is None else _installed
    if name not in installed:
        raise ValueError(f"Unknown backend {name!r}; installed: {', '.join(installed) or '(none)'}")
    status = installed[name]
    if not status.enabled:
        raise ValueError(f"Backend {name!r} is disabled: {status.reason}")
    return status.spec


def register(spec: BackendSpec) -> None:
    """Register a backend at runtime; same rules as entries, marked 'unregistered'."""
    if not isinstance(spec, BackendSpec) or not spec.name:
        raise ValueError("register() requires a named BackendSpec")
    # Reserve names even for disabled entries and validate before changing the registry.
    previous = backends().get(spec.name)
    if previous is not None:
        raise ValueError(f"Backend {spec.name!r} is provided by both {previous.distribution!r} and 'unregistered'")
    _status(spec, "unregistered")
    _RUNTIME[spec.name] = spec


def _config_impl(key):
    path = Path("unienv_sim.toml")
    if not path.is_file():
        return None
    try:
        import tomllib
    except ImportError:  # Python 3.10
        import tomli as tomllib
    with path.open("rb") as file:
        return tomllib.load(file).get("components", {}).get(key)


def _pick(key, candidates, impl):
    if impl is not None:
        candidates = [(dist, load) for dist, load in candidates
                      if canonicalize_name(dist) == canonicalize_name(impl)]
    if len(candidates) > 1:
        raise ValueError(f"Conflicting providers of {key!r}: {', '.join(dist for dist, _ in candidates)}; "
                         "select a distribution with impl= or unienv_sim.toml [components]")
    if not candidates:
        if impl is not None:
            raise ValueError(f"No enabled provider {impl!r} of {key!r}")
        return None
    return candidates[0][1]()


def _entries(group, key=None):
    result = []
    for ep in installed_entries(group, source=metadata.entry_points):
        if key is not None and ep.name != key:
            continue
        dist = _distribution(ep)
        if not _disabled(ep.name, dist):
            result.append((ep.name, dist, ep.load))
    return result


def _component_providers(status, kind):
    spec = status.spec
    return [role.components[kind] for role in (spec.physics, spec.render)
            if status.enabled and role and kind in role.components]


def resolve_component(backend, kind: str, impl: str | None = None) -> Any:
    """Resolve a component provider. Pass the world to respect its host placement.

    A backend name still resolves a local implementation, independently of any world.
    """
    if not isinstance(backend, str):
        world = backend
        backend = world.backend_name
        if getattr(world, "hosted_physics", False):
            from ..remote.components import resolve_hosted_component

            return resolve_hosted_component(get_backend(backend), kind, impl)
    available = backends()
    spec = get_backend(backend, _installed=available)
    status = available[backend]
    key = f"{backend}:{kind}"
    candidates = [(dist, load) for _, dist, load in _entries(COMPONENTS_GROUP, key)]
    builtins = _component_providers(status, kind)
    use_builtin = kind not in _CONTRACTS or _supports(spec, kind)
    if use_builtin:
        candidates.extend((status.distribution, lambda path=p: _load(path)) for p in builtins)
    impl = impl if impl is not None else _config_impl(key)
    if builtins and not use_builtin and (not candidates or impl == status.distribution):
        raise ValueError(f"Component {key!r} from {status.distribution!r} disabled: {kind} contract "
                         f"requires {_CONTRACTS[kind]}; plugin declares {spec.contracts.get(kind, '<missing>')}")
    result = _pick(key, candidates, impl)
    if result is None:
        others = {s.spec.name for s in available.values() if _component_providers(s, kind)
                  and (kind not in _CONTRACTS or _supports(s.spec, kind))}
        others.update(name for entry, _, _ in _entries(COMPONENTS_GROUP)
                      for name, _, k in [entry.partition(":")] if k == kind and name in available
                      and available[name].enabled)
        raise ValueError(f"Backend {backend!r} does not provide component {kind!r}; "
                         f"installed providers: {', '.join(sorted(others)) or '(none)'}")
    if kind in _CONTRACTS:
        version = getattr(result, "contract_version", None)
        if version is None or Version(version).major != Version(_CONTRACTS[kind]).major:
            raise ValueError(f"Component {key!r} disabled: implementation contract {version!r} "
                             f"is incompatible with core {_CONTRACTS[kind]}")
    return result


def resolve_override(backend: str, kind: str, *, impl: str | None = None) -> Any | None:
    """Native replacement of generic node ``kind``, or None (also with impl='generic')."""
    _, cls = _override_provider(backend, kind, impl=impl)
    return cls


def _override_provider(backend, kind, *, impl=None):
    available = backends()
    spec = get_backend(backend, _installed=available)
    key = f"{backend}:{kind}"
    impl = impl if impl is not None else _config_impl(key)
    if impl == "generic":
        return "generic", None
    candidates = [(dist, load) for _, dist, load in _entries(COMPONENTS_GROUP, key)]
    if spec.physics and kind in spec.physics.overrides:
        candidates.append((available[backend].distribution, lambda: _load(spec.physics.overrides[kind])))
    cls = _pick(key, candidates, impl)
    if cls is None:
        return "generic", None
    provider = next(dist for dist, _ in candidates if impl is None or canonicalize_name(dist) == canonicalize_name(impl))
    return provider, cls


def resolve_entry_point(group: str, name: str, *, impl: str | None = None) -> Any:
    """Load a named importer, exporter or solver through its entry-point group."""
    if group not in {IMPORTERS_GROUP, EXPORTERS_GROUP, SOLVERS_GROUP}:
        raise ValueError(f"Not an importer, exporter or solver group: {group!r}")
    candidates = [(dist, load) for _, dist, load in _entries(group, name)]
    value = _pick(f"{group}:{name}", candidates, impl)
    if value is None:
        raise ValueError(f"No enabled provider of {group}:{name}")
    return value


def families() -> Mapping[str, tuple[str, ...]]:
    """Family name -> installed backends whose specs declare it."""
    result: dict[str, list[str]] = {}
    for name, status in backends().items():
        for family in status.spec.families:
            result.setdefault(family, []).append(name)
    return {family: tuple(names) for family, names in result.items()}
