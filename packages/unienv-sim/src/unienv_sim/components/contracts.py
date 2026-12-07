"""Component contracts (version 1.0). Backends subclass these; generic code and tasks depend only on them.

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
    frame). Values are NaN until the first physics step after a build / reset / state write."""
    kind: ClassVar[str] = "Contact"
    contract_version: ClassVar[str] = "1.0"
    role = "physics"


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
