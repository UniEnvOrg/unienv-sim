"""Build-time licence classification and publication denylist checks."""
from dataclasses import dataclass
from fnmatch import fnmatchcase
from importlib.resources import files
from pathlib import Path, PurePosixPath
from typing import Iterable, Literal, Mapping

from unienv_sim.errors import UnienvSimError

from .spec import _mapping, _sha, _string, tomllib


Tier = Literal["public", "nc", "local"]
_TIERS = ("public", "nc", "local")
_PUBLIC = frozenset({"Apache-2.0", "MIT", "BSD-2-Clause", "BSD-3-Clause", "CC-BY-4.0", "CC0-1.0"})


class LicensePolicyError(UnienvSimError, PermissionError):
    """The package does not satisfy its licence or publication policy."""


@dataclass(frozen=True)
class LicensePolicy:
    public_only: bool = False


def license_tier(label: str) -> Tier:
    if label in _PUBLIC:
        return "public"
    if "-NC-" in label or label == "LicenseRef-Tianji-Marvin":
        return "nc"
    return "local"


def package_tier(labels: Iterable[str]) -> Tier:
    """Use the most restrictive file's tier; no licence evidence is local-only."""
    return max(map(license_tier, labels), key=_TIERS.index, default="local")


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
    if not isinstance(names, list):
        raise ValueError("denylist.names must be an array of patterns")
    return Denylist(tuple(_string(pattern, "denylist.names") for pattern in names),
                    {_sha(digest, "denylist.sha256"): _string(name, "denylist source")
                     for digest, name in _mapping(data.get("sha256", {}), "denylist.sha256").items()})
