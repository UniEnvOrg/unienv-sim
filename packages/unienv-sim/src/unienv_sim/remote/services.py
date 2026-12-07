"""Resolve simulator and auxiliary RPC services without importing native engines."""
from dataclasses import dataclass

from ..plugins import get_backend
from ..plugins.registry import load_symbol
from ..plugins.spec import Hosting


@dataclass(frozen=True)
class ServiceSpec:
    name: str
    endpoint: str
    hosting: Hosting


# Built-in auxiliary service declarations. Simulators are discovered using
# the installed backend specs, not duplicated here.
_SERVICES = {service.name: service for service in (
    ServiceSpec("curobo", "unienv_sim.planning._remote:PlanningEndpoint", Hosting(extras=None)),
)}


def service_spec(name):
    """Descriptor for transport startup; the endpoint is not loaded here."""
    return _SERVICES[name] if name in _SERVICES else get_backend(name)


def service_endpoint(spec):
    if isinstance(spec, ServiceSpec):
        return load_symbol(spec.endpoint)
    from .endpoint import Endpoint

    return Endpoint
