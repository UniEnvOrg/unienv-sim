"""Load authored package TOML and staged JSON locks without accessing asset bytes."""
from dataclasses import dataclass
from hashlib import sha256
import json
import math
from pathlib import PurePosixPath, Path
import re
from typing import Iterable, Mapping

try:
    import tomllib
except ModuleNotFoundError:  # Python 3.10
    import tomli as tomllib

from .ref import INITIAL_VERSION, Version, _package_id, _SHA256, _version_spec, parse_ref


_ROBOT_PARTS = {"arms": "arm", "eefs": "eef", "mounts": "mount", "bases": "base", "cameras": "camera"}
_KINDS = frozenset({*_ROBOT_PARTS.values(), "assembled", "object", "fixture", "scene", "layout", "hdri", "texture", "material"})
UPSTREAM_PATH_NOTICE = ("Pinned upstream USD metadata retains absolute authoring paths from the source; "
                        "they are not file references and are unchanged.")
_GIT_REV = re.compile(r"[0-9a-f]{40}")


def _mapping(value, field):
    if not isinstance(value, dict):
        raise ValueError(f"{field} must be a table/object")
    return value


def _string(value, field):
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field} must be a nonempty string")
    return value


def _path(value, field, *, root=False):
    _string(value, field)
    path = PurePosixPath(value)
    if root and value == ".":
        return value
    if path.is_absolute() or path.as_posix() != value or ".." in path.parts or value == "." or "\\" in value or ":" in value:
        raise ValueError(f"{field} must be a relative POSIX path inside the package: {value!r}")
    return value


def _sha(value, field):
    if not isinstance(value, str) or not _SHA256.fullmatch(value):
        raise ValueError(f"{field} must be a lowercase SHA-256 hex digest")
    return value


def _hashes(value, field):
    return {_path(path, field): _sha(digest, f"{field}.{path}")
            for path, digest in _mapping(value, field).items()}


def _rev(value, field):
    if not isinstance(value, str) or not _GIT_REV.fullmatch(value):
        raise ValueError(f"{field} must be a full Git commit hash")
    return value


def _exact_ref(value, field, *, published_part=False):
    ref = parse_ref(_string(value, field))
    if ref.spec is None or _version_spec(ref.spec)[0] != "exact":
        raise ValueError(f"{field} must be an exact part reference")
    if published_part and ref.repo is None:
        raise ValueError(f"{field} must be an explicit hf:// reference in a published package")
    return value


@dataclass(frozen=True)
class ExternalSpec:
    name: str
    url: str
    rev: str | None
    path: str
    mount: str
    include: tuple[str, ...]
    sha256: str | None = None


@dataclass(frozen=True)
class PackageSpec:
    id: str
    version: Version
    kind: str
    sources: Mapping
    variants: Mapping
    external: tuple[ExternalSpec, ...]
    files: Mapping[str, str]
    licenses: Mapping[str, str]
    attribution: Mapping
    parity: Mapping
    metadata: Mapping
    interface: Mapping | None
    composition: Mapping | None
    frame: Mapping | None = None
    controllers: Mapping | None = None
    urdf_mesh_axes: str | None = None
    physics: Mapping | None = None
    alias: Mapping | None = None


@dataclass(frozen=True)
class ExternalLock:
    rev: str | None
    files: Mapping[str, str]


@dataclass(frozen=True)
class PackageLock:
    files: Mapping[str, str]
    external: Mapping[str, ExternalLock]
    parts: Mapping[str, str]
    digest: str

    def all_files(self, externals: Iterable[ExternalSpec]) -> dict[str, str]:
        """Flatten the lock for hashing: external keys are relative to their source path.

        ``files`` names our files in the package. Each external's ``mount``
        turns its locked source-relative names into package-relative names.
        """
        specs = tuple(externals)
        mounts = {spec.name: spec for spec in specs}
        if len(mounts) != len(specs) or mounts.keys() != self.external.keys():
            raise ValueError("External declarations and locks do not match")
        result = dict(self.files)
        for name, locked in self.external.items():
            spec = mounts[name]
            if locked.rev != spec.rev:
                raise ValueError(f"External {name!r} changes its locked revision")
            if spec.sha256 is not None and locked.files != {spec.path: spec.sha256}:
                raise ValueError(f"External {name!r} differs from its authored URL hash")
            for relative, digest in locked.files.items():
                path = (PurePosixPath(spec.mount) / relative).as_posix()
                if path in result:
                    raise ValueError(f"Duplicate package path {path!r}")
                result[path] = digest
        return result


