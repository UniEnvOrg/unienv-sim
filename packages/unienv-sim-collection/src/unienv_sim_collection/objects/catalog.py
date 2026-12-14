"""Read local object catalogue entries and match language to pinned packages."""
import json
import os
import re
from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from math import isfinite
from pathlib import Path

from unienv_sim.scene.spec import Pose
from unienv_sim_assets.errors import IntegrityError
from unienv_sim_assets.licenses import Tier, package_tier
from unienv_sim_assets.ref import AssetRef, Version, _version_spec, parse_ref
from unienv_sim_assets.resolver import _digest, _Resolver
from unienv_sim_assets.spec import ExternalSpec, package_digest, read_lock, read_spec

from .affordances import (
    OrientedBounds,
    functional_poses,
    oriented_bounds,
    standing_poses,
)

GRASPABLE = "box_gripper_graspable"
_COLLECTION = re.compile(r"[a-z0-9_]+")
_AXES = frozenset(sign + axis for sign in "+-" for axis in "xyz")


def _room_label(value, field):
    if value is not None and (not isinstance(value, str) or not _COLLECTION.fullmatch(value)):
        raise ValueError(f"Object {field} must be a lower-case label")
    return value


def _axis(value, field):
    if value is not None and (not isinstance(value, str) or value not in _AXES and
                              not (field == "front" and value == "none")):
        raise ValueError(f"Object {field} must be a signed axis" + (" or 'none'" if field == "front" else ""))
    return value


def _number(value, label, *, zero=False):
    if type(value) not in (int, float) or not isfinite(value) or value < 0 or (not zero and value == 0):
        raise ValueError(f"Object {label} must be finite and {'nonnegative' if zero else 'positive'}")
    return float(value)


def _strings(values):
    if not isinstance(values, (list, tuple)) or any(not isinstance(v, str) or not v for v in values):
        raise ValueError("Expected a list of nonempty strings in object metadata")
    return tuple(values)


_PROVENANCE_SOURCES = frozenset({"visual-review", "source-metadata", "source-name"})


def _noun(value, label):
    if not isinstance(value, str) or not value or value != value.strip() or value != value.lower():
        raise ValueError(f"Object {label} must be a nonempty lower-case phrase")
    return value


def _language(metadata):
    """Validated everyday noun, synonyms, part nouns, provenance and annotations."""
    noun = metadata.get("noun")
    aliases = _strings(metadata.get("noun_aliases", ()))
    parts = metadata.get("part_nouns", {})
    provenance = metadata.get("language_provenance")
    if noun is not None:
        _noun(noun, "noun")
    for alias in aliases:
        _noun(alias, "noun alias")
    if (aliases or parts) and noun is None:
        raise ValueError("Object noun_aliases and part_nouns require a noun")
    if len(set(aliases)) != len(aliases) or noun in aliases:
        raise ValueError("Object noun_aliases must be distinct synonyms of the noun")
    if not isinstance(parts, Mapping) or any(not isinstance(k, str) or not k for k in parts):
        raise ValueError("Object part_nouns must map part names to nouns")
    parts = {key: _noun(value, f"part noun {key!r}") for key, value in parts.items()}
    if provenance is not None:
        if (not isinstance(provenance, Mapping) or provenance.get("source") not in _PROVENANCE_SOURCES
                or provenance.keys() - {"source", "reviewed", "basis"}
                or any(not isinstance(provenance.get(k, ""), str) for k in ("reviewed", "basis"))):
            raise ValueError(f"Object language_provenance needs source in {sorted(_PROVENANCE_SOURCES)} "
                             "and optional string reviewed/basis")
        provenance = dict(provenance)
    elif noun is not None:
        raise ValueError("Object noun requires language_provenance")
    return {"noun": noun, "noun_aliases": aliases, "part_nouns": parts, "language_provenance": provenance,
            "language_annotations": _strings(metadata.get("language_annotations", ()))}


def _pose_values(pose):
    return [*pose.position, *pose.quat]


