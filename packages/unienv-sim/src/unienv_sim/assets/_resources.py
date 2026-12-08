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
    """Direct, local side files referred to by glTF, OBJ/MTL and COLLADA."""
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
        from xml.etree import ElementTree as ET

        try:
            root = ET.parse(path).getroot()
        except ET.ParseError:
            return
        if root.tag in {"mujoco", "mujocoinclude"}:
            for node in root.iter("include"):
                if name := node.get("file"):
                    yield name
    elif suffix == ".dae":
        from xml.etree import ElementTree as ET

        for node in ET.parse(path).findall(".//{*}image/{*}init_from"):
            if node.text and not urlsplit(node.text.strip()).scheme:
                yield unquote(node.text.strip())


def resource_files(path):
    """Map lexical paths (for portable copying) to the files read there."""
    path = Path(os.path.abspath(path))
    todo, visited = [path], {}
    while todo:
        item = todo.pop()
        if item in visited:
            continue
        visited[item] = item.resolve()
        if item.is_file():
            for ref in dependencies(item):
                candidate = Path(os.path.abspath(item.parent / ref))
                # MuJoCo also searches relative to the top-level model for nested includes.
                fallback = Path(os.path.abspath(path.parent / ref))
                todo.append(candidate)
                if item.suffix.lower() in {".xml", ".mjcf"} and not candidate.is_file():
                    todo.append(fallback)
    return visited


def _resource_hashes(path, root):
    """Memoize side-file enumeration and content SHA by stat, not by mtime alone."""
    from . import _stat_cache as cache
    from .ir import file_hash

    manifest = cache.entry(root, f"3:{path}") if root is not None else None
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
    for relative, file in sorted(resource_files(path).items()):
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
