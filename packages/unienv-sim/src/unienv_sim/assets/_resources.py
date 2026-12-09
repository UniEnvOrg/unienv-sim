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


# XML declarations are not exposed in MjModel. Admit only unambiguous local
# includes; the compiler remains authoritative for its binary/mesh assets.
def mjcf_include_paths(base, directory, name):
    """Two local include candidates, accepted only when native selection is unambiguous."""
    while name and name.startswith('./'):
        name = name[2:]
    if (not name or any(c in name for c in '\\:%?#') or any(ord(c) < 32 for c in name)
            or any(piece in ('', '.', '..') for piece in name.split('/'))):
        raise ValueError(f'Unsafe MJCF include file {name!r}; use an unambiguous relative POSIX path')
    first, local = (Path(os.path.abspath(parent / name)) for parent in (base, directory))
    first_exists, local_exists = first.is_file(), local.is_file()
    if first != local and first_exists and local_exists:
        # Even aliases of the same file have different lexical child bases.
        raise ValueError(f'Ambiguous MJCF include {name!r}: both {first} and {local} exist')
    return first, local, first if first_exists else local


def mjcf_model_paths(path, model):
    """Files the MuJoCo compiler actually resolved, including compiler paths."""
    return tuple(dict.fromkeys(Path(os.path.abspath(path.parent / os.fsdecode(raw)))
                               for raw in model.paths.split(b"\0") if raw))


def mjcf_compile_with_fresh_assets(mujoco, spec):
    """Compile a parsed MJCF with content-stamped VFS entries for its file assets.

    Keep XML search entirely native. MuJoCo 4.1.0's user_objects.cc and
    user_mesh.cc join the *parsed* filename with the model and compiler
    directories only at compile time (file paths can already be absolute).
    BufferProvider stamps these exact file paths by content, whereas the
    filesystem provider stamps only to the second. The local VFS leaves
    the process-wide cache and its unrelated entries alone.
    """
    def resolved(directory, name):
        if not name:
            return None
        name = name.replace('\\', '/')
        if spec.strippath:
            name = name.rsplit('/', 1)[-1]
        return Path(os.path.abspath(Path(spec.modelfiledir.replace('\\', '/'))
                                    / directory.replace('\\', '/') / name))

    compiler = spec.compiler
    files = {resolved(compiler.meshdir, asset.file)
             for asset in (*spec.meshes, *spec.hfields, *spec.skins)}
    # Ineligible automatic passthrough textures fall back to embedding and
    # still need fresh bytes. Explicit embed=false ineligible textures must
    # retain the compiler's own diagnostic, not get silently embedded.
    embed = mujoco.mjtEmbed
    passthrough = int(compiler.passthrough) & int(mujoco.mjtPassthrough.mjPASSTHROUGH_TEXTURES)
    referenced, embedded = set(), set()
    for texture in spec.textures:
        by_ref = texture.embed == embed.mjEMBED_FALSE or (
            texture.embed == embed.mjEMBED_AUTO and passthrough and texture.file and not len(texture.data)
            and texture.builtin == mujoco.mjtBuiltin.mjBUILTIN_NONE and not (texture.hflip or texture.vflip)
            and tuple(texture.gridsize) == (1, 1))
        if by_ref:
            referenced.add(resolved(compiler.texturedir, texture.file))
        else:
            embedded.update(resolved(compiler.texturedir, name) for name in (texture.file, *texture.cubefiles))
    files.discard(None)
    referenced.discard(None)
    # VFS performs a basename fallback even for an unmounted full path.
    # Leave all colliding texture paths on disk. The IR takes their path,
    # not their decoded pixels; file hashes still use current disk bytes.
    reference_names = {file.name.lower() for file in referenced}
    files.update(file for file in embedded if file is not None and file.name.lower() not in reference_names)
    if not files:
        return spec.compile()
    # A VFS falls back to case-insensitive basename lookup for an unmounted
    # path. Never let such a match satisfy an unrelated, missing asset.
    present = {file for file in files if file.is_file()}
    missing_names = {file.name.lower() for file in (files - present) | referenced}
    if any(file.name.lower() in missing_names for file in present):
        raise ValueError('Cannot isolate MJCF assets with a missing path and a competing basename')
    with mujoco.MjVfs() as vfs:
        for file in sorted(present):
            vfs[str(file)] = file.read_bytes()
        return spec.compile(vfs=vfs)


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


