"""Build-time licence classification and publication denylist checks."""
from dataclasses import dataclass
from fnmatch import fnmatchcase
from importlib.resources import files
from pathlib import Path, PurePosixPath
from typing import Mapping

from unienv_sim.assets.manifest import Tier as Tier, license_tier as license_tier, package_tier as package_tier
from unienv_sim.errors import UnienvSimError

from .spec import _mapping, _sha, _string, tomllib




class LicensePolicyError(UnienvSimError, PermissionError):
    """The package does not satisfy its licence or publication policy."""


@dataclass(frozen=True)
class LicensePolicy:
    public_only: bool = False


def _glob(parts, pattern):
    if not pattern:
        return not parts
    head, *tail = pattern
    if head == "**":
        return any(_glob(parts[i:], tail) for i in range(len(parts) + 1))
    return bool(parts) and fnmatchcase(parts[0], head) and _glob(parts[1:], tail)


def file_license(path: str, licenses: Mapping[str, str]) -> str:
    """Return the first matching rule, in TOML order, for a POSIX package path."""
    parts = PurePosixPath(path).parts
    for pattern, label in licenses.items():
        if _glob(parts, pattern.split("/")):
            return label
    raise LicensePolicyError(f"No [licenses] rule matches package file {path!r}")


@dataclass(frozen=True)
class Denylist:
    names: tuple[str, ...]
    sha256: Mapping[str, str]
    nc_only_package_ids: tuple[str, ...] = ()

    def check_package_tier(self, id: str, tier: Tier) -> None:
        if tier != "nc" and any(fnmatchcase(id, pattern) for pattern in self.nc_only_package_ids):
            raise LicensePolicyError(f"{id} requires the gated NC lane; refusing tier {tier!r}")

    def check(self, path: str, sha256: str):
        """Refuse publication of a name or content match, independent of its declared licence."""
        parts = tuple(part.casefold() for part in PurePosixPath(path).parts)
        for pattern in self.names:
            if any(fnmatchcase(part, pattern.casefold()) for part in parts):
                raise LicensePolicyError(f"Denylisted file {path!r} matches legacy name {pattern!r}")
        if source := self.sha256.get(sha256):
            raise LicensePolicyError(f"Denylisted file {path!r} matches the SHA-256 of {source!r}")


def read_denylist(path: Path | None = None) -> Denylist:
    """Read the installed publication denylist, or an explicitly supplied file."""
    resource = files(__package__).joinpath("denylist.toml") if path is None else Path(path)
    with resource.open("rb") as stream:
        data = tomllib.load(stream)
    names = data.get("names", [])
    nc_ids = data.get("nc_only_package_ids", [])
    if not isinstance(names, list) or not isinstance(nc_ids, list):
        raise ValueError("denylist.names and denylist.nc_only_package_ids must be arrays of patterns")
    return Denylist(tuple(_string(pattern, "denylist.names") for pattern in names),
                    {_sha(digest, "denylist.sha256"): _string(name, "denylist source")
                     for digest, name in _mapping(data.get("sha256", {}), "denylist.sha256").items()},
                    tuple(_string(pattern, "denylist.nc_only_package_ids") for pattern in nc_ids))