@dataclass(frozen=True)
class ObjectEntry:
    """A pinned object package and its build-time affordance data."""

    id: str
    ref: str
    scale: float = 1.
    mass: float | None = None
    standing: tuple[Pose, ...] = (Pose(),)
    obb: OrientedBounds | None = None
    radius: float | None = None
    tags: frozenset[str] = frozenset()
    graspable: bool = False
    functional: Mapping[str, Pose] = field(default_factory=dict)
    language_annotations: tuple[str, ...] = ()
    #: Validated everyday noun for instructions; never a generic class such as "household item".
    noun: str | None = None
    noun_aliases: tuple[str, ...] = ()
    #: Articulated fixtures: link or part name -> everyday part noun (door, handle, drawer).
    part_nouns: Mapping[str, str] = field(default_factory=dict)
    #: How the noun was established: source, reviewed date, basis.
    language_provenance: Mapping[str, str] | None = None
    category: str | None = None
    material_class: str | None = None
    front: str | None = None
    up: str | None = None
    fixed: bool = False

    @classmethod
    def from_metadata(cls, id: str, ref: str, metadata: Mapping, *, frame: Mapping | None = None) -> "ObjectEntry":
        """Read placement, affordance and room-classification metadata."""
        tags = frozenset(_strings(metadata.get("tags", ())))
        graspable = metadata.get("graspable", GRASPABLE in tags)
        fixed = metadata.get("fixed", False)
        for name, value in (("graspable", graspable), ("fixed", fixed)):
            if type(value) is not bool:
                raise ValueError(f"Object {name} must be a boolean")
        frame = frame or {}
        mass, radius = metadata.get("mass"), metadata.get("radius")
        return cls(id=id, ref=ref, scale=_number(metadata.get("scale", 1.), "scale"),
                   mass=None if mass is None else _number(mass, "mass"), standing=standing_poses(metadata),
                   obb=oriented_bounds(metadata), radius=None if radius is None else _number(radius, "radius", zero=True),
                   tags=tags, graspable=graspable, functional=functional_poses(metadata),
                   **_language(metadata),
                   category=_room_label(metadata.get("category"), "category"),
                   material_class=_room_label(metadata.get("material_class"), "material_class"),
                   front=_axis(frame.get("front", metadata.get("front")), "front"),
                   up=_axis(frame.get("up", metadata.get("up")), "up"), fixed=fixed)

    def to_metadata(self) -> dict:
        """JSON/TOML-compatible metadata; unknown geometry is omitted, never guessed."""
        result = {"scale": self.scale, "standing": [_pose_values(p) for p in self.standing],
                  "tags": sorted(self.tags), "graspable": self.graspable,
                  "functional": {key: _pose_values(p) for key, p in self.functional.items()},
                  "language_annotations": list(self.language_annotations)}
        if self.obb is not None:
            result["obb"] = [list(vector) for vector in self.obb]
        if self.noun is not None:
            result.update(noun=self.noun, noun_aliases=list(self.noun_aliases), part_nouns=dict(self.part_nouns),
                          language_provenance=dict(self.language_provenance))
        for key in ("mass", "radius", "category", "material_class", "front", "up"):
            if (value := getattr(self, key)) is not None:
                result[key] = value
        if self.fixed:
            result["fixed"] = True
        return result


@dataclass(frozen=True)
class _CatalogPackage:
    version: Version
    tier: Tier
    metadata: Mapping
    frame: Mapping | None
    path: Path
    external: tuple[ExternalSpec, ...]


def _is_package(path):
    """A staged package, or an authored library package with its lock."""
    return (path / "manifest.json").is_file() or ((path / "package.toml").is_file()
                                                   and (path / "package.lock.json").is_file())


def _discover(collection, *, name=None, tier=None) -> dict[str, _CatalogPackage]:
    """Select stable local packages, restricting the scan to one id when given."""
    public_only = os.environ.get("UNIENV_SIM_ASSETS_POLICY") == "public-only"
    found = {}
    roots = os.environ.get("UNIENV_SIM_ASSETS_LOCAL", "").split(os.pathsep)
    for root_name in (*filter(None, roots), "library"):
        root = Path(root_name).expanduser().resolve()
        for path in sorted((root / "objects" / collection).glob(name or "*")):
            if not _COLLECTION.fullmatch(path.name) or not path.resolve().is_relative_to(root) or not _is_package(path):
                continue
            id = f"objects/{collection}/{path.name}"
            if (path / "package.toml").is_file():
                doc = read_spec(path / "package.toml")
                package_id, version, licenses, metadata = doc.id, doc.version, doc.licenses, doc.metadata
                frame, external = doc.frame, doc.external
            else:
                doc = json.loads((path / "package.json").read_text(encoding="utf-8"))
                package_id, version = doc["id"], Version.parse(doc["version"])
                licenses, metadata = doc.get("licenses", {}), doc.get("metadata", {})
                frame, external = doc.get("frame"), ()
            if package_id != id:
                raise ValueError(f"Package {path} declares {package_id!r}, expected {id!r}")
            previous = found.get(path.name)
            if not version.prerelease and (previous is None or version.precedence > previous.version.precedence):
                found[path.name] = _CatalogPackage(version, package_tier(licenses.values()), metadata, frame, path, external)
    return {key: package for key, package in sorted(found.items())
            if (not public_only or package.tier == "public") and (tier is None or package.tier == tier)}


