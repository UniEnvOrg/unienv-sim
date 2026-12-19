"""Construction-time edits of the portable scene, with ownership diagnostics."""

from collections.abc import Mapping
from copy import copy, deepcopy
from dataclasses import fields, is_dataclass

from ..errors import UnienvSimError
from .native import NativeElement
from .spec import (
    CameraSpec,
    DeformableSpec,
    ObjectSlot,
    ObjectSpec,
    PhysicsSpec,
    RenderSpec,
    RobotSpec,
    SplatSpec,
    StainSpec,
    ContactPairsSpec,
)

_GROUPS = {"robots": RobotSpec, "objects": ObjectSpec, "slots": ObjectSlot, "deformables": DeformableSpec,
           "cameras": CameraSpec, "splats": SplatSpec, "stains": StainSpec, "native_elements": NativeElement}


class SceneOpenError(UnienvSimError, RuntimeError):
    """An operation depends on the complete, frozen scene."""


def _detach(value):
    from ..assets.asset import Asset

    # Assets are reusable resources with cached handles; only the scene graph is copied.
    if isinstance(value, NativeElement):
        return NativeElement(value.name, value.backend, value.kind, value.data, value.callback)
    if isinstance(value, Asset):
        return value
    if is_dataclass(value):
        result = copy(value)
        for field in fields(value):
            object.__setattr__(result, field.name, _detach(getattr(value, field.name)))
        return result
    if isinstance(value, Mapping):
        return {k: _detach(v) for k, v in value.items()}
    if isinstance(value, tuple):
        return tuple(map(_detach, value))
    if isinstance(value, list):
        return list(map(_detach, value))
    return deepcopy(value)


def _owner(value):
    value = getattr(value, "name", value)
    if not isinstance(value, str) or not value:
        raise ValueError("A scene owner must be a node with a name or a nonempty string")
    return value


