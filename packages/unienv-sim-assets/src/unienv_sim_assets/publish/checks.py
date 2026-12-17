"""Content gates independent of simulator startup."""
from collections import Counter
import getpass
import os
from pathlib import Path
import re
import socket
from urllib.parse import unquote, urlsplit
from xml.etree import ElementTree

from unienv_sim.assets._resources import dependencies, references, resolve, resource_files
from unienv_sim.assets.asset import _read

from ..layout import is_notice_filename
from ..licenses import LicensePolicyError, file_license, read_denylist
from ..ref import INITIAL_VERSION, Version
from ..spec import UPSTREAM_PATH_NOTICE, _path
from .common import NO_PHYSICS


def labels(spec, paths):
    found = {}
    for path in paths:
        try:
            found[path] = file_license(path, spec.licenses)
        except LicensePolicyError:
            pass  # G3 reports all missing matches.
    return found


def denylist(library, hashes):
    rules = [read_denylist()]
    if library is not None and (library / "denylist.toml").is_file():
        rules.append(read_denylist(library / "denylist.toml"))
    for path, digest in hashes.items():
        for rule in rules:
            rule.check(path, digest)


def package_lane(id, tier):
    """Apply ID restrictions even if a recipe declares the wrong licence."""
    read_denylist().check_package_tier(id, tier)


def notices(spec, tree, file_licenses):
    attribution = spec.attribution
    paths = attribution.get("notices", [])
    if not isinstance(paths, list):
        raise ValueError("attribution.notices must be an array of package files")
    texts = []
    for name in paths:
        _path(name, "notice path")
        if name not in file_licenses:
            raise ValueError(f"Notice is missing or unlicensed: {name}")
        texts.append((tree / name).read_text(encoding="utf-8").lower())
    labels = set(file_licenses.values())
    if "Apache-2.0" in labels and not any("apache license" in t and "version 2.0" in t for t in texts):
        raise ValueError("Apache-2.0 requires its LICENSE in attribution.notices")
    if labels & {"BSD-2-Clause", "BSD-3-Clause"} and not any("redistribution and use" in t and "copyright" in t for t in texts):
        raise ValueError("BSD requires the copyright and licence text in attribution.notices")
    if any(label.startswith("CC-BY") or label == "LicenseRef-Tianji-Marvin" for label in labels):
        text = attribution.get("text")
        if not isinstance(text, str) or not text.removesuffix(UPSTREAM_PATH_NOTICE).strip():
            raise ValueError("CC-BY/Marvin requires attribution.text (source, author, terms and modifications)")
    modified = attribution.get("modified", [])
    if not isinstance(modified, list) or any(name not in file_licenses for name in modified):
        raise ValueError("attribution.modified must list existing licensed package files")
    for key, variant in spec.variants.items():
        if "generated" in variant and (spec.sources[key].get("file") not in modified
                                       or spec.sources[key].get("file") not in spec.files):
            raise ValueError(f"Generated variant {key!r} must be an authored file listed in attribution.modified")
    for name in file_licenses:
        if Path(name).stem.upper() == "NOTICE" and name not in paths:
            raise ValueError(f"Upstream NOTICE is not listed in attribution.notices: {name}")


def _literal(raw, path, root):
    value = unquote(raw)
    url = urlsplit(value)
    if url.scheme or url.netloc or value.startswith(("/", "~")) or "\\" in value:
        raise ValueError(f"Absolute or non-local dependency in {path.relative_to(root)}: {raw!r}")
    if not (path.parent / value).resolve().is_relative_to(root):
        raise ValueError(f"Dependency escapes package in {path.relative_to(root)}: {raw!r}")


def _gltf_uris(path):
    import json
    from struct import unpack

    if path.suffix.lower() == ".gltf":
        document = json.loads(path.read_text(encoding="utf-8"))
    else:
        with path.open("rb") as stream:
            header = stream.read(20)
            if len(header) != 20:
                return
            magic, version, file_size, length, kind = unpack("<4s4I", header)
            if magic != b"glTF" or version != 2 or kind != 0x4E4F534A or length > file_size - 20:
                return
            document = json.loads(stream.read(length))
    for item in (*document.get("images", []), *document.get("buffers", [])):
        if (uri := item.get("uri")) and not uri.startswith("data:"):
            yield uri


# MDL standard modules are builtins, not package files or portable inputs.
_MDL_STANDARD = frozenset({"anno", "base", "debug", "df", "limits", "math", "scene", "state", "std", "tex"})
# Both declaration forms name a module path, optionally absolute (leading ::):
# `import [::]a[::b]::*;` / `import [::]a::name;` and `using [::]a[::b] import ...;`.
_MDL_IMPORT = re.compile(r"(?m)^\s*(?:import\s+(::)?([A-Za-z_]\w*(?:::[A-Za-z_]\w*)*)::(?:\*|[A-Za-z_]\w*)"
                         r"|using\s+(::)?([A-Za-z_]\w*(?:::[A-Za-z_]\w*)*)\s+import\b)")


