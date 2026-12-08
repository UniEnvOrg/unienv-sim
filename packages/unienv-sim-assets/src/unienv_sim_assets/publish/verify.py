"""Run G1–G12 on staged plain trees and bind the evidence to the release inputs."""
from contextlib import contextmanager
from dataclasses import asdict, replace
from functools import cache
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory

from unienv_sim.assets.manifest import package_tier, read_manifest

from .. import bump, external, store
from ..ref import INITIAL_VERSION, AssetRef, Version, parse_ref
from ..resolver import _repo
from ..spec import _variants, package_digest, package_json, read_lock, read_spec
from . import checks, parity
from .common import LOCK, NO_PHYSICS, REPORT, REPOS, SIDECAR, public_only, staged, write
from .pack import TOOLCHAIN, pack_tree, record
from .stage import manifest_document, sidecar_manifest

GATES = tuple(f"G{i}" for i in range(1, 13))


def _locks(envelope, sidecar):
    inventory = store.Inventory.read(sidecar)
    locked = read_lock(envelope / LOCK)
    expected = {name: pair[1] for name, pair in inventory.external.items()}
    if (locked.digest != sidecar["digest"] or locked.external != expected or locked.parts != inventory.parts
            or locked.files != {name: f.sha256 for name, f in inventory.files.items()}):
        raise ValueError("Sidecar and package lock disagree")
    return inventory


def _verify_external(inventory, tree):
    for spec, locked in inventory.external.values():
        for source, dest, expected in external.external_files(spec, locked):
            with external.open_external(spec, source) as stream:
                digest, size = store._hashed(stream, limit=(tree / dest).stat().st_size)
            if digest != expected or record(tree / dest) != {"sha256": expected, "size": size}:
                raise ValueError(f"Pinned external differs from lock: {spec.name}/{source}")


def _snapshot(envelope, sidecar, work):
    """Read the staged inputs once; interpret only validated, privately held bytes."""
    work.mkdir()
    for name in (LOCK, "package.toml"):
        source = envelope / name
        if not store._regular(source):
            raise ValueError(f"Non-regular staged input {name}")
        shutil.copyfile(source, work / name)
    inventory = _locks(work, sidecar)
    live = envelope / "tree"
    if set(store._file_stats(live)) != inventory.hashes.keys():
        raise ValueError("Plain tree and sidecar file lists differ")
    store._verify(live, inventory.hashes)
    if sidecar.get("packing") != TOOLCHAIN:
        raise ValueError(f"Expected the staging packer and zlib build: {sidecar.get('packing')}")
    if {p.name for p in envelope.glob("*.zip")} != inventory.archives.keys():
        raise ValueError("Staged zip paths differ from the sidecar")
    tree = work / "tree"
    tree.mkdir()

    @contextmanager
    def archive_file(name):
        source = envelope / name
        if not store._regular(source):
            raise ValueError(f"Non-regular staged archive {name}")
        archive = work / name
        shutil.copyfile(source, archive)
        yield archive
        archive.unlink()

    store.extract_archives(inventory, tree, archive_file)
    for name in inventory.hashes.keys() - inventory.files.keys():
        with (live / name).open("rb") as stream:
            store._copy(stream, tree / name, inventory.hashes[name])
    hashes = {name: record(tree / name)["sha256"] for name in store._file_stats(tree)}
    if package_digest(hashes) != sidecar["digest"]:
        raise ValueError("Extracted content differs from the staged digest")
    with TemporaryDirectory(dir=work, prefix="repack-") as tmp:
        if pack_tree(tree, inventory.files, Path(tmp)) != sidecar["archives"]:
            raise ValueError("Re-packing does not reproduce the staged archive inventory")
    return inventory


