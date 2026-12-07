"""Host-local node factories and task-side facades. The wire carries IDs and JSON only."""
from __future__ import annotations

import re
from contextlib import nullcontext
from dataclasses import dataclass, field
from typing import Any

from unienv_interface.world import WorldNode

from ..scene.native import _json

_ID = re.compile(r"[a-zA-Z][a-zA-Z0-9_-]*\Z", re.ASCII)
_GROUP = "unienv_sim.host_nodes"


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


def _factory(spec, declaration):
    from ..plugins.registry import _entries, _load, _pick

    provider, role = declaration.provider, declaration.role
    generic = {
        "joint_state": "unienv_sim.nodes:JointStateNode", "link_pose": "unienv_sim.nodes:LinkPoseNode",
        "root_pose": "unienv_sim.nodes:RootPoseNode", "actuator_target": "unienv_sim.nodes:ActuatorTargetNode",
        "point_cloud": "unienv_sim.nodes:PointCloudNode", "deformable_keypoints": "unienv_sim.nodes:DeformableKeypointsNode",
    }
    if role == "physics" and provider in generic:
        return _load(generic[provider]), True
    key = f"{spec.name}.{role}.{provider}"
    providers = [(dist, load) for _, dist, load in _entries(_GROUP, key)]
    if path := getattr(getattr(spec, role), "host_nodes", {}).get(provider):
        providers.append((spec.name, lambda: _load(path)))
    factory = _pick(key, providers, None)
    if factory is None:
        raise ValueError(f"No installed host node provider {key!r}")
    return factory, False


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


def place_nodes(world, placements):
    """Bind direct declarations / winning variants to exactly one composed host."""
    seen = set()
    pipeline = world.render_pipeline
    for declaration, selected in placements:
        if declaration.name in seen:
            raise ValueError(f"Duplicate hosted node {declaration.name!r}")
        seen.add(declaration.name)
        if declaration.role == "physics":
            if not world.hosted_physics or selected not in (None, world.backend_name):
                raise ValueError(f"Host node {declaration.name!r} requires a hosted physics World")
            world._host_nodes.append(declaration.document())
            continue
        from .proxy import RemoteRenderer

        candidates = {renderer for renderer, _ in pipeline._split_renderers()
                      if isinstance(renderer, RemoteRenderer) and selected in (None, renderer.backend_name)} if pipeline else set()
        if len(candidates) != 1:
            raise ValueError(f"Host node {declaration.name!r} needs exactly one matching split renderer host")
        candidates.pop()._host_nodes.append(declaration.document())


class HostNodes:
    """A single lease's trusted, locally installed nodes and their batched channels."""

    def __init__(self, spec, world, declarations, roles):
        self.world, self.nodes = world, {}
        self._state_readers = set()
        self._outbound_joint_readers = set()
        for doc in declarations:
            declaration = HostNode(**doc)
            name, role = declaration.name, declaration.role
            if name is None or name in self.nodes or role not in roles:
                raise ValueError(f"Invalid hosted node {name!r} for API roles {sorted(roles)}")
            if role == "render" and roles != {"render"}:
                raise ValueError("Hosted render nodes require a split renderer")
            factory, generic = _factory(spec, declaration)
            config = declaration.config
            if generic and "impl" in config:
                raise ValueError(f"{name!r}: use a registered native provider instead of an impl override")
            node = factory(world, name, **({**config, "impl": "generic"} if generic else config))
            if role == "physics" and (not isinstance(node, WorldNode) or node.world is not world or node.name != name):
                raise TypeError(f"Hosted physics provider {declaration.provider!r} did not return its WorldNode")
            if role == "render" and not callable(getattr(node, "after_build", None)):
                raise TypeError(f"Hosted render provider {declaration.provider!r} needs after_build()")
            self.nodes[name] = node
            if generic and declaration.provider in {'joint_state', 'link_pose', 'root_pose'}:
                self._state_readers.add(name)
                if declaration.provider == 'joint_state':
                    self._outbound_joint_readers.add(name)

    def phase(self, stage, **kwargs):
        if "mask" in kwargs and kwargs["mask"] is not None:
            kwargs["mask"] = self.world.backend.asarray(kwargs["mask"], device=self.world.device)
        callbacks = [(priority, node) for node in self.nodes.values()
                     for priority in getattr(node, f"{stage}_priorities")]
        for priority, node in sorted(callbacks, key=lambda pair: -pair[0]):
            getattr(node, stage)(priority=priority, **kwargs)

    def actions(self, values):
        action_nodes = {name: node for name, node in self.nodes.items() if node.action_space is not None}
        if unknown := values.keys() - action_nodes.keys():
            raise ValueError(f"Host nodes have no actions named {sorted(unknown)}")
        for name, node in action_nodes.items():
            value = values.get(name)
            if value is not None:
                # Keep nested/native action spaces in the simulator's backend.
                from unienv_interface.space import DictSpace, TupleSpace

                def convert(space, item):
                    if isinstance(space, DictSpace):
                        return {key: convert(space[key], item[key]) for key in space.keys()}
                    if isinstance(space, TupleSpace):
                        return tuple(convert(child_space, child) for child_space, child in zip(space.spaces, item, strict=True))
                    return space.backend.asarray(item, dtype=space.dtype, device=space.device)

                value = convert(node.action_space, value)
            node.set_next_action(value)

    def spaces(self):
        for node in self.nodes.values():
            if node.context_space is not None or node.has_reward or node.has_termination_signal or node.has_truncation_signal:
                raise ValueError(f"Hosted node {node.name!r} is not an action/observation node; keep task signals on the client")
        return {name: (node.action_space, node.observation_space) for name, node in self.nodes.items()}

    def observations(self):
        result, state = {}, None
        for name, node in self.nodes.items():
            if node.observation_space is None:
                continue
            if name in self._state_readers:
                if state is None:
                    state = self.world.state()
                # Full-axis joint reads can attach an owning, read-only
                # snapshot instead of gathering it again.
                if name in self._outbound_joint_readers:
                    result[name] = node._observation_from_state(state, outbound=True)
                else:
                    result[name] = node._observation_from_state(state)
            else:
                result[name] = node.get_observation()
                # Custom providers are not assumed to be pure state readers.
                state = None
        return result

    def build_render(self):
        # Blender tracks native datablocks created here so reload/close releases them.
        with getattr(self.world, "_own_native_changes", nullcontext)():
            for node in self.nodes.values():
                node.after_build()

    def before_render(self, requests, mask):
        hooks = [node.before_render for node in self.nodes.values() if callable(getattr(node, 'before_render', None))]
        if hooks:
            with getattr(self.world, "_own_native_changes", nullcontext)():
                for callback in hooks:
                    callback(requests, mask=mask)