def _mdl_modules(path):
    # Read local companion module names (e.g. OmniGlass using OmniGlass_Opacity),
    # never load or execute MDL. A single-component module that is not a
    # standard module must be a file beside this one; deeper paths
    # (::nvidia::core_definitions) belong to installed libraries.
    names = set()
    for match in _MDL_IMPORT.finditer(path.read_text(encoding="utf-8")):
        module = match[2] or match[4]
        if "::" not in module and module not in _MDL_STANDARD:
            names.add(module)
    for name in sorted(names):
        yield name + ".mdl"


def closure(manifest, hashes):
    root = manifest.path.parent
    # Core walks MJCF includes recursively and suppresses URI arcs for USD and
    # glTF. Screen literal references before asking it to traverse the closure.
    for name in hashes:
        path = root / name
        if path.suffix.lower() in {".xml", ".mjcf", ".urdf", ".dae"}:
            try:
                xml = ElementTree.parse(path)
            except ElementTree.ParseError:
                continue  # G6 owns parser diagnostics.
            for node in xml.iter():
                for key, value in node.attrib.items():
                    if key in {"file", "filename", "meshdir", "texturedir", "assetdir", "fileback", "filedown",
                               "filefront", "fileleft", "fileright", "fileup"} and value:
                        _literal(value, path, root)
                        if key == "filename" and not (path.parent / value).is_file():
                            raise ValueError(f"Unhashed dependency {value!r} in {name}")
                if node.tag.rsplit("}", 1)[-1] == "init_from" and node.text and ("/" in node.text or "." in node.text):
                    _literal(node.text.strip(), path, root)
        elif path.suffix.lower() in {".gltf", ".glb"}:
            for uri in _gltf_uris(path):
                _literal(uri, path, root)
        elif path.suffix.lower() in {".usd", ".usda", ".usdc"}:
            from pxr import UsdUtils

            for refs in UsdUtils.ExtractExternalReferences(str(path)):
                for ref in refs:
                    _literal(ref.split("[", 1)[0], path, root)
    pending, seen = list(manifest.files()), set()
    while pending:
        path = pending.pop()
        if path in seen or path == manifest.composition:
            continue
        seen.add(path)
        name = path.relative_to(root).as_posix()
        if name not in hashes:
            raise ValueError(f"Unhashed dependency {name!r}")
        if path.suffix.lower() in {".xml", ".mjcf"}:
            # The core walker resolves every fragment in its root model's
            # context. Do not enqueue the fragments as standalone models.
            for lexical, target in resource_files(path).items():
                if not lexical.is_relative_to(root) or not target.is_relative_to(root):
                    raise ValueError(f"Dependency escapes the package: {name} → {lexical}")
                if not target.is_file():
                    raise ValueError(f"Missing dependency {lexical.relative_to(root)} in {name}")
                if lexical.relative_to(root).as_posix() not in hashes:
                    raise ValueError(f"Unhashed dependency {lexical.relative_to(root)} in {name}")
                if target.suffix.lower() not in {".xml", ".mjcf"}:
                    pending.append(target)
            continue
        refs = _mdl_modules(path) if path.suffix.lower() == ".mdl" else dependencies(path)
        for ref in refs:
            _literal(str(ref), path, root)
            target = (path.parent / ref).resolve()
            if not target.is_relative_to(root):
                raise ValueError(f"Dependency escapes the package: {name} → {ref}")
            if not target.is_file():
                raise ValueError(f"Missing dependency {target.relative_to(root)} in {name}")
            pending.append(target)


def canonical(tree, kind, hashes):
    if kind in NO_PHYSICS:
        return None
    from unienv_sim.assets import Asset
    from unienv_sim.assets.manifest import read_manifest

    manifest = read_manifest(tree)
    asset = Asset.load(tree)
    if manifest.alias is not None:
        manifest = asset.manifest
        tree, hashes = manifest.path.parent, manifest.hashes
        _ = asset.intrinsic_ir  # Validate density-preserving conversion before native checks.
    for file in manifest.files():
        if file == manifest.composition:
            continue
        # Asset.load already parsed the ordinary sources from this private
        # snapshot. Still inspect the raw imports, including every ranked option.
        # G6 has always checked URDF with the default axes as well as authored axes.
        result = (None if manifest.urdf_mesh_axes and file.suffix.lower() == ".urdf"
                  else asset._alternative_imports.get(file))
        if result is None:
            result = _read(file, cached=True)
        ir = result.ir
        if any(d.severity == "error" for d in result.diagnostics):
            raise ValueError(f"Import error in {file.name}: {result.diagnostics}")
        for ref in references(ir):
            resource = resolve(ir, ref).resolve()
            if not resource.is_relative_to(tree) or resource.relative_to(tree).as_posix() not in hashes:
                raise ValueError(f"Unclosed canonical IR resource {ref!r} in {file.name}")
    return asset


