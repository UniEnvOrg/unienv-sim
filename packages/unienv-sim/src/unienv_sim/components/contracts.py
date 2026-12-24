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


class SurfaceVelocity(Component):
    """Physics. Prescribe surface motion on fixed colliders without moving the link."""
    kind: ClassVar[str] = "SurfaceVelocity"
    contract_version: ClassVar[str] = "1.0"
    role = "physics"

    def __init__(self, world, name, entity, geoms=None, *, velocity=0):
        self.world, self.name, self.entity = world, name, entity
        if geoms is not None and (isinstance(geoms, str) or not isinstance(geoms, Sequence)
                                  or any(not isinstance(g, str) for g in geoms)):
            raise ValueError("SurfaceVelocity geoms must be a sequence of canonical collider names or None")
        self.geoms = None if geoms is None else tuple(geoms)
        self._velocity = velocity
        if hasattr(world, "bind_on_freeze"):
            world.bind_on_freeze(self._declare)
        else:
            self._declare(world)

    def _refuse(self, reason):
        from ..errors import unsupported
        from ..world.build_report import WORLD_RULES

        backend = self.world.backend_name
        raise unsupported(WORLD_RULES, "world.surface_velocity.unsupported", f"component/{self.name}",
                          f"{backend}: SurfaceVelocity {reason}", consumer=f"{backend}:physics", role="physics")

    def _declare(self, world):
        if world._compiled:
            raise ValueError("Declare SurfaceVelocity before building the world")
        kind = contact_entity_kinds(world.scene).get(self.entity)
        if kind is None:
            raise ValueError(f"Unknown SurfaceVelocity entity {self.entity!r}")
        if kind != "rigid":
            self._refuse(f"requires an ordinary rigid entity, not a {kind} ({self.entity!r})")
        world._surface_velocities.append(self)

    def _select(self, ir, fixed):
        available = [(link.name, g.name) for link in ir.links for g in link.collisions]
        names = [name for _, name in available]
        selected = names if self.geoms is None else self.geoms
        if not selected or set(selected) - set(names):
            raise ValueError(f"Invalid SurfaceVelocity geoms {selected} for {self.entity!r}; valid colliders: {names}")
        if self.geoms is not None and (len(set(selected)) != len(selected) or any(names.count(g) != 1 for g in selected)):
            raise ValueError(f"Ambiguous SurfaceVelocity collider name for {self.entity!r}: {selected}")
        pairs = available if self.geoms is None else [available[names.index(g)] for g in selected]
        parents = {joint.child: joint for joint in ir.joints}
        for link, _ in pairs:
            while link in parents and parents[link].type == "fixed":
                link = parents[link].parent
            if not fixed or link != ir.root:
                self._refuse(f"requires fixed links; {self.entity!r}/{link} is movable")
        return pairs

    @abstractmethod
    def get(self, mask: Any = None) -> Any:
        """(n, G, 6) linear then angular motion about each collider's link origin, in link axes."""

    @abstractmethod
    def set(self, velocity: Any, mask: Any = None) -> None:
        """Broadcast to (n, G, 6). Holds until changed or reset to the constructor value."""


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


class Suction(Component):
    """Breakable vacuum cup. Local +Z points from the rim towards the payload."""
    kind: ClassVar[str] = "Suction"
    contract_version: ClassVar[str] = "1.0"
    role = "physics"

    def __init__(self, world, name, entity, body, payloads, *, pose, radius, max_pull, max_shear,
                 max_torque, gap=.004, max_overlap=.001, standoff=.001, normal_angle=15.):
        import math

        from ..scene.spec import Pose

        self.world, self.name, self.entity, self.body = world, name, entity, body
        if (isinstance(payloads, str) or not isinstance(payloads, Sequence) or not payloads
                or any(not isinstance(p, str) for p in payloads) or len(set(payloads)) != len(payloads)):
            raise ValueError("Suction payloads must be a nonempty sequence of distinct names")
        self.payloads = tuple(payloads)
        if (not isinstance(pose, Pose) or len(pose.position) != 3 or len(pose.quat) != 4
                or not all(map(math.isfinite, (*pose.position, *pose.quat)))
                or not math.isclose(math.hypot(*pose.quat), 1., abs_tol=1e-5)):
            raise ValueError("Suction requires a finite link-local pose with a unit quaternion")
        self.pose = pose
        self.radius = float(radius)
        self.limits = (float(max_pull), float(max_shear), float(max_torque))
        if any(not math.isfinite(x) or x <= 0 for x in (self.radius, *self.limits)):
            raise ValueError("Suction radius and pull, shear and torque limits must be finite and positive")
        self.gap, self.max_overlap, self.standoff = float(gap), float(max_overlap), float(standoff)
        if any(not math.isfinite(x) or x < 0 for x in (self.gap, self.max_overlap, self.standoff)):
            raise ValueError("Suction gap, max_overlap and standoff must be finite and nonnegative")
        if not 0 <= normal_angle < 90:
            raise ValueError("Suction normal_angle must be in [0,90) degrees")
        self._cos = math.cos(math.radians(normal_angle))
        if hasattr(world, "bind_on_freeze"):
            world.bind_on_freeze(self._declare)
        else:
            self._declare(world)

    def _refuse(self, reason):
        from ..errors import unsupported
        from ..world.build_report import WORLD_RULES

        backend = self.world.backend_name
        raise unsupported(WORLD_RULES, "world.suction.unsupported", f"component/{self.name}",
                          f"{backend}: Suction {reason}", consumer=f"{backend}:physics", role="physics")

    def _declare(self, world):
        if world._compiled:
            raise ValueError("Declare Suction before building the world")
        self.world = world
        if any(c.name == self.name for c in world._suctions):
            raise ValueError(f"Duplicate Suction name {self.name!r}")
        if contact_entity_kinds(world.scene).get(self.entity) != "rigid" or self.entity in self.payloads:
            self._refuse("requires a rigid tool distinct from its payloads")
        world._suctions.append(self)

    @abstractmethod
    def set(self, on, mask=None):
        """Command the selected rows on/off at the next control tick."""

    @property
    @abstractmethod
    def attached(self):
        """Index in payloads per row, or -1 if released."""

    @property
    @abstractmethod
    def load(self):
        """Last solver substep's pull (N), shear (N), torque (Nm) at the cup; zero if released."""