def _bump(sidecar, spec, catalog, snapshot, asset, work):
    tier = catalog.tier
    versions = snapshot.index["packages"].get(spec.id, {})
    tolerances = bump.BumpTolerances(**spec.parity.get("tolerances", {}))
    if not versions:
        if spec.version != INITIAL_VERSION:
            raise ValueError(f"First published version must be {INITIAL_VERSION}")
        return {"required": "none", "previous": None}
    old = max(versions, key=lambda v: (Version.parse(v).precedence, v))
    previous_version = Version.parse(old)
    if previous_version.major == 0 and spec.version.major > 0 and spec.version != Version(1, 0, 0):
        raise ValueError("Leaving 0.x requires an explicit, human-validated 1.0.0 release")
    declared = checks.declared_bump(old, str(spec.version))
    ref = str(AssetRef(spec.id, old, REPOS[tier], versions[old]["digest"]))
    prior, metadata = catalog.locate(ref, work, published=True)
    if sidecar["kind"] != metadata["kind"]:
        result = {"required": "major", "findings": [{"detail": "Package kind changed"}]}
    elif asset is None:
        result = {"required": "revision" if sidecar["digest"] != metadata["digest"] else "none", "findings": []}
    else:
        from unienv_sim.assets import Asset

        previous = Asset.load(catalog.recipe_tree(prior, metadata, work))
        result = asdict(bump.required_bump(previous, asset, tolerances=tolerances))
    required = bump.release_bump(result["required"], previous_version)
    if bump._RANK[required] > bump._RANK[declared]:
        raise ValueError(f"Needs {required} bump from {old}, declared {declared}: {result['findings']}")
    return {**result, "compatibility_required": result["required"], "required": required, "previous": ref, "declared": declared}


def verify(staging, *, catalog, backends=parity.BACKENDS, host_env=(), library=None):
    backends = tuple(backends)
    if not backends or len(set(backends)) != len(backends) or not set(backends) <= set(parity.BACKENDS):
        raise ValueError("Expected all or a comma-separated list of distinct B7 backends")
    unknown = [value for value in host_env if value.partition("=")[0] not in backends or not value.partition("=")[2]]
    if unknown:
        raise ValueError(f"Expected --host-env BACKEND=ENV for selected backends: {unknown}")
    snapshot = catalog.snapshot(catalog.tier)
    envelopes = [(p, store.read_json(p / SIDECAR)) for p in staged(staging)]
    with TemporaryDirectory(prefix="unienv-verify-") as tmp:
        copies = []
        for i, (envelope, sidecar) in enumerate(envelopes):
            work = Path(tmp) / str(i)
            try:
                inventory = _snapshot(envelope, sidecar, work)
            except Exception as exc:
                inventory, error = None, checks.scrub(str(exc), str(work), str(envelope))
            else:
                error = None
                catalog.add(work, sidecar)
            copies.append((envelope, sidecar, work, inventory, error))
        reports = [_one(envelope, sidecar, catalog, snapshot, backends, host_env, library, copy, inventory, error)
                   for envelope, sidecar, copy, inventory, error in copies]
        catalog.local.clear()  # Do not leave scratch entries in a caller's catalog.
    if staging not in {p for p, _ in envelopes}:
        write(staging / REPORT, {"schema": 1, "ok": all(r["ok"] for r in reports), "repo": catalog.tier,
                                 "index_parent": snapshot.parent, "packages": reports})
    return reports