class SceneContributions:
    """Edit through the methods; reads return detached specs, never mutable scene storage."""

    def __init__(self, scene):
        self._spec = _detach(scene)
        self._frozen = False
        self._locations = {}
        self._edited_by = set()
        self._owners = {name: _owner(scene.owners.get(name, "base")) for name in ("_lighting", "_physics", "_render")}
        if scene.backdrop is not None:
            self._owners["_backdrop"] = _owner(scene.owners.get("_backdrop", "base"))
        for group in _GROUPS:
            setattr(self._spec, group, tuple(getattr(self._spec, group)))
            for element in getattr(self._spec, group):
                self._register(group, element.name, _owner(scene.owners.get(element.name, "base")))

    @property
    def frozen(self):
        return self._frozen

    def __getattr__(self, name):
        if name in {*_GROUPS, "backdrop", "lighting", "physics", "render", "control_dt", "metadata", "fallback_policy", "visual_quality", "collision_quality"}:
            return _detach(getattr(self._spec, name))
        raise AttributeError(name)

    def __setattr__(self, name, value):
        if not name.startswith("_"):
            raise AttributeError(f"Use scene contribution methods to change {name!r} with an explicit owner")
        super().__setattr__(name, value)

    def entity_names(self):
        return self._spec.entity_names()

    @property
    def owners(self):
        return {**self._owners, **{f"{slot.name}/{choice.name}": self._owners[slot.name]
                                  for slot in self._spec.slots for choice in slot.choices}}

    def snapshot(self):
        """A detached SceneSpec, including provenance. It can be edited independently."""
        spec = _detach(self._spec)
        spec.owners = self.owners
        return spec

    def to_dict(self):
        return self.snapshot().to_dict()

    def _freeze(self, resolved):
        self._spec = resolved
        self._frozen = True

    def _check(self, name, owner):
        owner = _owner(owner)
        if self.frozen:
            raise RuntimeError(f"Scene is frozen: {owner!r} cannot edit {name!r} "
                               f"(owner {self._owners.get(name, '<none>')!r})")
        self._edited_by.add(owner)
        return owner

    def _register(self, group, name, owner):
        if name in self._owners:
            raise ValueError(f"Scene element {name!r} from {owner!r} already exists (owner {self._owners[name]!r})")
        self._owners[name], self._locations[name] = owner, group

    def add(self, element, *, owner="base"):
        self._add(element, owner)

    def _add(self, element, owner, group=None):
        group = next((g for g, cls in _GROUPS.items() if isinstance(element, cls)), None) if group is None else group
        if group is None or not isinstance(element, _GROUPS[group]):
            raise TypeError(f"Cannot add {type(element).__name__} as a {group or 'scene element'}")
        owner = self._check(element.name, owner)
        element = _detach(element)
        self._register(group, element.name, owner)
        setattr(self._spec, group, (*getattr(self._spec, group), element))

    def remove(self, name, *, owner="base"):
        self._check(name, owner)
        if name not in self._locations:
            raise ValueError(f"No removable scene element {name!r}")
        group = self._locations.pop(name)
        self._owners.pop(name)
        setattr(self._spec, group, tuple(e for e in getattr(self._spec, group) if e.name != name))

    def replace(self, element, *, owner="base"):
        name = element.name
        owner = self._check(name, owner)
        if name not in self._locations:
            raise ValueError(f"No replaceable scene element {name!r}")
        old = self._locations[name]
        new = next((g for g, cls in _GROUPS.items() if isinstance(element, cls)), None)
        if new is None:
            raise TypeError(f"Cannot replace {name!r} with {type(element).__name__}")
        element = _detach(element)
        if old == new:
            setattr(self._spec, old, tuple(element if e.name == name else e for e in getattr(self._spec, old)))
        else:
            setattr(self._spec, old, tuple(e for e in getattr(self._spec, old) if e.name != name))
            setattr(self._spec, new, (*getattr(self._spec, new), element))
        self._owners[name], self._locations[name] = owner, new

    def require_union_forces(self, *, owner="base"):
        """Register a control-step consumer of contact pair normal forces."""
        self._check("_contact_pairs", owner)
        spec = self._spec.contact_pairs
        self._spec.contact_pairs = ContactPairsSpec(spec.capacity) if spec else ContactPairsSpec()

    def set_backdrop(self, backdrop, *, owner="base"):
        owner = self._check("_backdrop", owner)
        self._spec.backdrop = _detach(backdrop)
        self._owners["_backdrop"] = owner

    def set_lighting(self, lighting, *, owner="base"):
        owner = self._check("_lighting", owner)
        self._spec.lighting = _detach(lighting)
        self._owners["_lighting"] = owner

    def _set_fallback_policy(self, policy):
        from .fallbacks import normalize_fallback_policy

        if self.frozen:
            raise SceneOpenError("fallback_policy must be set before the world freezes")
        self._spec.fallback_policy = normalize_fallback_policy(policy)

    def set_physics(self, physics: PhysicsSpec, *, owner="base"):
        owner = self._check("_physics", owner)
        self._spec.physics = _detach(physics)
        self._owners["_physics"] = owner

    def set_render(self, render: RenderSpec, *, owner="base"):
        owner = self._check("_render", owner)
        self._spec.render = _detach(render)
        self._owners["_render"] = owner

    def add_robot(self, element, *, owner="base"):
        self._add(element, owner, "robots")

    def add_object(self, element, *, owner="base"):
        self._add(element, owner, "objects")

    def add_slot(self, element, *, owner="base"):
        self._add(element, owner, "slots")

    def add_deformable(self, element, *, owner="base"):
        self._add(element, owner, "deformables")

    def add_camera(self, element, *, owner="base"):
        self._add(element, owner, "cameras")

    def add_splat(self, element, *, owner="base"):
        self._add(element, owner, "splats")

    def add_native_element(self, element, *, owner="base"):
        self._add(element, owner, "native_elements")