def physics_class(asset):
    if asset is None:
        return None
    if asset.ir.deformable_rest or (asset.composition and any(physics_class(part) == "nonrigid"
                                                              for part in asset.composition.parts.values())):
        return "nonrigid"
    return "rigid"


_TEXT = frozenset("xml mjcf urdf obj mtl json toml usda dae gltf stl txt md csv sdf ply usd".split())
_BINARY = frozenset("png jpg jpeg webp ktx ktx2 basis exr npz usdc glb hdr stl ply usd bin".split())
# Public URI literals aren't filesystem paths; file URLs and UNC shares are.
# Match absolute paths without matching XML closing tags or // comments.
_ABS = re.compile(
    r'''(?<![^\s"'`=({\[>,;])(?:[A-Za-z]:[\\/]|~[\\/]|\\\\|'''
    r'''(?:(?i:file)://|//[^/\s"'<>`]+/|/(?![/>\s]))[^\s"'<>`]+)'''
)
_URI = re.compile(r"(?:https?|hf|github)://[^\s\"'<>`]+")
_USD_PRIM_SELECTOR = re.compile(
    r'^\s*(?:string prim[ \t]*=[ \t]*"/RootNode'
    r'|custom string OmniUsdPrimPath[ \t]*=[ \t]*"/(?:RootNode|World))'
    r'(?:/[^\W\d]\w*)*"'
)

# Exact SimReady/Omniverse metadata literals, not general path prefixes. The
# settings key must be a double dictionary entry and the camera a string
# selector. Leave trailing text in place and scan identity on the original line.
_USD_NON_FILE_METADATA = re.compile(
    r'^\s*(?:double[ \t]+"/physics/pickingForce"[ \t]*=[ \t]*'
    r'[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?'
    r'|string[ \t]+boundCamera[ \t]*=[ \t]*"/OmniverseKit_Persp")'
    r'(?=[ \t]*(?:#|$))'
)


def scrub(text, *extra):
    for value in (*extra, str(Path.home()), str(Path.cwd())):
        if len(value) > 1:
            text = text.replace(value, "<local>")
    # Report text is not source content: remove host paths from diagnostics.
    return _ABS.sub("<path>", text)


def _privacy_lines(path, suffix):
    with path.open("rb") as stream:
        if suffix == "usdc" or (suffix == "usd" and stream.read(8) == b"PXR-USDC"):
            from pxr import Sdf, Tf

            # Read the submitted bytes, not a cached layer or a composed stage.
            # Include metadata and every variant without opening references.
            try:
                layer = Sdf.Layer.OpenAsAnonymous(str(path))
                text = layer.ExportToString() if layer else None
            except Tf.ErrorException:
                text = None
            if not text:
                raise ValueError("Cannot inspect binary USD layer for privacy")
            yield from text.splitlines()
            return
        stream.seek(0)
        if suffix in _BINARY and b"\0" in stream.read(512):
            if suffix == "usd":
                raise ValueError("Cannot inspect binary USD layer for privacy")
            return
        stream.seek(0)
        for line in stream:
            yield line.decode("utf-8", errors="replace")


def _upstream_strings(path, matches):
    """Account for every path hit with a string value, never a USD asset dependency.

    Read the uncomposed layer (including variants) without resolving any paths.
    The line scan alone cannot distinguish nested AssetPath values from strings.
    """
    from pxr import Sdf, Vt

    strings = Counter()

    def check_asset(value):
        if _ABS.search(_URI.sub("", value)):
            raise ValueError("Private path, user or host in upstream USD asset reference")

    def inspect(value):
        if isinstance(value, Sdf.AssetPath):
            check_asset(value.path)
        elif isinstance(value, str):
            if "@" not in value:
                # Both USDA and the crate export escape backslashes in strings.
                strings.update(_ABS.findall(_URI.sub("", value.replace("\\", "\\\\"))))
        elif isinstance(value, dict):
            for item in value.values():
                inspect(item)
        elif isinstance(value, (Vt.StringArray, Sdf.AssetPathArray)):
            for item in value:
                inspect(item)

    def visit(prim_path):
        obj = layer.GetObjectAtPath(prim_path)
        if obj is None:  # Relationship targets have no Python spec.
            return
        for key in obj.ListInfoKeys():
            if key in {"subLayers", "subLayerOffsets", "references", "payload"}:
                continue  # Checked separately as composition dependencies.
            if key in {"default", "timeSamples"} and isinstance(obj, Sdf.AttributeSpec) and obj.typeName not in types:
                continue
            inspect(obj.GetInfo(key))

    names = Sdf.ValueTypeNames
    types = (names.String, names.StringArray, names.Asset, names.AssetArray)
    try:
        layer = Sdf.Layer.OpenAsAnonymous(str(path))
        for asset in layer.GetCompositionAssetDependencies():
            check_asset(asset)
        layer.Traverse("/", visit)
    except Exception:
        # Never copy an upstream parser diagnostic into a release report.
        raise ValueError("Private path, user or host, or unreadable upstream USD layer") from None
    if matches - strings:
        raise ValueError("Private path, user or host outside upstream USD string metadata")