def load_catalog(collection: str, *, tier: Tier | None = "public") -> dict[str, ObjectEntry]:
    """Read staged ``objects/<collection>`` packages; no Hub or mesh reads.

    Roots are ordered as in A2; the highest stable version wins and root order
    breaks ties. Licence tier is derived from declarations, not a metadata tag.
    """
    collection = collection.removeprefix("objects/")
    if not _COLLECTION.fullmatch(collection):
        raise ValueError(f"Invalid object collection {collection!r}")
    if tier not in (None, "public", "nc", "local"):
        raise ValueError(f"Invalid object catalogue tier {tier!r}")
    return {name: ObjectEntry.from_metadata(name, f"local://objects/{collection}/{name}@{package.version}",
                                            package.metadata, frame=package.frame)
            for name, package in _discover(collection, tier=tier).items()}


def _object_pin(ref: str) -> tuple[AssetRef, Version]:
    # Local resolver refs do not carry digests; check an optional lock digest here.
    if isinstance(ref, str) and ref.startswith("local://") and "#" in ref:
        text, digest = ref.split("#", 1)
        pin = replace(parse_ref(text), digest=_digest(digest))
    else:
        pin = parse_ref(ref)
    parts = pin.id.split("/")
    if not (pin.local or pin.repo) or len(parts) != 3 or parts[0] != "objects" or pin.spec is None:
        raise ValueError(f"Expected a pinned hf:// or local:// object reference, got {ref!r}")
    kind, version = _version_spec(pin.spec)
    if kind != "exact":
        raise ValueError(f"Expected an exact object version, got {ref!r}")
    return pin, version


def _geometry(hashes):
    return {path: digest for path, digest in hashes.items() if path not in ("package.json", "manifest.json")}


def _matches_inventory(current, pin, *, exact, offline):
    if exact and pin.digest is None:
        return True
    try:
        lock = read_lock(current.path / "package.lock.json")
        files = lock.all_files(current.external)
        if package_digest(files, alias_parts=lock.parts if "alias" in lock.parts else None) != lock.digest:
            return False
        if exact:
            return lock.digest == pin.digest
        # Select just this version, without resolving parts or materializing any archives.
        resolver = _Resolver(policy=None, offline=offline, token=None, metadata_only=True)
        entry = resolver._select(pin, prefer_cached=True)
    except (FileNotFoundError, IntegrityError, ValueError):
        return False
    if pin.digest and entry.package.digest != pin.digest:
        return False
    pinned = entry.inventory.hashes if entry.inventory is not None else entry.hashes
    return pinned is not None and _geometry(files) == _geometry(pinned)


def language_for(ref: str, *, offline: bool = True) -> dict:
    """Return language for an exact object pin or a geometry-identical newer patch.

    Accept ``hf://`` or ``local://`` references to ``objects/<collection>/<name>``
    with an exact version and optional SHA-256 digest. Malformed pins raise
    ValueError. Missing inventories and digest mismatches return ``{}``.
    With ``offline=False`` only resolver metadata may be fetched, never archives.
    """
    pin, version = _object_pin(ref)
    _, collection, name = pin.id.split("/")
    current = _discover(collection, name=name).get(name)
    if current is None:
        return {}
    exact = current.version == version
    if not exact and ((current.version.major, current.version.minor) != (version.major, version.minor)
                      or current.version.precedence <= version.precedence):
        return {}
    if not _matches_inventory(current, pin, exact=exact, offline=offline):
        return {}
    metadata = current.metadata
    fields = {key: metadata[key] for key in _language(metadata) if key in metadata}
    return {**fields, "source_version": str(current.version), "matched": "exact" if exact else "geometry"}