def _external(data):
    data = _mapping(data, "external entry")
    name = _string(data.get("name"), "external.name")
    url = _string(data.get("url"), "external.url")
    mount = _path(data.get("mount", "."), "external.mount", root=True)
    if data.get("sha256") is not None:
        from urllib.parse import urlsplit

        parsed = urlsplit(url)
        if (parsed.scheme != "https" or not parsed.hostname or parsed.username is not None
                or parsed.fragment or parsed.query or parsed.port not in (None, 443)
                or not parsed.path or "\\" in url or any(c.isspace() for c in url)):
            raise ValueError("A hash-locked external requires a plain public HTTPS URL")
        path = _path(data.get("path"), "external.path")
        if data.get("rev") is not None or data.get("include", []) not in ([], [path]):
            raise ValueError("A hash-locked URL has one explicit file path and no revision or globs")
        return ExternalSpec(name, url, None, path, mount, (path,), _sha(data["sha256"], "external.sha256"))
    include = data.get("include")
    if not isinstance(include, list) or not include:
        raise ValueError("external.include must be a nonempty array of glob patterns")
    return ExternalSpec(name, url, _rev(data.get("rev"), "external.rev"), _path(data.get("path"), "external.path", root=True),
                        mount, tuple(_path(glob, "external.include") for glob in include))


def _check_id_kind(id, kind):
    if kind not in _KINDS:
        raise ValueError(f"Unknown package kind {kind!r}")
    segments = id.split("/")
    if kind in _ROBOT_PARTS.values():
        if len(segments) == 4 and segments[:2] == ["robots", "parts"] and _ROBOT_PARTS.get(segments[2]) == kind:
            return
    elif kind == "assembled":
        if len(segments) == 3 and segments[:2] == ["robots", "assembled"]:
            return
    elif kind == "layout":
        if len(segments) == 2 and segments[0] == "layouts":
            return
    elif segments[0] not in {"robots", "layouts"}:
        return
    raise ValueError(f"Package id {id!r} does not match kind {kind!r}")


def _variants(value, sources, *, assembled=False):
    variants = _mapping(value, "variants")
    for key, value in variants.items():
        field = f"variants.{key}"
        name, sep, role = key.partition(":")
        if not re.fullmatch(r"[a-z][a-z0-9_-]*", name) or (sep and role != "physics"):
            raise ValueError(f"{field} must use a backend physics source key")
        source = sources.get(key)
        row = _mapping(value, field)
        if "realization" in row:
            file = source if isinstance(source, str) else source.get("file") if isinstance(source, dict) else None
            strict = isinstance(source, str) or isinstance(source, dict) and source.get("strict", True) is True
            if (not assembled or set(row) != {"realization"} or not strict or not isinstance(file, str)
                    or PurePosixPath(file).suffix.lower() not in {".usd", ".usda", ".usdc"}):
                raise ValueError(f"{field}.realization requires a single, strict supplied assembly Physics USD source")
            data = _mapping(row["realization"], field + ".realization")
            for label in ("tool", "version", "recipe", "author", "license"):
                _string(data.get(label), f"{field}.realization.{label}")
            if not _hashes(data.get("files"), field + ".realization.files"):
                raise ValueError(f"{field}.realization.files cannot be empty")
            continue
        if not isinstance(source, dict) or source.get("strict") is not False:
            raise ValueError(f"{field} must refer to a source with strict = false")
        _string(row.get("limit"), field + ".limit")
        if ("found" in row) == ("generated" in row):
            raise ValueError(f"{field} requires exactly one of found or generated")
        if "found" in row:
            found = _mapping(row["found"], field + ".found")
            _string(found.get("url"), field + ".found.url")
            _rev(found.get("rev"), field + ".found.rev")
            _path(found.get("path"), field + ".found.path")
        else:
            generated = _mapping(row["generated"], field + ".generated")
            _string(generated.get("tool"), field + ".generated.tool")
            _string(generated.get("version"), field + ".generated.version")
            _mapping(generated.get("params"), field + ".generated.params")
    return variants


