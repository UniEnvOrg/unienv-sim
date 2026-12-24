"""Materialize the locked plain tree and pack our files (never upstream bytes)."""
from dataclasses import asdict, replace
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory

from unienv_sim.assets.manifest import package_tier, read_manifest

from .. import external, store
from ..layout import LAYOUT_FILE, check_layout_payload, decode_layout, layout_document, pin_layout
from ..licenses import LicensePolicyError
from ..ref import parse_ref
from ..spec import ExternalLock, _package_id, package_digest, package_json, read_lock, read_spec
from . import checks
from .common import LOCK, SIDECAR, exact, public_only, write
from .pack import TOOLCHAIN, pack_tree, record


def sidecar_manifest(manifest, sidecar):
    key = exact(sidecar)
    package = {field: sidecar[field] for field in ("id", "version", "tier", "digest", "attribution")}
    return {**manifest, "package": {**package, **({"ref": key} if key else {})}}


def manifest_document(spec, hashes, labels, parts=None):
    recipe = ({"alias": {**spec.alias, "of": parts["alias"]}} if spec.alias else {"sources": spec.sources})
    return {"version": 1, **recipe, "hashes": dict(hashes), "licenses": labels,
            **({"composition": "composition.json"} if spec.composition is not None else {}),
            **({"interface": spec.interface} if spec.interface is not None else {}),
            **({"controllers": spec.controllers} if spec.controllers else {}),
            **({"physics": spec.physics} if spec.physics else {}),
            **({"urdf_mesh_axes": spec.urdf_mesh_axes} if spec.urdf_mesh_axes else {})}


def _plain_input(author, intake, name, source):
    scheme, rel = source.split(":", 1)
    base = author if scheme == "repo" else intake
    if base is None:
        raise ValueError(f"{name} needs --intake")
    path = base / rel
    if not path.resolve().is_relative_to(base) or not store._regular(path) or any(
            (base / parent).is_symlink() for parent in Path(rel).parents):
        raise ValueError(f"Expected a plain {scheme} input file: {rel}")
    return path


def _inputs(spec, author, intake, tree, old, catalog):
    our, upstream, external_rows, locked = {}, {}, [], {}
    for name, source in spec.files.items():
        path = _plain_input(author, intake, name, source)
        dest = tree / name
        store._file_path(name)
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path, dest)
        our[name] = record(dest)
    if spec.kind == "layout":
        check_layout_payload(our, spec.attribution, external=spec.external, root=tree)
    for item in spec.external:
        previous = old.external.get(item.name) if old else None
        if item.sha256 is not None:
            authored = ExternalLock(None, {item.path: item.sha256})
            files = list(external.external_files(item, previous if previous is not None else authored))
        elif previous is not None and previous.rev == item.rev:
            files = list(external.external_files(item, previous))
            if not files:
                raise ValueError(f"Empty external lock for {item.name}")
        else:
            files = [(name, (Path(item.mount) / name).as_posix(), None) for name in external.list_external(item)]
        hashes = {}
        for name, dest, expected in files:
            store._file_path(dest)
            if dest in our or dest in upstream:
                raise ValueError(f"Duplicate package file {dest}")
            path = tree / dest
            path.parent.mkdir(parents=True, exist_ok=True)
            with catalog.open_external(item, name, locked=expected is not None) as stream, path.open("xb") as output:
                digest, size = store._hashed(stream, output, limit=2**31 if item.sha256 is not None else None)
            if expected is not None and digest != expected:
                raise ValueError(f"External {item.name}/{name} differs from its lock")
            hashes[name] = digest
            upstream[dest] = {"sha256": digest, "size": size}
        locked[item.name] = {"rev": item.rev, "files": hashes}
        external_rows.append({**{key: value for key, value in asdict(item).items() if value is not None}, "files": hashes})
    return our, upstream, external_rows, locked


