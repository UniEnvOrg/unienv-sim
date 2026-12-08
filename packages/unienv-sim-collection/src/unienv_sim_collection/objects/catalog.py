"""Read object catalogue entries from staged local package metadata only."""
from dataclasses import dataclass, field
import json
from math import isfinite
import os
from pathlib import Path
import re
from typing import Mapping

from unienv_sim.scene.spec import Pose
from unienv_sim_assets.licenses import Tier, package_tier
from unienv_sim_assets.ref import Version
from unienv_sim_assets.spec import read_spec

from .affordances import OrientedBounds, functional_poses, oriented_bounds, standing_poses

GRASPABLE = "box_gripper_graspable"
_COLLECTION = re.compile(r"[a-z0-9_]+")


def _number(value, label, *, zero=False):
    if type(value) not in (int, float) or not isfinite(value) or value < 0 or (not zero and value == 0):
        raise ValueError(f"Object {label} must be finite and {'nonnegative' if zero else 'positive'}")
    return float(value)


def _strings(values):
    if not isinstance(values, (list, tuple)) or any(not isinstance(v, str) or not v for v in values):
        raise ValueError("Expected a list of nonempty strings in object metadata")
    return tuple(values)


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

    @classmethod
    def from_metadata(cls, id: str, ref: str, metadata: Mapping) -> "ObjectEntry":
        """Read canonical metadata, including legacy upright and graspability hints."""
        tags = frozenset(_strings(metadata.get("tags", ())))
        graspable = metadata.get("graspable", GRASPABLE in tags)
        if type(graspable) is not bool:
            raise ValueError("Object graspable must be a boolean")
        mass, radius = metadata.get("mass"), metadata.get("radius")
        return cls(id=id, ref=ref, scale=_number(metadata.get("scale", 1.), "scale"),
                   mass=None if mass is None else _number(mass, "mass"), standing=standing_poses(metadata),
                   obb=oriented_bounds(metadata), radius=None if radius is None else _number(radius, "radius", zero=True),
                   tags=tags, graspable=graspable, functional=functional_poses(metadata),
                   language_annotations=_strings(metadata.get("language_annotations", ())))

    def to_metadata(self) -> dict:
        """JSON/TOML-compatible metadata; unknown geometry is omitted, never guessed."""
        result = {"scale": self.scale, "standing": [_pose_values(p) for p in self.standing],
                  "tags": sorted(self.tags), "graspable": self.graspable,
                  "functional": {key: _pose_values(p) for key, p in self.functional.items()},
                  "language_annotations": list(self.language_annotations)}
        if self.obb is not None:
            result["obb"] = [list(vector) for vector in self.obb]
        for key in ("mass", "radius"):
            if (value := getattr(self, key)) is not None:
                result[key] = value
        return result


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
    public_only = os.environ.get("UNIENV_SIM_ASSETS_POLICY") == "public-only"
    found = {}
    roots = os.environ.get("UNIENV_SIM_ASSETS_LOCAL", "").split(os.pathsep)
    for name in (*filter(None, roots), "library"):
        root = Path(name).expanduser().resolve()
        for path in sorted((root / "objects" / collection).glob("*")):
            if not _COLLECTION.fullmatch(path.name) or not path.resolve().is_relative_to(root) or not (path / "manifest.json").is_file():
                continue
            id = f"objects/{collection}/{path.name}"
            if (path / "package.toml").is_file():
                doc = read_spec(path / "package.toml")
                package_id, version, licenses, metadata = doc.id, doc.version, doc.licenses, doc.metadata
            else:
                doc = json.loads((path / "package.json").read_text(encoding="utf-8"))
                package_id, version = doc["id"], Version.parse(doc["version"])
                licenses, metadata = doc.get("licenses", {}), doc.get("metadata", {})
            if package_id != id:
                raise ValueError(f"Package {path} declares {package_id!r}, expected {id!r}")
            if not version.prerelease and (path.name not in found or version.precedence > found[path.name][0].precedence):
                found[path.name] = (version, package_tier(licenses.values()), metadata)
    return {name: ObjectEntry.from_metadata(name, f"local://objects/{collection}/{name}@{version}", metadata)
            for name, (version, license_tier, metadata) in sorted(found.items())
            if (not public_only or license_tier == "public") and (tier is None or license_tier == tier)}