_AXES = frozenset(f"{sign}{axis}" for axis in "xyz" for sign in "+-")


def _frame(value):
    if value is None:
        return None
    value = _mapping(value, "frame")
    if extra := value.keys() - {"up", "front", "origin", "approach", "open", "side", "reason", "pads", "mirror", "palm", "thumb",
                               "mount_face", "mount_to"}:
        raise ValueError(f"Unknown [frame] fields: {sorted(extra)}")
    for key in ("up", "front", "approach", "open"):
        if key in value and _string(value[key], f"frame.{key}") not in (_AXES | ({"none"} if key == "front" else set())):
            raise ValueError(f"frame.{key} must be a signed axis" + (" or 'none'" if key == "front" else ""))
    for key in ("origin", "reason", "palm", "thumb", "mount_face", "mount_to"):
        if key in value:
            _string(value[key], f"frame.{key}")
    if ("palm" in value) != ("thumb" in value) or ("palm" in value and value["palm"] == value["thumb"]):
        raise ValueError("frame.palm and frame.thumb must specify two distinct links or frames")
    if "side" in value and value["side"] not in ("left", "right"):
        raise ValueError("frame.side must be 'left' or 'right'")
    if "mirror" in value:
        _exact_ref(value["mirror"], "frame.mirror")
        if "side" not in value:
            raise ValueError("frame.mirror requires frame.side")
    if "pads" in value:
        pads = value["pads"]
        if not isinstance(pads, list) or not pads or any(not isinstance(p, str) or not p.strip() for p in pads) or len(set(pads)) != len(pads):
            raise ValueError("frame.pads must list distinct, nonempty canonical link names")
    return value


def read_spec(path: Path) -> PackageSpec:
    """Read ``package.toml``. Core validates its source and interface payloads when staged."""
    with Path(path).open("rb") as stream:
        data = tomllib.load(stream)
    return _parse_spec(data)


def check_material(metadata, sources, external, *, files, licenses, attribution):
    from math import isfinite
    from unienv_sim.physics.materials import material_class

    material_class(metadata.get('physical_class'))
    tile = metadata.get('tile_size_m')
    if type(tile) not in (float, int) or not isfinite(tile) or tile <= 0:
        raise ValueError('tile_size_m must be positive and finite')
    maps = _mapping(metadata.get('maps'), 'material maps')
    channels = {'base_color', 'normal'} | ({'orm'} if 'orm' in maps else {'roughness', 'metallic', 'ao'})
    if maps.keys() - {'height'} != channels or sources != {'*': maps.get('base_color')}:
        raise ValueError('Expected base_color source, normal and ORM or separate maps (optional height)')
    pinned = {(PurePosixPath(e.mount) / e.path).as_posix() for e in external if e.sha256}
    paths = {_path(v, 'material map') for v in maps.values()}
    if len(paths) != len(maps) or len(pinned) != len(external):
        raise ValueError('Expected distinct material maps and SHA-pinned external files')
    authored = {path for path in paths if files.get(path, '').startswith('repo:')}
    if authored:
        if licenses != {'**': 'CC0-1.0'} or attribution.get('author') != 'UniEnv':
            raise ValueError('Repo material maps require UniEnv authorship and CC0-1.0')
        generator = _path(attribution.get('generator'), 'attribution.generator')
        if not (generator.startswith(('scripts/', 'tools/')) and generator.endswith('.py')
                and _mapping(attribution.get('parameters'), 'attribution.parameters')):
            raise ValueError('Repo material maps require a generator and parameters')
    if paths - authored != pinned:
        raise ValueError('Material maps must be SHA-pinned external files or authored repo files')