def _one(envelope, sidecar, catalog, snapshot, backends, host_env, library, copy, inventory, error):
    gates = {key: {"status": "blocked"} for key in GATES}
    rows = {}
    reports = envelope / "reports"
    reports.mkdir(exist_ok=True)
    for name in ("portable.json", "portable-manifests.json", "loaded.json"):
        (reports / name).unlink(missing_ok=True)
    tree = copy / "tree"

    def gate(key, action):
        try:
            result = action()
        except Exception as exc:
            gates[key] = {"status": "failed", "detail": checks.scrub(str(exc), str(tree), str(envelope), str(copy))}
            return None
        gates[key] = {"status": "passed"}
        if isinstance(result, dict):
            gates[key]["evidence"] = parity._sanitize(result)
        return result

    def schema():
        spec = read_spec(copy / "package.toml")
        manifest = read_manifest(tree)
        if (spec.id, str(spec.version), spec.kind) != (sidecar["id"], sidecar["version"], sidecar["kind"]):
            raise ValueError("Package identity disagrees with the staged sidecar")
        if spec.kind in {"arm", "eef", "mount", "base"} and (manifest.interface is None or manifest.interface.role != spec.kind):
            raise ValueError("Robot part kind must match its declared interface role")
        if spec.kind == "assembled" and manifest.composition is None:
            raise ValueError("An assembled recipe requires composition.json")
        return spec, manifest

    parsed = gate("G1", schema)
    gates["G11"] = {"status": "passed"} if error is None else {"status": "failed", "detail": error}
    with TemporaryDirectory(dir=copy, prefix=".verify-") as tmp:
        work = Path(tmp)
        if inventory is not None:
            gate("G9", lambda: _verify_external(inventory, tree))
            gate("G4", lambda: checks.denylist(library, inventory.hashes))
            gate("G10", lambda: checks.privacy(tree, inventory.hashes))
        if parsed is not None and inventory is not None:
            spec, manifest = parsed
            licences = checks.labels(spec, inventory.hashes)

            def authored():
                if (tree / "package.json").read_bytes() != package_json(replace(spec, licenses=licences)):
                    raise ValueError("package.toml and digested package.json disagree")
                hashes = {name: sha for name, sha in inventory.hashes.items() if name != "manifest.json"}
                expected = manifest_document(spec, hashes, {name: licences[name] for name in hashes if name in licences})
                if store.read_json(tree / "manifest.json") != expected:
                    raise ValueError("Staged manifest differs from authored sources or file hashes")
                if sidecar["manifest"] != sidecar_manifest(expected, sidecar):
                    raise ValueError("Sidecar manifest differs from staged manifest")
                if sidecar["attribution"] != spec.attribution or sidecar["variants"] != spec.variants or sidecar["interface"] != spec.interface:
                    raise ValueError("Sidecar metadata differs from package.toml")
                ext = {name: pair[0] for name, pair in inventory.external.items()}
                if ext != {row.name: row for row in spec.external}:
                    raise ValueError("External declarations differ from package.toml")
                local = set(spec.files) | {"package.json", "manifest.json"} | ({"composition.json"} if spec.composition else set())
                if inventory.files.keys() != local:
                    raise ValueError("Archive file list differs from authored and generated files")

            gate("G1", authored)

            def licence():
                missing = inventory.hashes.keys() - licences.keys()
                if missing:
                    raise ValueError(f"Missing [licenses] rules for {sorted(missing)}")
                labels = set(licences.values())
                for ref in inventory.parts.values():
                    _, part = catalog.locate(ref, work)
                    labels.update(part["licenses"])
                tier = package_tier(labels)
                if tier != catalog.tier or tier != sidecar["tier"] or (tier == "nc" and public_only()):
                    raise ValueError(f"Licence tier {tier!r} is not allowed in {catalog.tier!r}")
                if sidecar["file_licenses"] != licences or sidecar["licenses"] != sorted(labels):
                    raise ValueError("Sidecar licence inventory differs from authored rules")

            gate("G3", licence)
            gate("G5", lambda: checks.notices(spec, tree, licences))
            gate("G2", lambda: checks.closure(manifest, inventory.hashes))

            def composition():
                if spec.composition is None:
                    if inventory.parts or sidecar["composition"] is not None:
                        raise ValueError("Unexpected composition or parts")
                    return tree
                recipe = store.read_json(manifest.composition)
                if recipe != sidecar["composition"] or recipe != {**spec.composition, "parts": inventory.parts}:
                    raise ValueError("Staged recipe differs from its authored form or pins")
                if spec.composition["parts"].keys() != inventory.parts.keys():
                    raise ValueError("Composition must pin each authored part")
                for name, pin in inventory.parts.items():
                    selector, resolved = parse_ref(spec.composition["parts"][name]), parse_ref(pin)
                    if (selector.local or selector.repo is not None and _repo(selector.repo) != _repo(resolved.repo)
                            or selector.id != resolved.id or not selector.matches(Version.parse(resolved.spec.removeprefix("=")))
                            or selector.digest is not None and selector.digest != resolved.digest):
                        raise ValueError(f"Pinned part {name!r} does not match its authored selector")
                scratch = catalog.recipe_tree(tree, sidecar, work)
                from unienv_sim.assets import Asset

                Asset.load(scratch)  # C8 validates part interfaces, roles, mounts and grafts.
                return scratch

            eligible = all(gates[key]["status"] == "passed" for key in ("G1", "G2", "G11"))
            scratch = gate("G12", composition) if eligible else None
            if scratch is not None:
                asset = gate("G6", lambda: checks.canonical(scratch, spec.kind, inventory.hashes))
                if gates["G6"]["status"] == "passed":
                    sidecar["physics_class"] = physics_class = checks.physics_class(asset)
                    gate("G8", lambda: _bump(sidecar, spec, catalog, snapshot, asset, work))
                    if spec.kind in NO_PHYSICS:
                        gates["G7"] = {"status": "skipped", "detail": "No physics content"}
                    elif all(gates[key]["status"] == "passed" for key in ("G3", "G4", "G5", "G8", "G9", "G10")):
                        portable = reports / "portable.json"
                        loaded = reports / "loaded.json"
                        try:
                            parity.run(scratch, portable)
                        except Exception as exc:
                            gates["G6"]["portable_detail"] = checks.scrub(str(exc), str(scratch))

                        @cache
                        def resolve_part(path):
                            if not path:
                                raise ValueError("Runner part path is empty")
                            refs, part = inventory.parts, asset
                            for slot in path:
                                ref = refs[slot]
                                part = part.composition.parts[slot]
                                root, metadata = catalog.locate(ref, work)
                                refs = metadata["parts"]
                            # Use provenance from package.json, which is part of the pinned digest.
                            declarations = _variants(store.read_json(root / "package.json").get("variants", {}),
                                                     store.read_json(root / "manifest.json")["sources"])
                            findings, errors = parity._variant_findings(declarations, part, store.Inventory.read(metadata).external)
                            return ref, part.manifest.sources, declarations, findings, errors

                        def loaded_gate():
                            nonlocal rows
                            payload = parity.run(scratch, loaded, backends=backends, host_env=host_env)
                            rows, errors = parity.evaluate(payload, spec, asset, physics_class, selected=backends,
                                                           locked=inventory.external,
                                                           resolve_part=resolve_part if spec.composition is not None else None)
                            if errors:
                                raise ValueError("; ".join(errors))

                        gate("G7", loaded_gate)
    sidecar["parity"] = rows
    write(copy / SIDECAR, sidecar)
    if gates["G10"]["status"] == "passed":
        gate("G10", lambda: checks.privacy(copy, [SIDECAR]))
    write(envelope / SIDECAR, sidecar)
    report = {k: sidecar[k] for k in ("id", "version", "kind", "digest", "tier", "licenses", "file_licenses",
                                      "attribution", "physics_class", "parity", "variants", "parts")}
    report.update(schema=1, repo=catalog.tier, index_parent=snapshot.parent, backends=list(backends), gates=gates,
                  ok=all(gate["status"] in {"passed", "skipped"} for gate in gates.values()),
                  reports={key: name for key, name in (("portable", "reports/portable.json"), ("loaded", "reports/loaded.json"))
                           if (envelope / name).is_file()},
                  inputs={name: record(copy / name) for name in (SIDECAR, LOCK, "package.toml") if (copy / name).is_file()})
    write(envelope / REPORT, report)
    return report
