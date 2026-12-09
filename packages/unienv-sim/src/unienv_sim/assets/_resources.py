"""Resolve and fingerprint IR resources, including common file-format side references."""
from __future__ import annotations

from dataclasses import fields, replace
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import shlex
import struct
from time import time_ns
from urllib.parse import unquote, urlsplit

from .ir import Mesh


def bind(ir, paths):
    # Portable bundle resolution is storage context, not semantic IR data. Keep original
    # paths and provenance untouched so a bundle round-trips to an equal IR.
    object.__setattr__(ir, "_bundle_paths", paths)
    return ir


def replace_ir(ir, **changes):
    result = replace(ir, **changes)
    return bind(result, ir._bundle_paths) if hasattr(ir, "_bundle_paths") else result


def resolve(ir, ref):
    if ref in getattr(ir, "_bundle_paths", {}):
        return ir._bundle_paths[ref]
    base = Path(ir.provenance.source_path).parent if ir.provenance else Path.cwd()
    return (base / ref).resolve()


def references(ir):
    paths = {}
    for link in ir.links:
        for geom in (*link.visuals, *link.collisions):
            if isinstance(geom.geometry, Mesh):
                paths[geom.geometry.path] = None
            material = getattr(geom, "material", None)
            if material:
                for f in fields(material):
                    if f.name.endswith("_texture") and (ref := getattr(material, f.name)):
                        paths[ref] = None
    if ir.deformable_rest:
        paths[ir.deformable_rest] = None
    return paths


def dependencies(path):
    """Local side files, including composition dependencies for MJCF and USD."""
    suffix = path.suffix.lower()
    if suffix in (".gltf", ".glb"):
        if suffix == ".gltf":
            header = json.loads(path.read_text())
        else:
            with path.open("rb") as f:
                magic, version, _ = struct.unpack("<4sII", f.read(12))
                if magic != b"glTF" or version != 2:
                    return
                length, kind = struct.unpack("<II", f.read(8))
                header = json.loads(f.read(length)) if kind == 0x4E4F534A else {}
        for item in (*header.get("images", ()), *header.get("buffers", ())):
            if uri := item.get("uri"):
                parts = urlsplit(uri)
                if not parts.scheme and not parts.netloc:
                    yield unquote(parts.path)
    elif suffix == ".obj":
        data = path.read_bytes().replace(b"\r\n", b"\n").replace(b"\r", b"\n")
        lower = data.lower()
        end = 0
        while (pos := lower.find(b"mtllib", end)) != -1:
            # Decode only lines that could contain an MTL directive. Preserve
            # text-mode newline and Unicode whitespace handling for those lines.
            end = data.find(b"\n", pos) + 1 or len(data)
            line = data[data.rfind(b"\n", 0, pos) + 1:end].decode("utf-8", errors="replace")
            parts = line.strip().split(maxsplit=1)
            if len(parts) == 2 and parts[0].lower() == "mtllib":
                value = parts[1]
                yield from ([value] if (path.parent / value).is_file() else shlex.split(value))
    elif suffix == ".mtl":
        with path.open(encoding="utf-8", errors="replace") as stream:
            for line in stream:
                kw, _, value = line.strip().replace("\t", " ").partition(" ")
                if kw.lower().startswith("map_") or kw.lower() in ("bump", "disp", "decal", "norm", "refl"):
                    args = shlex.split(value, comments=True)
                    if args:
                        yield args[-1]
    elif suffix in {".mjcf", ".xml"}:
        yield from _mjcf_files(path)
    elif suffix in {".usd", ".usda", ".usdc"}:
        from pxr import Ar, Tf, UsdUtils

        # Read this layer only, without composing or resolving remote arcs.
        try:
            sublayers, references, payloads = UsdUtils.ExtractExternalReferences(str(path))
            for ref in sorted(set(sublayers) | set(references) | set(payloads)):
                if Ar.IsPackageRelativePath(ref):
                    ref, _ = Ar.SplitPackageRelativePathOuter(ref)
                uri = urlsplit(ref)
                if not uri.scheme and not uri.netloc:
                    yield ref
        except Tf.ErrorException as exc:
            raise ValueError(f"could not inspect USD layer {path}: {exc}") from exc
    elif suffix == ".dae":
        from xml.etree import ElementTree as ET

        for node in ET.parse(path).findall(".//{*}image/{*}init_from"):
            if node.text and not urlsplit(node.text.strip()).scheme:
                yield unquote(node.text.strip())


