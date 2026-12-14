"""Validate and load an asset package's sources or composition recipe."""
from __future__ import annotations

from contextlib import AbstractContextManager, nullcontext
from dataclasses import dataclass, field, replace
from hashlib import sha256
import json
from pathlib import Path
import re
from typing import Callable, Iterable, Literal, Mapping, TYPE_CHECKING
from types import MappingProxyType

from ..scene.alternatives import Alternative, Alternatives

if TYPE_CHECKING:
    from .composition import PartInterface


_ASSET_SCHEME = re.compile(r"^([a-zA-Z][a-zA-Z0-9+.-]*):")


Tier = Literal["public", "nc", "local"]
_PUBLIC = frozenset({"Apache-2.0", "MIT", "BSD-2-Clause", "BSD-3-Clause", "CC-BY-4.0", "CC0-1.0"})


def license_tier(label: str) -> Tier:
    """Classify a package licence label; unrecognized terms are local-only."""
    if label in _PUBLIC:
        return "public"
    if "-NC-" in label or label == "LicenseRef-Tianji-Marvin":
        return "nc"
    return "local"


_TIERS = ("public", "nc", "local")


def package_tier(labels: Iterable[str]) -> Tier:
    """Use the most restrictive file's tier; no licence evidence is local-only."""
    return max(map(license_tier, labels), key=_TIERS.index, default="local")


def license_labels(value) -> tuple[str, ...]:
    """Normalize either a per-file licence map or a list of SPDX/LicenseRef labels."""
    if isinstance(value, Mapping):
        value = value.values()
    elif not isinstance(value, (list, tuple)):
        return ()
    return tuple(sorted({label for label in value if isinstance(label, str) and label.strip()}))


def read_local_package(root: Path) -> tuple[Path, dict]:
    """Read authored TOML before staged JSON, without resolving or trusting identity."""
    path = root / "package.toml"
    try:
        stream = path.open("rb")
    except FileNotFoundError:
        path = root / "package.json"
        data = json.loads(path.read_text(encoding="utf-8"))
    else:
        with stream:
            try:
                import tomllib
            except ModuleNotFoundError:  # Python 3.10
                import tomli as tomllib
            data = tomllib.load(stream)
    if not isinstance(data, dict):
        raise ValueError(f"{path}: expected a package metadata object")
    return path, data


@dataclass(frozen=True)
class ResolvedAssetSource:
    """A resolver's local source and optional verified package metadata.

    The context lets a composite resolve parts using the same policy and pins.
    """

    path: Path
    package: Mapping | None = None
    context: Callable[[], AbstractContextManager] = nullcontext
    retry: Callable[[], ResolvedAssetSource] | None = None
    digest: str | None = None  # provenance only, not a replay pin
    licenses: tuple[str, ...] = ()

    @property
    def manifest_path(self):
        return self.path if self.path.name == "manifest.json" else self.path / "manifest.json"

    def stamp(self):
        try:
            info = self.manifest_path.stat()
        except FileNotFoundError:
            return None
        return info.st_dev, info.st_ino


@dataclass(frozen=True)
class AssetManifest:
    path: Path
    canonical: str
    sources: Mapping[str, Path | Alternatives[Path]]
    strict: Mapping[str, bool]
    licenses: Mapping[str, str]
    hashes: Mapping[str, str]
    canonical_option: str | int | None = None
    name: str | None = None
    package: Mapping | None = None
    interface: PartInterface | None = None
    composition: Path | None = None
    resolved_digest: str | None = None
    resolved_licenses: tuple[str, ...] = ()
    local_provenance: Mapping | None = None
    controllers: Mapping = field(default_factory=dict)
    physics: Mapping | None = None
    urdf_mesh_axes: Literal["urdf"] | None = None
    alias: Mapping | None = None

    def with_local_provenance(self):
        """Read sibling declarations without adding identity fields to replay."""
        try:
            _, data = read_local_package(self.path.parent)
        except FileNotFoundError:
            return self
        labels = license_labels(data.get("licenses"))
        provenance = {"licenses": labels, "tier": package_tier(labels)} if labels else {}
        if attribution := data.get("attribution"):
            provenance["attribution"] = attribution
        return replace(self, local_provenance=provenance)

    def files(self):
        sources = (path for src in self.sources.values() for path in (
            (o.value for o in src.options) if isinstance(src, Alternatives) else (src,)))
        recipe = () if self.composition is None else (self.composition,)
        return tuple(dict.fromkeys((*sources, *recipe)))

    def load(self, **kwargs):
        from .asset import Asset

        return Asset.load(self.path, **kwargs)


