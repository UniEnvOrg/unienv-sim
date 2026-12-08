"""Versioned component contracts. Backends subclass these; generic code and tasks depend only on them.

Arrays are on the world's backend / device; the first axis is the environment; ``mask`` selects
environments (``None``: all) and values passed for a mask hold the selected rows in env order.
"""

from __future__ import annotations

from abc import abstractmethod
from typing import Any, ClassVar, Literal, Mapping, Optional, Sequence

from .base import Component


class Contact(Component):
    """Physics. Observation: ``net_force`` (N, B, 3), the net contact force on each of the selected
    bodies of ``entity`` in the world frame; optional ``points`` (contact positions and normals, per body
    frame). Values are NaN until the first physics step after a build / reset / state write.

    ``partner=(entity, bodies)`` restricts only ``net_force`` to another ordinary rigid entity's
    canonical bodies. Neither endpoint can be a slot or slot choice. ``bodies=None`` selects all
    partner bodies. After a solve, a selected pair that does not touch contributes zero. The binding
    is fixed for the build and does not affect collisions.
    """
    kind: ClassVar[str] = "Contact"
    contract_version: ClassVar[str] = "1.1"
    role = "physics"

    def __init__(self, world, name: str, entity: str, bodies: Sequence[str] | None = None, *,
                 partner: tuple[str, Sequence[str] | None] | None = None):
        self.world, self.name, self.entity, self.bodies = world, name, entity, bodies
        self.partner = contact_partner(entity, partner)
        if self.partner is not None:
            if not world.capabilities.contact_partner_filter:
                refuse_contact_partner(world.backend_name, name, "the backend does not declare contact_partner_filter")
            validate_contact_endpoints(world.backend_name, name, contact_entity_kinds(world.scene), entity, self.partner)


def contact_partner(entity, value):
    """Normalize a build-time selector for native and functional components."""
    if value is None:
        return None
    if not isinstance(value, (tuple, list)) or len(value) != 2 or not isinstance(value[0], str) or not value[0]:
        raise ValueError("Contact partner must be (entity, bodies or None)")
    other, bodies = value
    if other == entity:
        raise ValueError(f"Contact partner {other!r} must differ from the measured entity")
    if bodies is not None:
        if isinstance(bodies, str) or not isinstance(bodies, Sequence) or any(not isinstance(b, str) for b in bodies):
            raise ValueError("Contact partner bodies must be a sequence of canonical body names or None")
        bodies = tuple(dict.fromkeys(bodies))
    return other, bodies


def contact_entity_kinds(scene):
    """Build-time endpoint kinds, including both qualified slot name forms."""
    from ..state.layout import slot_asset_key, slot_entity

    kinds = {item.name: "deformable" for item in scene.deformables}
    for slot in scene.slots:
        kinds[slot.name] = "slot"
        for choice in slot.choices:
            kinds[slot_entity(slot.name, choice.name)] = "slot"
            kinds[slot_asset_key(slot.name, choice.name)] = "slot"
    kinds.update((item.name, "rigid") for item in (*scene.robots, *scene.objects))
    return kinds


def validate_contact_endpoints(backend, name, kinds, entity, partner):
    for role, endpoint in (("measured", entity), ("partner", partner[0])):
        kind = kinds.get(endpoint)
        if kind is None:
            raise ValueError(f"Unknown Contact {role} entity {endpoint!r}")
        if kind == "slot":
            refuse_contact_partner(backend, name, f"Contact {role} selector {endpoint!r} refers to a slot or slot choice",
                                   rule="world.contact_partner.slot")
        if kind != "rigid":
            refuse_contact_partner(backend, name, f"Contact {role} entity {endpoint!r} is not an ordinary rigid entity")


def select_contact_bodies(entity, available, selected):
    """Resolve exact canonical body names, retaining selection order."""
    if selected is None:
        return tuple(available)
    selected = tuple(selected)
    if unknown := set(selected) - set(available):
        raise ValueError(f"Unknown Contact body selectors for {entity!r}: {sorted(unknown)}")
    return selected


def refuse_contact_partner(backend, name, detail, *, rule="world.contact_partner.unsupported"):
    from ..errors import unsupported
    from ..world.build_report import WORLD_RULES

    raise unsupported(WORLD_RULES, rule, f"component/{name}",
                      f"{backend}: {detail}", consumer=f"{backend}:physics", role="physics")


class IMU(Component):
    """Physics. Observation: ``lin_acc`` (N, 3), ``ang_vel`` (N, 3), ``quat`` (N, 4) of a frame of ``entity``,
    in that frame (orientation in the world frame)."""
    kind: ClassVar[str] = "IMU"
    contract_version: ClassVar[str] = "1.0"
    role = "physics"


class BodyProperties(Component):
    """Physics. Read and write mass, friction and restitution per body (for randomization).
    Inertia scales with mass. A property the backend lacks raises, naming the backend."""
    kind: ClassVar[str] = "BodyProperties"
    contract_version: ClassVar[str] = "1.0"
    role = "physics"

    @abstractmethod
    def get(self, entity: str, prop: Literal["mass", "friction", "restitution"], mask: Any = None) -> Any:
        """(n, B) values per canonical body."""

    @abstractmethod
    def set(self, entity: str, prop: Literal["mass", "friction", "restitution"], values: Any, mask: Any = None) -> None: ...


class _DeformableState(Component):
    _state_fields: tuple[str, ...]

    def __init__(self, world, name):
        self.world, self.name = world, name

    def get(self, entity: str, mask: Any = None) -> Mapping[str, Any]:
        values = self.world.state(mask=mask)[entity]
        return {key: values[key] for key in self._state_fields}

    def set(self, entity: str, fields: Mapping[str, Any], mask: Any = None) -> None:
        if unknown := fields.keys() - set(self._state_fields):
            raise ValueError(f"Unknown {self.kind} state fields: {sorted(unknown)}")
        self.world.write_state({entity: fields}, mask=mask)


class Deformables(_DeformableState):
    """Read and write canonical vertices in world coordinates without accessing the solver."""
    kind: ClassVar[str] = "Deformables"
    contract_version: ClassVar[str] = "1.0"
    role = "physics"
    _state_fields = ("vertex_pos", "vertex_vel")

    def rest_geometry(self, entity: str):
        return self.world.rest_geometry(entity)


class Particles(_DeformableState):
    """Read and write fixed-capacity slots. ``active`` changes count without renumbering slots."""
    kind: ClassVar[str] = "Particles"
    contract_version: ClassVar[str] = "1.0"
    role = "physics"
    _state_fields = ("pos", "vel", "active")

class VisualMaterials(Component):
    """Render. Changing materials and textures per environment (visual randomization). Publishes its
    changes to the viewer, so randomized looks show there too."""
    kind: ClassVar[str] = "VisualMaterials"
    contract_version: ClassVar[str] = "1.0"
    role = "render"

    @abstractmethod
    def set_material(self, entity: str, geom: Optional[str], params: Mapping[str, Any], mask: Any = None) -> None:
        """``params``: any of the PBRMaterial fields (base_color, base_color_texture, roughness, ...)."""