# MuJoCo 4.1 XML schema and xml_native_reader.cc (Asset, OneSkin, OneTexture,
# OneMesh and OneFlexcomp). Keep file-valued attributes, not named-asset links.
_MJCF_FILE_DIR = {"mesh": "meshdir", "flexcomp": "meshdir", "texture": "texturedir",
                  "hfield": "assetdir", "skin": "assetdir"}
_MJCF_TEXTURE_FILES = ("file", "fileback", "filedown", "filefront", "fileleft", "fileright", "fileup")


def mjcf_include_paths(base, directory, name):
    """MuJoCo tries the top-level model directory before the including directory."""
    if name.startswith("file://"):
        name = unquote(urlsplit(name).path)
    elif "://" in name:
        return None
    first = Path(os.path.abspath(base / name))
    return first, first if first.is_file() else Path(os.path.abspath(directory / name))


def mjcf_include_visit(path, seen, active):
    """Keep the lexical directory: two symlink aliases may expand differently.

    Return the new active ancestry and whether this edge is a real cycle.
    A previously expanded lexical path on a different branch is not a cycle.
    """
    key = Path(os.path.abspath(path))
    if key in active:
        return None, True
    if key in seen:
        return None, False
    seen.add(key)
    return active | {key}, False


def _mjcf_files(path, *, missing=False):
    from xml.etree import ElementTree as ET

    def xml(file):
        try:
            return ET.parse(file).getroot()
        except (FileNotFoundError, ET.ParseError):
            return None  # The importer owns source diagnostics.

    def local(name):
        return name and ("://" not in name or name.startswith("file://"))

    def filename(name):
        return unquote(urlsplit(name).path) if name.startswith("file://") else name

    def absolute(file):
        return Path(os.path.abspath(file))

    path = absolute(path)
    root = xml(path)
    if root is None or root.tag.lower() not in {"mujoco", "mujocoinclude"}:
        return
    pending, models, files = [(path, root)], set(), set()
    while pending:
        model, document = pending.pop()
        model_chain, _ = mjcf_include_visit(model, models, frozenset())
        if model_chain is None:
            continue
        base = model.parent
        included, compiler, assets = set(), {}, []

        def walk(node, directory, active):
            kind = node.tag.lower()
            if kind == "include" and local(name := node.get("file")):
                first, chosen = mjcf_include_paths(base, directory, name)
                if missing:
                    files.add(first)  # Detect creation of a higher-precedence include in the digest cache.
                files.add(chosen)
                ancestry, _ = mjcf_include_visit(chosen, included, active)
                if ancestry is not None and (included_xml := xml(chosen)) is not None:
                    for child in included_xml:
                        walk(child, chosen.parent, ancestry)
                return
            if kind == "compiler":
                compiler.update(node.attrib)
            elif kind == "model" and local(name := node.get("file")):
                child = absolute(directory / filename(name))
                files.add(child)
                if (child_xml := xml(child)) is not None:
                    pending.append((child, child_xml))
            elif kind in _MJCF_FILE_DIR:
                attrs = _MJCF_TEXTURE_FILES if kind == "texture" else ("file",)
                assets.extend((kind, filename(name)) for attr in attrs if local(name := node.get(attr)))
            for child in node:
                walk(child, directory, active)

        walk(document, base, model_chain)
        for kind, name in assets:
            directory = compiler.get(_MJCF_FILE_DIR[kind]) or compiler.get("assetdir", "")
            authored = absolute(base / directory / name)
            if compiler.get("strippath") == "true":
                stripped = absolute(base / directory / Path(name).name)
                files.add(stripped)
                if missing or authored.is_file():
                    files.add(authored)
            else:
                files.add(authored)
    yield from (str(file) for file in sorted(files - {path}))


