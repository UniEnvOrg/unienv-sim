"""Parse library package references; no registry or filesystem access."""
from dataclasses import dataclass
import re


_NUMBER = r"(?:0|[1-9][0-9]*)"
_IDENTIFIER = r"[a-zA-Z0-9-]+"
_VERSION = re.compile(rf"({_NUMBER})\.({_NUMBER})\.({_NUMBER})(?:-({_IDENTIFIER}(?:\.{_IDENTIFIER})*))?"
                      rf"(?:\+({_IDENTIFIER}(?:\.{_IDENTIFIER})*))?")
_PREFIX = re.compile(rf"{_NUMBER}(?:\.{_NUMBER})?")
_SHA256 = re.compile(r"[a-f0-9]{64}")
_ID = re.compile(r"[a-z0-9_]+(?:/[a-z0-9_]+)+")
_REPO = re.compile(r"[a-zA-Z0-9_.-]+/[a-zA-Z0-9_.-]+")
_SHORT_REPOS = frozenset({"unienv-sim-assets", "unienv-sim-assets-nc"})


@dataclass(frozen=True)
class Version:
    """A SemVer version; build metadata distinguishes exact versions, not precedence."""

    major: int
    minor: int
    patch: int
    prerelease: tuple[str, ...] = ()
    build: tuple[str, ...] = ()

    @classmethod
    def parse(cls, text: str) -> "Version":
        match = _VERSION.fullmatch(text)
        if match is None:
            raise ValueError(f"Invalid semantic version {text!r}")
        major, minor, patch, pre, build = match.groups()
        pre = tuple(pre.split(".")) if pre else ()
        if any(p.isdigit() and len(p) > 1 and p.startswith("0") for p in pre):
            raise ValueError(f"Invalid semantic version {text!r}: leading zero in prerelease")
        return cls(int(major), int(minor), int(patch), pre, tuple(build.split(".")) if build else ())

    @property
    def precedence(self):
        pre = tuple((0, int(p)) if p.isdigit() else (1, p) for p in self.prerelease)
        return self.major, self.minor, self.patch, not pre, pre

    def __str__(self):
        pre = "-" + ".".join(self.prerelease) if self.prerelease else ""
        build = "+" + ".".join(self.build) if self.build else ""
        return f"{self.major}.{self.minor}.{self.patch}{pre}{build}"


INITIAL_VERSION = Version(0, 1, 0)


def _version_spec(spec):
    if spec.startswith("^"):
        value = spec[1:]
        if _PREFIX.fullmatch(value):
            value += ".0" * (2 - value.count("."))
        return "caret", Version.parse(value)
    if _PREFIX.fullmatch(spec) and "." in spec:
        return "prefix", Version.parse(spec + ".0")
    return "exact", Version.parse(spec.removeprefix("="))


def _package_id(value):
    if not isinstance(value, str) or not _ID.fullmatch(value):
        raise ValueError(f"Invalid package id {value!r}; expected slash-separated lowercase identifiers")
    return value


@dataclass(frozen=True)
class AssetRef:
    """A short library selector or an ``hf://`` or ``local://`` package reference."""

    id: str
    spec: str | None = None
    repo: str | None = None
    digest: str | None = None
    local: bool = False

    def matches(self, version: Version) -> bool:
        """Match a version against the selector. Yank policy is separate."""
        if self.spec is None:
            return True
        kind, value = _version_spec(self.spec)
        if kind == "exact":
            return value == version
        if kind == "prefix":
            return (value.major, value.minor) == (version.major, version.minor)
        return (version.major == value.major and (value.major != 0 or version.minor == value.minor)
                and version.precedence >= value.precedence)

    def __str__(self):
        prefix = "local://" if self.local else f"hf://{self.repo}/" if self.repo is not None else ""
        spec = f"@{self.spec}" if self.spec is not None else ""
        digest = f"#{self.digest}" if self.digest is not None else ""
        return f"{prefix}{self.id}{spec}{digest}"


def parse_ref(text: str) -> AssetRef:
    """Parse the documented ref forms, preserving the spelling of the selector."""
    if not isinstance(text, str):
        raise ValueError(f"Expected an asset reference string, got {text!r}")
    path, hashmark, digest = text.partition("#")
    if hashmark and not (digest.startswith("sha256:") and _SHA256.fullmatch(digest[7:])):
        raise ValueError(f"Invalid SHA-256 in asset reference {text!r}")
    path, at, spec = path.partition("@")
    if at:
        _version_spec(spec)
    repo = None
    local = path.startswith("local://")
    if path.startswith("hf://"):
        head, _, tail = path[5:].partition("/")
        if head in _SHORT_REPOS:
            repo, path = head, tail
        else:
            name, _, path = tail.partition("/")
            repo = f"{head}/{name}"
            if not _REPO.fullmatch(repo) or head in {".", ".."} or name in {".", ".."}:
                raise ValueError(f"Invalid Hugging Face repo {repo!r}")
    elif hashmark:
        raise ValueError("A digest is only supported on an hf:// asset reference")
    if local:
        path = path.removeprefix("local://")
    return AssetRef(_package_id(path), spec if at else None, repo, digest if hashmark else None, local=local)