def stage(ids, *, library, intake, out, catalog):
    library, out = library.resolve(), out.resolve()
    intake = intake.resolve() if intake else None
    specs = {}
    for id in ids:
        author = library / _package_id(id)
        if not author.resolve().is_relative_to(library):
            raise ValueError(f"Package outside library: {id}")
        spec = read_spec(author / "package.toml")
        if id != spec.id:
            raise ValueError(f"Package id {spec.id!r} differs from its library path {id!r}")
        specs[id] = spec
    locks = {id: read_lock(library / id / LOCK) for id in specs if (library / id / LOCK).exists()}
    catalog.prepare_externals((item, lock) for id, old in locks.items() for item in specs[id].external
                              if (lock := old.external.get(item.name)) is not None and lock.rev == item.rev)
    done = {}
    out.mkdir(parents=True, exist_ok=True)

    def one(id, visiting):
        if id in visiting:
            raise ValueError(f"Cyclic staged composition at {id}")
        if id in done:
            return
        spec = specs[id]
        layout_data = (layout_document(_plain_input(library / id, intake, LAYOUT_FILE, spec.files[LAYOUT_FILE]))
                       if spec.kind == "layout" else None)
        selectors = (decode_layout(layout_data).parts if spec.kind == "layout" else
                     (spec.composition or {}).get("parts", {}))
        for text in selectors.values():
            part = parse_ref(text)
            if part.id in specs and part.matches(specs[part.id].version):
                one(part.id, visiting | {id})
        author, version = library / id, out / id / str(spec.version)
        if version.exists():
            raise ValueError(f"Staging already exists: {version}; use a fresh output directory")
        with TemporaryDirectory(dir=out, prefix=".stage-") as tmp:
            envelope = Path(tmp) / "version"
            tree = envelope / "tree"
            tree.mkdir(parents=True)
            our, upstream, external_rows, locked = _inputs(spec, author, intake, tree, locks.get(id), catalog)
            generated = {"manifest.json", "package.json"} | ({"composition.json"} if spec.composition is not None else set())
            if generated.intersection(our.keys() | upstream.keys()):
                raise ValueError("A source file uses a generated metadata path")
            store._check_paths(our.keys() | upstream.keys() | generated)
            parts = {}
            part_labels = set()
            if spec.alias:
                parts["alias"] = catalog.select(spec.alias["of"], allow_yanked_exact=False, published=True)
                _, part = catalog.alias_target(parts["alias"], spec.kind, Path(tmp),
                                               listing=spec.metadata if "mass" in spec.alias else None)
                part_labels.update(part["licenses"])
            if selectors:
                parts = {name: catalog.select(text) for name, text in selectors.items()}
                for ref in parts.values():
                    _, part = catalog.locate(ref, Path(tmp))
                    part_labels.update(part["licenses"])
            if spec.kind == "layout":
                if layout_document(tree / LAYOUT_FILE) != layout_data:
                    raise ValueError("Authored layout changed while staging")
                write(tree / LAYOUT_FILE, pin_layout(layout_data, parts))
                our[LAYOUT_FILE] = record(tree / LAYOUT_FILE)
            if spec.composition is not None:
                write(tree / "composition.json", {**spec.composition, "parts": parts})
                our["composition.json"] = record(tree / "composition.json")
            licences = checks.labels(spec, our.keys() | upstream.keys() | generated)
            labels = set(licences.values()) | part_labels
            tier = package_tier(labels)
            checks.package_lane(id, tier)
            if tier == "nc" and public_only():
                raise LicensePolicyError("public-only policy refuses NC packages")
            (tree / "package.json").write_bytes(package_json(replace(spec, licenses=licences)))
            our["package.json"] = record(tree / "package.json")
            hashes = {p: r["sha256"] for p, r in (our | upstream).items()}
            manifest = manifest_document(spec, hashes, {p: licences[p] for p in hashes if p in licences}, parts)
            write(tree / "manifest.json", manifest)
            our["manifest.json"] = record(tree / "manifest.json")
            hashes["manifest.json"] = our["manifest.json"]["sha256"]
            digest = package_digest(hashes, alias_parts=parts if spec.alias else None)
            if tier in catalog.transports:
                checks.check_published_digest(catalog.snapshot(tier).index, spec.id, spec.version, digest)
            sidecar = {"schema": 1, "id": id, "version": str(spec.version), "kind": spec.kind, "tier": tier,
                       "licenses": sorted(labels), "file_licenses": licences, "attribution": spec.attribution,
                       "interface": spec.interface, "frame": spec.frame, "composition": store.read_json(tree / "composition.json") if spec.composition is not None else None,
                       "variants": spec.variants, "parts": parts, "external": external_rows,
                       "digest": digest, "files": our, "parity": {}, "physics_class": None, "packing": TOOLCHAIN}
            try:
                checks.closure(read_manifest(tree), hashes)
                scratch = tree if spec.kind == "layout" else catalog.recipe_tree(tree, sidecar, Path(tmp))
                sidecar["physics_class"] = checks.physics_class(checks.canonical(scratch, spec.kind, hashes))
            except external.DownloadLimit:
                raise
            except Exception:
                # Keep broken candidates stageable so verify can name the gate.
                pass
            sidecar["manifest"] = sidecar_manifest(manifest, sidecar)
            sidecar["archives"] = pack_tree(tree, our, envelope)
            write(envelope / SIDECAR, sidecar)
            lock = {"files": {p: r["sha256"] for p, r in our.items()}, "parts": parts, "external": locked, "digest": digest}
            write(envelope / LOCK, lock)
            shutil.copyfile(author / "package.toml", envelope / "package.toml")
            version.parent.mkdir(parents=True, exist_ok=True)
            envelope.rename(version)
            write(author / LOCK, lock)
        catalog.add(version, sidecar)
        done[id] = version

    for id in ids:
        one(id, set())
    return list(done.values())