def resource_files(path, *, _missing_precedence=False):
    """Map lexical paths (for portable copying) to the files read there."""
    path = Path(os.path.abspath(path))
    todo, visited = [path], {}
    while todo:
        item = todo.pop()
        if item in visited:
            continue
        visited[item] = item.resolve()
        if item.is_file():
            refs = (_mjcf_files(item, missing=_missing_precedence) if item.suffix.lower() in {".xml", ".mjcf"}
                    else dependencies(item))
            todo.extend(Path(os.path.abspath(item.parent / ref)) for ref in refs)
    return visited


def native_source_hashes(path):
    """Location-independent file hashes of a selected native source and its dependencies."""
    from .ir import file_hash

    path = Path(os.path.abspath(path))
    return {os.path.relpath(lexical, path.parent): file_hash(real)
            for lexical, real in sorted(resource_files(path).items())}


def _resource_hashes(path, root):
    """Memoize side-file enumeration and content SHA by stat, not by mtime alone."""
    from . import _stat_cache as cache
    from .ir import file_hash

    version = 5 if path.suffix.lower() in {".usd", ".usda", ".usdc"} else 4
    manifest = cache.entry(root, f"{version}:{path}") if root is not None else None
    data = cache.read(manifest) if manifest else None
    if isinstance(data, list):
        try:
            if any(p == str(path) for p, _, _ in data) and all(
                (digest is None if s is None else re.fullmatch(r"[0-9a-f]{64}", digest) is not None)
                and cache.snapshot(Path(p)) == s for p, s, digest in data
            ):
                return [(p, digest) for p, _, digest in data]
        except (OSError, ValueError, TypeError):
            pass
    result = []
    # Dependency enumeration reads the source too. Don't retain a digest
    # after a concurrent edit that could have changed the dependency graph.
    started = time_ns()
    for relative, file in sorted(resource_files(path, _missing_precedence=True).items()):
        state = cache.snapshot(relative) if manifest else None
        try:
            digest = file_hash(file)
        except FileNotFoundError:
            digest = None
        result.append((str(relative), state, digest))
    if manifest and all(cache.snapshot(Path(p)) == state and (state is None or state[-1] <= started)
                        for p, state, _ in result):
        cache.write(manifest, result)
    return [(p, digest) for p, _, digest in result]


def fingerprint(ir, *, resource_cache=None):
    # Hash exact IR data because the lossless export includes provenance. Also hash
    # side files and bundle-resolved bytes (the shared IR hash may not cover these).
    h = sha256(json.dumps(ir.to_dict(), sort_keys=True, separators=(",", ":"), allow_nan=False).encode())
    for ref in sorted(references(ir)):
        path = resolve(ir, ref)
        for relative, digest in _resource_hashes(path, resource_cache):
            h.update(os.path.relpath(relative, path.parent).encode())
            h.update(b"missing\0" if digest is None else bytes.fromhex(digest))
    return h.hexdigest()


def source_fingerprint(path, ir):
    """Hash a build source, its dependency closure, and the imported geometry bytes."""
    from ._stat_cache import cache_dir

    cache = cache_dir("composition-resources")
    h = sha256(fingerprint(ir, resource_cache=cache).encode())
    if path is not None:
        for relative, digest in _resource_hashes(path, cache):
            h.update(os.path.relpath(relative, path.parent).encode())
            h.update(b"missing\0" if digest is None else bytes.fromhex(digest))
    return h.hexdigest()