def read_manifest(path):
    path = Path(path).expanduser().resolve()
    if path.is_dir():
        path /= "manifest.json"
    root = path.parent
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict) or data.get("version", 1) != 1:
            raise ValueError("expected a version 1 asset manifest")
        invalid = data.keys() - {"version", "name", "canonical", "canonical_option", "sources", "licenses", "hashes",
                                 "package", "interface", "composition", "controllers", "urdf_mesh_axes", "physics", "alias"}
        if invalid:
            raise ValueError(f"unknown manifest fields: {sorted(invalid)}")
        package = data.get("package")
        if "package" in data and not isinstance(package, dict):
            raise ValueError("package must be an object")
        if package is not None and "ref" in package:
            ref = package["ref"]
            match = _ASSET_SCHEME.match(ref) if isinstance(ref, str) else None
            if not match or match.end() == len(ref):
                raise ValueError("package.ref must be a URI with a scheme and nonempty target")

        def resolve(name):
            if not isinstance(name, str) or not name or "\\" in name or ":" in name:
                raise ValueError(f"expected a relative POSIX package file, got {name!r}")
            rel = Path(name)
            file = (root / rel).resolve()
            if rel.is_absolute() or ".." in rel.parts or not file.is_relative_to(root):
                raise ValueError(f"file escapes the package: {name!r}")
            if not file.is_file():
                raise ValueError(f"package file does not exist: {name!r}")
            return file

        hashes, licenses = data.get("hashes", {}), data.get("licenses", {})
        if not isinstance(hashes, dict) or not isinstance(licenses, dict):
            raise ValueError("hashes and licenses must be objects keyed by package path ('*' is allowed for licenses)")
        for file, label in licenses.items():
            if file != "*":
                resolve(file)
            if not isinstance(label, str) or not label.strip():
                raise ValueError(f"invalid license declaration for {file!r}")
        for file, digest in hashes.items():
            if not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest.lower()):
                raise ValueError(f"expected a SHA-256 digest for {file!r}")
            with resolve(file).open("rb") as stream:
                actual = sha256()
                for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                    actual.update(chunk)
                if actual.hexdigest() != digest.lower():
                    raise ValueError(f"SHA-256 mismatch for {file!r}")

        alias = None
        if "alias" in data:
            value = data["alias"]
            if (data.keys() & {"sources", "composition", "interface", "physics", "controllers", "urdf_mesh_axes"}
                    or not isinstance(value, dict) or value.keys() - {"of", "scale", "mass"}):
                raise ValueError("alias must replace the model recipe")
            pin, factor = value.get("of"), value.get("scale", 1.)
            if pin == "target/manifest.json":  # private, materialized verification recipe
                resolve(pin)
            elif not isinstance(pin, str) or not re.fullmatch(
                    r"hf://[^#@/]+/[^#@/]+/[^#@]+@=?[0-9]+\.[0-9]+\.[0-9]+"
                    r"(?:-[A-Za-z0-9.-]+)?(?:\+[A-Za-z0-9.-]+)?#sha256:[a-f0-9]{64}", pin):
                raise ValueError("alias.of must pin the target version and digest")
            if type(factor) not in (int, float) or not 0 < factor < float("inf"):
                raise ValueError("alias.scale must be positive and finite")
            recipe = {"of": pin, "scale": float(factor)}
            if "mass" in value:
                mass = value["mass"]
                if type(mass) not in (int, float) or not 0 < mass < float("inf"):
                    raise ValueError("alias.mass must be positive and finite")
                recipe["mass"] = float(mass)
            alias = MappingProxyType(recipe)
        composition = resolve(data["composition"]) if "composition" in data else None
        physics = None
        if 'physics' in data:
            from ..physics.materials import validate_physics
            physics = validate_physics(data['physics'])
        urdf_mesh_axes = data.get("urdf_mesh_axes")
        if "urdf_mesh_axes" in data and (urdf_mesh_axes != "urdf" or composition is not None):
            raise ValueError('urdf_mesh_axes must be "urdf" on a non-composite package')
        from ._controllers import controller_defaults

        controllers = controller_defaults(data.get("controllers", {}))
        if composition is not None and controllers:
            raise ValueError("Compositions must declare controllers in their recipe")
        if composition is not None and composition.suffix != ".json":
            raise ValueError("composition must reference a JSON recipe file")
        interface = None
        if "interface" in data:
            from .composition import decode_interface

            interface = decode_interface(data["interface"])
        sources, strict = {}, {}
        authored = data.get("sources", {} if composition is not None or alias else None)
        if not isinstance(authored, dict) or not authored and composition is None and not alias:
            raise ValueError("sources must be a nonempty object (unless a composition is provided)")
        for key, value in authored.items():
            if isinstance(value, str):
                sources[key] = resolve(value)
                continue
            if not isinstance(value, dict) or type(value.get("strict", True)) is not bool:
                raise ValueError(f"{key}: expected a filename or source object with boolean strict")
            if "strict" in value:
                strict[key] = value["strict"]
            if "file" in value and value.keys() <= {"file", "strict"}:
                sources[key] = resolve(value["file"])
            elif "options" in value and value.keys() <= {"options", "strict", "select", "fallback", "overrides", "_type"}:
                if not all(isinstance(o, dict) and {"priority"} <= o.keys() <= {"priority", "name", "file", "value"}
                           and ("file" in o) != ("value" in o) for o in value["options"]):
                    raise ValueError(f"{key}: each ranked option requires priority and one file")
                sources[key] = Alternatives(*(Alternative(o["priority"], resolve(o.get("file", o.get("value"))), o.get("name"))
                                               for o in value["options"]),
                                            **{k: value[k] for k in ("select", "fallback", "overrides") if k in value})
            else:
                raise ValueError(f"{key}: expected either a file or ranked options")
        canonical = data.get("canonical", "*")
        if composition is None and not alias and canonical not in sources:
            raise ValueError(f"canonical source {canonical!r} is not in sources")
        return AssetManifest(path, canonical, MappingProxyType(sources), MappingProxyType(strict),
                             MappingProxyType(licenses), MappingProxyType(hashes), data.get("canonical_option"), data.get("name"),
                             MappingProxyType(package) if package is not None else None, interface, composition,
                             controllers=controllers, physics=physics, urdf_mesh_axes=urdf_mesh_axes, alias=alias)
    except (OSError, ValueError, TypeError) as exc:
        raise ValueError(f"{path}: {exc}") from exc


def package_manifests(package):
    root = Path(package).expanduser().resolve()
    if root.is_file() or (root / "manifest.json").is_file():
        return (read_manifest(root),)
    found = tuple(read_manifest(p) for p in sorted(root.rglob("manifest.json")))
    if not found:
        raise ValueError(f"No asset manifest.json under {root}")
    return found
