"""Lazy native-node declarations. Only the winning factory can edit the open scene."""
from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any

from unienv_interface.world import WorldNode

from ..scene.native import _json

_ID = re.compile(r"[a-zA-Z][a-zA-Z0-9_-]*\Z", re.ASCII)


@dataclass(frozen=True)
class HostNode:
    """A named, installed host provider, configured with plain JSON (not a callable).

    Give ``name`` for a direct declaration, or pass an unnamed declaration as
    the value of a ``NodeVariants`` entry. Generic IDs belong to the physics
    host; backend-specific IDs may select either role.
    """
    provider: str
    name: str | None = None
    config: dict[str, Any] = field(default_factory=dict)
    role: str = "physics"

    def __post_init__(self):
        if not isinstance(self.provider, str) or not _ID.fullmatch(self.provider):
            raise ValueError("HostNode provider must be a registered ID, not a module path")
        if self.name is not None and (not isinstance(self.name, str) or not _ID.fullmatch(self.name)):
            raise ValueError("HostNode name must be an identifier without nesting separators")
        if self.role not in {"physics", "render"}:
            raise ValueError("HostNode role must be physics or render")
        if not isinstance(self.config, dict):
            raise TypeError("HostNode config must be a JSON object")
        object.__setattr__(self, 'config', _json(self.config))

    def named(self, name, kwargs):
        from dataclasses import replace

        return replace(self, name=name, config={**kwargs, **self.config})

    def document(self):
        # Revalidate mutable nested data at the process boundary.
        return {"name": self.name, "provider": self.provider, "role": self.role, "config": _json(self.config)}


class _Facade(WorldNode):
    """UniEnv sees a normal node's batched spaces but dispatches no Python to the host."""
    after_reload_priorities = {0}

    def __init__(self, world, declaration):
        self.world, self.name, self.declaration = world, declaration.name, declaration

    def after_reload(self, *, priority=0, mask=None):
        self.action_space, self.observation_space = self.world._host_node_spaces[self.name]

    def set_next_action(self, action):
        # CombinedWorldNode splits named actions; route them with the next first tick.
        self.world._host_node_actions[self.name] = action

    def get_observation(self):
        return self.world._host_node_readings()[self.name]


class NativeNode:
    """Defer ``factory(world, *args, **kwargs)`` until its backend is known.

    Specify ``backends`` here or on the factory class. Optional incompatible
    factories are never called, including when they would contribute native elements.
    """

    def __init__(self, factory, *args, backends=None, required=None, **kwargs):
        if not callable(factory):
            raise TypeError("NativeNode requires a callable factory")
        self.factory, self.args, self.kwargs = factory, args, kwargs
        self.backends = _backend_set(backends if backends is not None else getattr(factory, "backends", ()))
        if not self.backends:
            raise ValueError("NativeNode requires at least one backend")
        self.required = getattr(factory, "required", True) if required is None else bool(required)
        self.name = kwargs.get("name", args[0] if args and isinstance(args[0], str) else _factory_name(factory))


class NodeVariants:
    """Lazy backend-specific factories with an optional portable default.

    E.g. ``NodeVariants(name='look', blender=StudioLook, default=BasicLook)``.
    Each factory receives ``(world, name, **kwargs)``. Physics wins if several
    backend keys match, followed by the default renderer and then camera routes.
    A mapping also accepts non-identifier backend names such as ``isaaclab-newton``.
    """

    def __init__(self, variants: Mapping | None = None, *, name="variants", default=None, required=True,
                 kwargs: Mapping | None = None, **by_backend):
        variants = dict(variants or {})
        if variants.keys() & by_backend.keys():
            raise ValueError("Duplicate NodeVariants backend key")
        self.variants = {**variants, **by_backend}
        if not all(isinstance(k, str) and k and (callable(v) or isinstance(v, HostNode)) for k, v in self.variants.items()):
            raise TypeError("NodeVariants requires backend names and callable factories")
        if default is not None and (not callable(default) or getattr(default, "backends", None)):
            raise TypeError("NodeVariants default must be a portable factory")
        if not self.variants and default is None:
            raise ValueError("NodeVariants requires a factory")
        self.name, self.default, self.required, self.kwargs = name, default, bool(required), dict(kwargs or {})


def _backend_set(value):
    return frozenset((value,)) if isinstance(value, str) else frozenset(value or ())


def _factory_name(factory):
    return getattr(factory, "__qualname__", type(factory).__qualname__)


def compose_nodes(world, nodes, backend_order):
    from unienv_interface.world import WorldNode

    applied, report, placements = [], [], []
    for entry in nodes:
        selected = None
        if isinstance(entry, HostNode):
            if entry.name is None:
                raise ValueError("Direct HostNode declarations need a name")
            placements.append((entry, None))
            if entry.role == "physics":
                applied.append(_Facade(world, entry))
            continue
        if isinstance(entry, NodeVariants):
            selected = next((key for key in backend_order if key in entry.variants), None)
            factory = entry.variants[selected] if selected is not None else entry.default
            backends = sorted(entry.variants)
            native_required = entry.required and entry.default is None
            make = lambda: factory(world, entry.name, **entry.kwargs)
        elif isinstance(entry, NativeNode):
            selected = next((key for key in backend_order if key in entry.backends), None)
            factory = entry.factory if selected is not None else None
            backends = sorted(entry.backends)
            native_required = entry.required
            make = lambda: factory(world, *entry.args, **entry.kwargs)
        else:
            if not isinstance(entry, WorldNode) or entry.world is not world:
                raise ValueError(f"Node {getattr(entry, 'name', entry)!r} belongs to a different world or is not a WorldNode")
            backends = sorted(_backend_set(getattr(entry, "backends", ())))
            if not backends:
                applied.append(entry)
                continue
            selected = next((key for key in backend_order if key in backends), None)
            factory = type(entry) if selected is not None else None
            native_required = getattr(entry, "required", True)
            if factory is None and not native_required:
                if (entry.name in getattr(world.scene, "_edited_by", ()) or
                        entry.name in getattr(world, "_sensor_choices", {})):
                    raise ValueError(f"Optional native node {entry.name!r} already contributed to the scene; "
                                     "pass a lazy NativeNode or NodeVariants instead")
            make = lambda: entry
        if factory is None:
            if native_required:
                raise ValueError(f"Node {entry.name!r} requires one of {backends}; active backends: {list(backend_order)}")
            report.append(dict(name=entry.name, status="skipped", backends=backends, backend=None,
                               implementation=None, native_required=False))
            continue
        if isinstance(factory, HostNode):
            decl = factory.named(entry.name, entry.kwargs)
            placements.append((decl, selected))
            if decl.role == "physics":
                applied.append(_Facade(world, decl))
            report.append(dict(name=decl.name, status="applied", backends=backends, backend=selected,
                               implementation=decl.provider, placement="host", native_required=bool(native_required)))
            continue
        declared = _backend_set(getattr(factory, "backends", ()))
        if declared and selected not in declared:
            raise ValueError(f"Node {entry.name!r}: factory {_factory_name(factory)} does not declare {selected!r}")
        node = make()
        if not isinstance(node, WorldNode) or node.world is not world:
            raise TypeError(f"Node factory for {entry.name!r} must return a WorldNode on the supplied world")
        applied.append(node)
        report.append(dict(name=node.name, status="applied", backends=backends, backend=selected,
                           implementation=_factory_name(factory), native_required=bool(native_required)))
    return applied, {"portable": not any(row["native_required"] for row in report), "nodes": report}, placements
