"""Adapt portable node bindings until core exposes a public binding() API."""

from dataclasses import dataclass
from types import MappingProxyType
from typing import NamedTuple

from unienv_sim.nodes import ActuatorTargetNode, JointStateNode, LinkPoseNode


class _SceneTime(NamedTuple):
    control_dt: float


@dataclass(frozen=True)
class _Layout:
    """Only static topology and spaces are available to the binder."""
    backend: object
    device: object
    batch_size: int
    state_space: object
    index: object
    slot_modes: object
    scene: _SceneTime
    asset_ir: object


class JointColumns(NamedTuple):
    fields: tuple


class LinkColumns(NamedTuple):
    ids: object
    local: object
    frame: str


class CommandBinding(NamedTuple):
    kind: str
    ids: tuple
    command_field: str
    reference: str
    physical_target: object


def bind_node(kind, world, name, entity, config):
    layout = _Layout(world.backend, world.device, world.batch_size, world.state_space, world.index,
                     MappingProxyType(dict.fromkeys(world.slot_choice, "reload")), _SceneTime(world.control_dt),
                     world.asset_ir)
    spec = kind(layout, name, entity, **config)
    spec.after_reload()
    if isinstance(spec, JointStateNode):
        binding = JointColumns(tuple((name, field, spec._ids[name]) for name, field in spec._fields.items()))
    elif isinstance(spec, LinkPoseNode):
        binding = LinkColumns(spec._ids, spec._local, spec.frame)
    elif isinstance(spec, ActuatorTargetNode):
        binding = CommandBinding(spec.kind, spec._actuator_ids, spec._command_field, spec._reference,
                                 spec._physical_target)
    else:
        binding = None
    return spec.observation_space, spec.action_space, binding