def _alias(data, kind, files, metadata):
    from .layout import is_notice_filename

    if kind not in {"object", "fixture"}:
        raise ValueError("An alias must be an object or fixture")
    forbidden = data.keys() & {"sources", "variants", "external", "composition", "physics", "interface",
                               "controllers", "urdf_mesh_axes"}
    if forbidden:
        raise ValueError(f"An alias cannot declare {sorted(forbidden)}")
    if any(PurePosixPath(path).suffix.lower() not in {".txt", ".md"} and not is_notice_filename(path)
           for path in files):
        raise ValueError("An alias may only carry its own documents")
    if metadata.get("scale", 1) != 1 or isinstance(metadata.get("scale"), bool):
        raise ValueError("Use alias.scale; metadata.scale must stay 1")
    alias = _mapping(data["alias"], "alias")
    if alias.keys() - {"of", "scale", "mass"}:
        raise ValueError("Expected alias.of and optional scale and mass")
    pin = _exact_ref(alias.get("of"), "alias.of", published_part=True)
    scale = alias.get("scale", 1.)
    if type(scale) not in (float, int) or not 0 < scale < math.inf:
        raise ValueError("alias.scale must be positive and finite")
    result = {"of": pin, "scale": float(scale)}
    if "mass" in alias:
        mass = alias["mass"]
        if type(mass) not in (float, int) or not 0 < mass < math.inf:
            raise ValueError("alias.mass must be positive and finite")
        if isinstance(metadata.get("mass"), bool) or metadata.get("mass", mass) != mass:
            raise ValueError("metadata.mass must match alias.mass")
        result["mass"] = float(mass)
    return result


def _parse_spec(data) -> PackageSpec:
    id = _package_id(data.get("id"))
    version = Version.parse(_string(data["version"], "version")) if "version" in data else INITIAL_VERSION
    kind = _string(data.get("kind"), "kind")
    _check_id_kind(id, kind)
    external = data.get("external", [])
    if not isinstance(external, list):
        raise ValueError("external must be an array of tables")
    external = tuple(map(_external, external))
    if len({item.name for item in external}) != len(external):
        raise ValueError("external names must be unique")
    files = _mapping(data.get("files", {}), "files")
    for path, source in files.items():
        _path(path, "files destination")
        scheme, sep, relative = _string(source, "files source").partition(":")
        if not sep or scheme not in {"repo", "intake"}:
            raise ValueError(f"Expected repo: or intake: file source, got {source!r}")
        _path(relative, "files source")
    licenses = _mapping(data.get("licenses", {}), "licenses")
    for glob, label in licenses.items():
        _path(glob, "licenses glob")
        _string(label, "licenses label")
    tables = {name: _mapping(data.get(name, {}), name) for name in ("sources", "attribution", "parity", "metadata")}
    attribution = tables["attribution"]
    if "upstream_path_metadata" in attribution:
        if attribution["upstream_path_metadata"] != "retained" or not external:
            raise ValueError('attribution.upstream_path_metadata requires "retained" and pinned external files')
        text = _string(attribution["text"], "attribution.text").rstrip() if "text" in attribution else ""
        if not text.endswith(UPSTREAM_PATH_NOTICE):
            tables["attribution"] = {**attribution, "text": f"{text} {UPSTREAM_PATH_NOTICE}".lstrip()}
    alias = _alias(data, kind, files, tables["metadata"]) if "alias" in data else None
    if alias and "mass" in alias:
        tables["metadata"] = {**tables["metadata"], "mass": alias["mass"]}
    optional = {name: _mapping(data[name], name) if name in data else None for name in ("interface", "composition")}
    variants = _variants(data.get("variants", {}), tables["sources"], assembled=kind == "assembled" and optional["composition"] is not None)
    urdf_mesh_axes = data.get("urdf_mesh_axes")
    if "urdf_mesh_axes" in data and (urdf_mesh_axes != "urdf" or kind == "layout" or optional["composition"] is not None):
        raise ValueError('urdf_mesh_axes must be "urdf" on a non-composite physical package')
    controllers = _mapping(data["controllers"], "controllers") if "controllers" in data else None
    if optional["composition"] is not None and controllers is not None:
        raise ValueError("Use [composition.controllers] for an assembly")
    if kind == "layout":
        from .layout import LAYOUT_FILE, check_layout_payload

        if (tables["sources"] != {"*": LAYOUT_FILE}
                or any(value is not None for value in optional.values()) or variants):
            raise ValueError(f"A layout requires {LAYOUT_FILE} as its only source and cannot be a robot composition")
        if tables["parity"] or tables["metadata"] or "frame" in data or controllers:
            raise ValueError("A layout cannot declare parity, extension metadata or a physical frame")
        check_layout_payload(files, tables["attribution"], external=external)
    if kind == 'material':
        check_material(tables['metadata'], tables['sources'], external, files=files, licenses=licenses,
                       attribution=attribution)
    physics = None
    if 'physics' in data:
        from unienv_sim.physics.materials import validate_physics
        if kind in {'material', 'hdri', 'texture', 'layout'} or optional['composition'] is not None:
            raise ValueError('physics requires a non-composite physical package')
        physics = validate_physics(data['physics'])
    return PackageSpec(id, version, kind, variants=variants, external=external, files=files, licenses=licenses,
                       frame=_frame(data.get("frame")), controllers=controllers,
                       urdf_mesh_axes=urdf_mesh_axes, physics=physics, alias=alias, **tables, **optional)


