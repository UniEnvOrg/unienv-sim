"""Typed component facades for a hosted physics world (no native handles on the wire)."""
from functools import partial

from ..components import BodyProperties, Contact, Deformables, Particles


class HostedContact(Contact):
    after_reload_priorities = {-50}

    def __init__(self, world, name, entity, bodies=None, *, provider=None, partner=None):
        super().__init__(world, name, entity, bodies, partner=partner)
        self.bodies = None if bodies is None else tuple(bodies)
        self._provider = provider
        if self.partner is not None:
            # Installed hosted Contact providers may author native build inputs.
            # This runs the same declaration as the local MuJoCo component.
            from ..plugins.registry import resolve_component

            cls = resolve_component(world.backend_name, "Contact", impl=provider)
            cls(world, name, entity, self.bodies, partner=self.partner)

    def after_reload(self, *, priority=0, mask=None):
        args = self.entity, self.bodies, self._provider
        kwargs = {"partner": self.partner} if self.partner is not None else {}
        self.observation_space = self.world._call("contact_bind", self.name, *args, mask, **kwargs)
        self.world._bound_contacts[self.name] = args, kwargs

    def get_observation(self, mask=None):
        return self.world._call("contact_read", self.name, mask)


class HostedBodyProperties(BodyProperties):
    def __init__(self, world, name="body_properties", *, provider=None):
        self.world, self.name, self._provider = world, name, provider

    def get(self, entity, prop, mask=None):
        return self.world._call("body_properties_get", self.name, self._provider, entity, prop, mask)

    def set(self, entity, prop, values, mask=None):
        self.world._host_caches.drop()
        self.world._call("body_properties_set", self.name, self._provider, entity, prop, values, mask)


_ADAPTERS = {"Contact": HostedContact, "BodyProperties": HostedBodyProperties}
_PORTABLE = {"Deformables": Deformables, "Particles": Particles}


def is_hosted_safe(component):
    return type(component) in (*_ADAPTERS.values(), *_PORTABLE.values())


def _check(spec, kind):
    if not spec.physics or kind not in spec.physics.hosted_components or kind not in _ADAPTERS:
        raise ValueError(f"{spec.name}: component {kind!r} is unavailable with hosted physics")
    from ..plugins.registry import supports_component_contract

    if not supports_component_contract(spec, kind):
        raise ValueError(f"{spec.name}: hosted {kind} has an incompatible component contract")


def resolve_hosted_component(spec, kind, provider):
    if kind in _PORTABLE and spec.physics and kind in spec.physics.components and provider is None:
        return _PORTABLE[kind]
    _check(spec, kind)
    from ..plugins.registry import configured_implementation

    return partial(_ADAPTERS[kind], provider=provider or configured_implementation(f"{spec.name}:{kind}"))


class HostComponents:
    """Instances owned by one physics build; only dispatch named contract operations."""

    def __init__(self, world, spec):
        self.world, self.spec = world, spec
        self.contacts, self.body_properties = {}, {}

    def _new(self, kind, provider, *args, **kwargs):
        _check(self.spec, kind)
        from ..plugins.registry import resolve_component

        return resolve_component(self.spec.name, kind, impl=provider)(self.world, *args, **kwargs)

    def contact_bind(self, name, entity, bodies, provider, mask, *, partner=None):
        kwargs = {"partner": partner} if partner is not None else {}
        node = self._new("Contact", provider, name, entity, bodies, **kwargs)
        for priority in sorted(node.after_reload_priorities, reverse=True):
            node.after_reload(priority=priority, mask=mask)
        self.contacts[name] = node
        return node.observation_space

    def contact_read(self, name, mask):
        if name not in self.contacts:
            raise ValueError(f"Hosted Contact {name!r} is not bound for this build")
        return self.contacts[name].get_observation(mask=mask)

    def _properties(self, name, provider, prop):
        if prop not in ("mass", "friction", "restitution"):
            raise ValueError(f"Unknown BodyProperties property {prop!r}")
        key = name, provider
        if key not in self.body_properties:
            self.body_properties[key] = self._new("BodyProperties", provider, name)
        return self.body_properties[key]

    def body_properties_get(self, name, provider, entity, prop, mask):
        return self._properties(name, provider, prop).get(entity, prop, mask=mask)

    def body_properties_set(self, name, provider, entity, prop, values, mask):
        self._properties(name, provider, prop).set(entity, prop, values, mask=mask)
