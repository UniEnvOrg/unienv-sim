"""Errors raised by the build-time package resolver."""
from unienv_sim.errors import UnienvSimError


class PackageNotFound(UnienvSimError, FileNotFoundError):
    """No package matches the requested reference."""


class GatedAccessRequired(UnienvSimError):
    """The caller must accept the dataset terms before fetching packages."""


class IntegrityError(UnienvSimError):
    """Package metadata or bytes do not match the verified inventory."""