def _json_bytes(data) -> bytes:
    return json.dumps(data, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")


def package_json(spec: PackageSpec) -> bytes:
    """Canonical metadata bytes written by stage before hashing the package."""
    return _json_bytes({"id": spec.id, "version": str(spec.version), "kind": spec.kind, "variants": spec.variants,
                        "licenses": spec.licenses, "attribution": spec.attribution, "parity": spec.parity,
                        "metadata": spec.metadata, **({"alias": spec.alias} if spec.alias else {}),
                        **({"physics": spec.physics} if spec.physics else {}),
                        **({"frame": spec.frame} if spec.frame is not None else {})})


def package_digest(files: Mapping[str, str], *, alias_parts: Mapping[str, str] | None = None) -> str:
    """Bind alias locks to their exact target, preserving all non-alias digests."""
    payload = files
    if alias_parts is not None:
        from .layout import _ref

        if alias_parts.keys() != {"alias"}:
            raise ValueError("An alias requires exactly one alias part")
        _ref(alias_parts["alias"], pinned=True)
        payload = {"files": files, "parts": alias_parts}
    return "sha256:" + sha256(_json_bytes(payload)).hexdigest()


def read_lock(path: Path) -> PackageLock:
    """Read ``package.lock.json``. Content verification is separate from parsing."""
    with Path(path).open(encoding="utf-8") as stream:
        data = _mapping(json.load(stream), "lock")
    external = {}
    for name, entry in _mapping(data.get("external", {}), "external").items():
        _string(name, "external name")
        item = _mapping(entry, f"external.{name}")
        rev = item.get("rev")
        external[name] = ExternalLock(_rev(rev, f"external.{name}.rev") if rev is not None else None,
                                      _hashes(item.get("files"), f"external.{name}.files"))
    parts = {name: _exact_ref(value, f"parts.{name}") for name, value in _mapping(data.get("parts", {}), "parts").items()}
    if parts.keys() == {"alias"}:
        from .layout import _ref

        _ref(parts["alias"], pinned=True)
    digest = _string(data.get("digest"), "digest")
    if not digest.startswith("sha256:"):
        raise ValueError("digest must start with 'sha256:'")
    _sha(digest[7:], "digest")
    return PackageLock(_hashes(data.get("files"), "files"), external, parts, digest)