def mjcf_has_compiler_asset_dir(node):
    # MuJoCo 4.1.0's src/xml/xml_util.cc:ResolveFilePath checks existence
    # under the reader's asset directory before falling back to the include
    # directory. The compiler merges directory attributes separately, and
    # MjModel.paths doesn't retain the unsuccessful parser candidates.
    return node.tag == 'compiler' and not node.attrib.keys().isdisjoint({'assetdir', 'meshdir', 'texturedir'})


def _mjcf_xml_dependencies(path, *, missing=False):
    """Find the lexical XML closure and whether its asset search is stat-cacheable."""
    from xml.etree import ElementTree as ET

    path = Path(os.path.abspath(path))
    # Do not compile unrelated XML formats that use the same suffix.
    try:
        root = ET.parse(path).getroot()
    except ET.ParseError:
        if path.suffix.lower() != '.mjcf':
            return
        raise
    if root.tag.lower() not in {'mujoco', 'mujocoinclude'}:
        return
    if root.tag == 'mujocoinclude':
        raise ValueError(f'MJCF fragment {path} needs its top-level model to resolve dependencies')

    files, seen = set(), set()
    stat_cacheable = True
    queue = [(path, root, frozenset())]
    while queue:
        document, xml, active = queue.pop()
        ancestry, cycle = mjcf_include_visit(document, seen, active)
        if cycle:
            raise ValueError(f'Cyclic MJCF include at {document}')
        if ancestry is None:
            continue
        for node in xml.iter():
            if node.tag == 'include':
                first, local, chosen = mjcf_include_paths(path.parent, document.parent, node.get('file'))
                if missing:
                    files.update((first, local))
                files.add(chosen)
                stat_cacheable &= local.parent == path.parent
                queue.append((chosen, ET.parse(chosen).getroot(), ancestry))
            elif node.tag == 'attach':
                raise ValueError(f'File-backed MJCF <attach> cannot be audited: {document}')
            elif mjcf_has_compiler_asset_dir(node):
                stat_cacheable = False
    return files, stat_cacheable


def _mjcf_files(path, *, missing=False, xml_only=False):
    path = Path(os.path.abspath(path))
    xml = _mjcf_xml_dependencies(path, missing=missing)
    if xml is None:
        return
    files, _ = xml
    if xml_only:
        yield from sorted(files)
        return

    # Never infer effective assetdir/meshdir from XML ordering. This function
    # may also be called for native source hashing outside the asset importer.
    from ..mujoco_gl import default_mujoco_gl

    default_mujoco_gl()
    import mujoco

    files.update(mjcf_model_paths(path, mujoco.MjSpec.from_file(str(path)).compile()))
    yield from sorted(files - {path})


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
            if item.suffix.lower() in {".xml", ".mjcf"}:
                for ref in _mjcf_files(item, missing=_missing_precedence):
                    # _mjcf_files already walked the XML with its top-level
                    # context. Do not recompile includes as separate models.
                    if ref.suffix.lower() in {".xml", ".mjcf"}:
                        visited[ref] = ref.resolve()
                    else:
                        todo.append(ref)
            else:
                todo.extend(Path(os.path.abspath(item.parent / ref)) for ref in dependencies(item))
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

    version = 8 if path.suffix.lower() in {".xml", ".mjcf"} else 5 if path.suffix.lower() in {".usd", ".usda", ".usdc"} else 4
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
    if manifest and path.is_file() and path.suffix.lower() in {".xml", ".mjcf"}:
        xml = _mjcf_xml_dependencies(path)
        if xml is not None and not xml[1]:
            manifest = None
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