def privacy(tree, paths, *, external=(), upstream_path_metadata=None, modified=()):
    identity = {getpass.getuser(), socket.gethostname(), os.environ.get("USER", "")}
    identity = {s for s in identity if len(s) > 2 and s not in {"root", "localhost"}}
    identity_re = re.compile(r"\b(?:" + "|".join(map(re.escape, identity)) + r")\b", re.I) if identity else None
    retained = {}
    for name in paths:
        path = tree / name
        suffix = path.suffix.lower().lstrip(".")
        legal = (is_notice_filename(path.name)
                 or path.stem.upper() in {"LICENSE", "LICENCE", "COPYING", "NOTICE", "ATTRIBUTION"})
        # Preserve locked upstream USD shader closures. Never pack authored MDL
        # or execute it; inspect these files as text, just like USDA.
        locked_mdl = suffix == "mdl" and name in external
        if (suffix not in _TEXT | _BINARY and not (legal or locked_mdl)) or any(
                re.fullmatch(r"(?:previews?|logs?|recordings?|screenshots?)(?:[._-].+)?", part, re.I)
                for part in path.relative_to(tree).parts):
            raise ValueError(f"File type or name not allowed in a source package: {name!r}")
        if suffix in _TEXT or suffix == "usdc" or legal or locked_mdl:
            eligible = (upstream_path_metadata == "retained" and suffix in {"usd", "usda", "usdc"}
                        and name in external and name not in modified)
            matches = Counter()
            for text in _privacy_lines(path, suffix):
                candidate = text
                if suffix in {"usd", "usda", "usdc"}:
                    # These SimReady fields can name a USD prim, not an
                    # asset path. Exempt only the quoted selector under a
                    # known exporter root; still scan the rest of the line.
                    candidate = _USD_PRIM_SELECTOR.sub("", candidate)
                    candidate = _USD_NON_FILE_METADATA.sub("", candidate)
                    # In USDA, @ delimits an asset path (also inside customData).
                    candidate = candidate.replace("@", " ")
                candidate = _URI.sub("", candidate)
                if locked_mdl:
                    candidate = re.sub(r"/\*+(?=\s|$)", "", candidate)  # MDL comment opener.
                if (identity_re and identity_re.search(text)) or (not eligible and _ABS.search(candidate)):
                    raise ValueError(f"Private path, user or host in {name!r}")
                if eligible:
                    matches.update(_ABS.findall(candidate))
            if matches:
                _upstream_strings(path, matches)
                retained[name] = sum(matches.values())
    if retained:
        return {"upstream_metadata_paths": retained}


def check_published_digest(index, id, version, digest):
    """A new lock cannot redefine an indexed package/version, even if yanked."""
    row = index["packages"].get(id, {}).get(str(version))
    if row is not None and row["digest"] != digest:
        raise ValueError(f"Published version {id}@{version} is immutable: indexed digest {row['digest']} "
                         f"differs from staged digest {digest}; bump the package version")


def version_transition(versions, new: Version):
    """Check the declared release against the target index, independently of verification evidence."""
    if not versions:
        if new != INITIAL_VERSION:
            raise ValueError(f"First published version must be {INITIAL_VERSION}")
        return None, "none"
    published = sorted(map(Version.parse, versions), key=lambda v: (v.precedence, str(v)))
    if new.precedence <= published[-1].precedence:
        raise ValueError(f"{new} must be newer than published {published[-1]}")
    # A stable release answers to the previous stable one: caret pins never resolve pre-releases.
    stable = [v for v in published if not v.prerelease]
    old = stable[-1] if stable and not new.prerelease else published[-1]
    if old.major == 0 and new.major > 0 and new != Version(1, 0, 0):
        raise ValueError("Leaving 0.x requires an explicit, human-validated 1.0.0 release")
    declared = ("major" if new.major != old.major else "minor" if new.minor != old.minor
                else "revision" if new.patch != old.patch else "none")
    return old, declared
