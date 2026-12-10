"""Run G1–G13 on staged plain trees and bind the evidence to the release inputs."""
from collections import Counter
from contextlib import contextmanager, nullcontext
from dataclasses import asdict, replace
from functools import cache
import os
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory

from unienv_sim.assets.manifest import package_tier, read_manifest

from .. import bump, external, store
from ..layout import (LAYOUT_FILE, LAYOUT_METADATA, check_layout_documents, check_layout_payload,
                      check_layout_sidecar, read_layout)
from ..licenses import LicensePolicyError
from ..ref import AssetRef, Version, parse_ref
from ..resolver import _repo
from ..spec import _variants, package_digest, package_json, read_lock, read_spec
from . import _g7_reuse, checks, frame, frame_sheet, ovrtx, parity
from .common import FRAME_SHEET, LOADED_REPORT, LOCK, NO_PHYSICS, REPORT, REPOS, SIDECAR, VERIFY_REPORT_SCHEMA, public_only, staged, write
from .pack import TOOLCHAIN, pack_tree, record
from .stage import manifest_document, sidecar_manifest

GATES = tuple(f"G{i}" for i in range(1, 14))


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
    layout = sidecar["kind"] == "layout" or sidecar["id"].startswith("layouts/")
    if layout:
        check_layout_payload(inventory.files, sidecar["attribution"], external=inventory.external,
                             metadata=LAYOUT_METADATA)
        check_layout_sidecar(sidecar, inventory, REPOS[sidecar["tier"]])
    live = envelope / "tree"
    if store._file_stats(live, include_reserved=layout).keys() != inventory.hashes.keys():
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
    checks.check_published_digest(snapshot.index, spec.id, spec.version, sidecar["digest"])
    versions = snapshot.index["packages"].get(spec.id, {})
    tolerances = bump.BumpTolerances(**spec.parity.get("tolerances", {}))
    previous_version, declared = checks.version_transition(versions, spec.version)
    if previous_version is None:
        return {"required": "none", "previous": None}
    old = str(previous_version)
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


def _loaded_evaluator(spec, asset, sidecar, inventory, catalog, work, backends):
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
        # Provenance comes from the pinned part, not the raw runner report.
        declarations = _variants(store.read_json(root / "package.json").get("variants", {}),
                                 store.read_json(root / "manifest.json")["sources"],
                                 assembled=part.composition is not None)
        findings, errors = parity._variant_findings(declarations, part, store.Inventory.read(metadata).external)
        return ref, part.manifest.sources, declarations, findings, errors

    def evaluate(payload):
        return parity.evaluate(payload, spec, asset, checks.physics_class(asset), selected=backends,
                               digest=sidecar["digest"], locked=inventory.external,
                               resolve_part=resolve_part if spec.composition is not None else None)

    return evaluate


def _dispositions(envelopes, rows, backends):
    if rows and not set(parity.RELEASE_BACKENDS) <= set(backends):
        raise ValueError("--disposition-row requires the release backends")
    by_envelope = {}
    for row in rows:
        identity = row.get("package") if isinstance(row, dict) else None
        matches = [(p, sidecar) for p, sidecar in envelopes
                   if identity == {key: sidecar[key] for key in ("id", "version", "digest")}]
        if len(matches) != 1:
            raise ValueError("gave_up row must match the staged package id, version and digest of exactly one envelope")
        path, sidecar = matches[0]
        parity.validate_disposition(row, identity)
        if sidecar["kind"] in NO_PHYSICS:
            raise ValueError("Cannot dispose a backend for a package without loaded parity")
        skipped = by_envelope.setdefault(path, {})
        backend = row["backend"]
        if backend not in backends:
            raise ValueError(f"Disposition backend {backend} was not selected for verification")
        if backend not in parity.RELEASE_BACKENDS and set(backends) != set(parity.BACKENDS):
            raise ValueError("Disposing a diagnostic backend requires verify --backends all")
        if backend in skipped:
            raise ValueError(f"Repeated disposition for {sidecar['id']}: {backend}")
        skipped[backend] = row
        if set(parity.RELEASE_BACKENDS) <= skipped.keys():
            raise ValueError("G7 needs at least one measured backend among MuJoCo and OvPhysX")
    return by_envelope


def verify(staging, *, catalog, backends=parity.RELEASE_BACKENDS, host_env=(), library=None, frame_sheets=False,
           supervisor=None, disposition_rows=(), reuse_from=(), ovrtx_store=None):
    backends = tuple(backends)
    if len(set(backends)) != len(backends) or not set(backends) <= set(parity.BACKENDS):
        raise ValueError("Expected all, none, or a comma-separated list of distinct B7 backends")
    unknown = [value for value in host_env if value.partition("=")[0] not in backends or not value.partition("=")[2]]
    if unknown:
        raise ValueError(f"Expected --host-env BACKEND=ENV for selected backends: {unknown}")
    if supervisor is not None:
        if type(supervisor) is not parity.SupervisedRunner or host_env:
            raise ValueError("Pass a stock SupervisedRunner with one cell per selected backend instead of --host-env")
        supervisor = supervisor._snapshot()
        staging = Path(staging).absolute()
        library = Path(library).absolute() if library is not None else None
    run = parity.run if supervisor is None else supervisor.run
    stock = supervisor is not None or run is parity._stock_run
    checkout = _g7_reuse.checkout() if stock and backends else None
    smoke = 'ovphysx' in backends and set(backends) != set(parity.BACKENDS)
    runtime = _g7_reuse.Runtime(host_env, supervisor, ovphysx_smoke=smoke) if checkout is not None else None
    from unienv_sim.assets._g7_inputs import CHECKOUT

    # Only stock dispatch may seed observations. Scope the checkout pointer to
    # the exact subprocesses owned by this verification.
    launch = {"capture": (CHECKOUT, str(checkout.root))} if checkout is not None else {}

    snapshot = catalog.snapshot(catalog.tier)

    with (parity.private_python(os.environ, use_current=True) if stock else nullcontext()) as isolated:
        if runtime is not None:
            runtime.probe_env = isolated
        if isolated is not None:
            launch["python_cache"] = isolated["PYTHONPYCACHEPREFIX"]
        envelopes = [(p, store.read_json(p / SIDECAR)) for p in staged(staging)]
        dispositions = _dispositions(envelopes, disposition_rows, backends)
        if supervisor is not None:
            needed = {backend for p, _ in envelopes for backend in backends if backend not in dispositions.get(p, {})}
            if not needed <= supervisor.cells.keys():
                raise ValueError("Pass a stock SupervisedRunner with one cell per measured backend instead of --host-env")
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
            reports = [_one(envelope, sidecar, catalog, snapshot, backends, host_env, library, copy, inventory, error,
                            frame_sheets, run, reuse_from, checkout, runtime, launch, dispositions.get(envelope, {}), ovrtx_store)
                       for envelope, sidecar, copy, inventory, error in copies]
            catalog.local.clear()  # Do not leave scratch entries in a caller's catalog.
        if staging not in {p for p, _ in envelopes}:
            write(staging / REPORT, {"schema": VERIFY_REPORT_SCHEMA, "ok": all(r["ok"] for r in reports), "repo": catalog.tier,
                                     "index_parent": snapshot.parent, "packages": reports})
        return reports


def _one(envelope, sidecar, catalog, snapshot, backends, host_env, library, copy, inventory, error,
         frame_sheets, run, reuse_from, checkout, runtime, launch, dispositions, ovrtx_store):
    gates = {key: {"status": "blocked"} for key in GATES}
    rows = {}
    cells = {}
    sheet_record = loaded_record = render_records = None
    pending_ovrtx = False
    sidecar.pop("frame_check", None)
    reports = envelope / "reports"
    if reports.is_symlink():
        raise ValueError("G7 evidence directory cannot be a symlink")
    reports.mkdir(exist_ok=True)
    (envelope / FRAME_SHEET).unlink(missing_ok=True)
    for name in ovrtx.INPUTS:
        (envelope / name).unlink(missing_ok=True)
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
        if spec.kind in {"arm", "eef", "mount", "base", "camera"} and (manifest.interface is None or manifest.interface.role != spec.kind):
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
            gate("G10", lambda: checks.privacy(tree, inventory.hashes, external=inventory.hashes.keys() - inventory.files.keys()))
        if parsed is not None and inventory is not None:
            spec, manifest = parsed
            licences = checks.labels(spec, inventory.hashes)

            def authored():
                if spec.kind == "layout":
                    check_layout_payload(inventory.files, spec.attribution, metadata=LAYOUT_METADATA, root=tree)
                    check_layout_documents(store.read_json(tree / "package.json"), store.read_json(tree / "manifest.json"),
                                           id=spec.id, version=spec.version, files=inventory.files, hashes=inventory.hashes)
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
                if sidecar.get("frame") != spec.frame:
                    raise ValueError("Sidecar frame declaration differs from package.toml")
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
                checks.package_lane(spec.id, tier)
                checks.package_lane(spec.id, catalog.tier)
                if tier != catalog.tier or tier != sidecar["tier"] or (tier == "nc" and public_only()):
                    raise ValueError(f"Licence tier {tier!r} is not allowed in {catalog.tier!r}")
                if sidecar["file_licenses"] != licences or sidecar["licenses"] != sorted(labels):
                    raise ValueError("Sidecar licence inventory differs from authored rules")

            gate("G3", licence)
            gate("G5", lambda: checks.notices(spec, tree, licences))
            gate("G2", lambda: checks.closure(manifest, inventory.hashes))

            def composition():
                if spec.kind == "layout":
                    from unienv_sim.assets import Asset

                    layout = read_layout(tree / LAYOUT_FILE, pinned=True)
                    if layout.parts != inventory.parts or sidecar["composition"] is not None:
                        raise ValueError("Layout refs do not match their package lock")
                    assets = {}
                    for placement in layout.placements:
                        if placement.ref not in assets:
                            root, part = catalog.locate(placement.ref, work)
                            if part["tier"] == "nc" and sidecar["tier"] == "public":
                                raise LicensePolicyError(f"Public layout cannot use NC part {placement.ref}")
                            if part["kind"] not in {"scene", "fixture"}:
                                raise ValueError(f"{placement.name}: layout can only reference scene and fixture packages")
                            assets[placement.ref] = part["kind"], Asset.load(catalog.recipe_tree(root, part, work)).ir
                        layout.validate_asset(placement, *assets[placement.ref])
                    return tree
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
                    if spec.kind in frame.NO_FRAME:
                        gates["G13"] = {"status": "skipped", "detail": "No physical asset frame"}
                    else:
                        blocking = frame.blocking(spec.kind, spec.version)

                        def mirror(ref):
                            pin = catalog.select(ref)
                            root, metadata = catalog.locate(pin, work)
                            if sidecar["tier"] == "public" and metadata["tier"] != "public":
                                raise LicensePolicyError("A public frame check cannot use a gated mirror peer")
                            mirror_tree = catalog.recipe_tree(root, metadata, work)
                            from unienv_sim.assets import Asset

                            return Asset.load(mirror_tree), store.read_json(root / "package.json").get("frame"), pin

                        try:
                            evidence = frame.inspect(asset, spec.kind, spec.frame, peer=mirror, package_id=spec.id,
                                                     metadata=spec.metadata)
                            if frame_sheets or blocking:
                                try:
                                    image = work / "frame-sheet.png"
                                    frame_sheet.generate(asset, evidence, work, image,
                                                         title=f"{spec.id}@{spec.version}  {sidecar['digest']}")
                                    shutil.copyfile(image, envelope / FRAME_SHEET)
                                    sheet_record = record(image)
                                    evidence["sheet"] = {"path": FRAME_SHEET, **sheet_record}
                                except Exception as exc:
                                    evidence["sheet_error"] = checks.scrub(str(exc), str(work), str(tree))
                            ok = evidence["outcome"] == "passed" and sheet_record is not None
                            status = ("passed" if ok else "failed") if blocking else "reported"
                            gates["G13"] = {"status": status, "detail": f"Canonical frame: {evidence['outcome']}"
                                            + ("; verified frame sheet required" if blocking and sheet_record is None else ""),
                                            "evidence": parity._sanitize(evidence)}
                            sidecar["frame_check"] = gates["G13"]["evidence"]
                        except Exception as exc:
                            gates["G13"] = {"status": "failed" if blocking else "reported",
                                            "detail": checks.scrub(str(exc), str(work), str(tree)),
                                            "evidence": {"outcome": "inconclusive"}}
                    if spec.kind in NO_PHYSICS:
                        gates["G7"] = {"status": "skipped", "detail": "No physics content"}
                    elif not backends:
                        gates["G7"] = {"status": "deferred", "detail": "No simulator backends selected; not publishable"}
                    elif (gates["G13"]["status"] in {"passed", "reported"} and
                          all(gates[key]["status"] == "passed" for key in ("G3", "G4", "G5", "G8", "G9", "G10"))):
                        portable = reports / "portable.json"
                        loaded = envelope / LOADED_REPORT
                        evaluate = _loaded_evaluator(spec, asset, sidecar, inventory, catalog, work, backends)

                        def loaded_gate():
                            nonlocal rows, cells, loaded_record
                            package = _g7_reuse.package_inputs(copy, sidecar)
                            cached = {} if dispositions else _g7_reuse.candidates(reuse_from, package, backends, checkout, runtime)
                            _g7_reuse.clear_outputs(envelope)
                            without_capture = {k: v for k, v in launch.items() if k != "capture"}
                            try:
                                run(scratch, portable, **without_capture)
                            except Exception as exc:
                                gates["G6"]["portable_detail"] = checks.scrub(str(exc), str(scratch))

                            def fresh(backends):
                                if not backends:
                                    return [], {}
                                environments = tuple(rule for rule in host_env if rule.split('=', 1)[0] in backends)
                                options = dict(without_capture if dispositions else launch)
                                if 'ovphysx' in backends and use_ovphysx_smoke:
                                    options['ovphysx_smoke'] = True
                                payload = run(scratch, loaded, backends=backends, host_env=environments, **options)
                                observed = {raw['backend']: raw.pop('_g7_inputs', None) for raw in payload['reports']}
                                return payload['reports'], observed

                            use_ovphysx_smoke = set(backends) != set(parity.BACKENDS)
                            rank = {backend: i for i, backend in enumerate(backends)}

                            def matrix():
                                raw = [*measured, *dispositions.values(), *(body['row'] for _, body, _ in cached.values())]
                                return {'schema': 1, 'reports': sorted(raw, key=lambda r: rank.get(r['backend'], len(rank))),
                                        'failed': sum(r['status'] == 'failed' for r in raw),
                                        'incomplete': sum(r['status'] == 'incomplete' for r in raw),
                                        'failure_causes': dict(Counter(item.get('cause', 'unexplained')
                                                                      for row in raw for item in row.get('items', ())
                                                                      if item['status'] == 'failed'))}

                            measured, observed = fresh(tuple(b for b in backends if b not in cached and b not in dispositions))
                            while True:
                                payload = matrix()
                                rows, errors = evaluate(payload)
                                # A changed verdict needs a new measurement. A
                                # disposition returned by a runner also disables
                                # reuse for the entire matrix, just like the CLI.
                                given_up = any(row['status'] == 'gave_up' for row in rows.values())
                                stale = tuple(b for b in cached if given_up or rows.get(b) != cached[b][1]['verdict'])
                                if not stale:
                                    break
                                rerun, extra = fresh(stale)
                                for b in stale:
                                    del cached[b]
                                measured.extend(rerun)
                                observed.update(extra)
                            write(loaded, payload)
                            if errors:
                                raise ValueError("; ".join(errors))
                            for backend in dispositions:
                                if rows[backend]["status"] != "gave_up" or not rows[backend]["admissible"]:
                                    raise ValueError(f"{backend}: explicit gave_up disposition is not admissible")
                            if given_up and parity.has_explicit_disposition(payload):
                                raw = parity.validate_disposition_matrix(payload, backends)
                                parity.require_measured_pass(raw, rows)
                            if given_up or any(row.get("inspection_notes") for row in rows.values()):
                                loaded_record = _g7_reuse.loaded_record(loaded, payload)
                                if loaded_record is None:
                                    raise ValueError("Cannot bind the raw loaded report to the staged envelope")
                            if given_up:
                                return  # An administrative row is not reusable native evidence.
                            cells = {b: {'mode': 'fresh'} for b in backends}
                            for raw in measured:
                                b = raw['backend']
                                if inputs := _g7_reuse.seal(envelope, package, b, raw, rows[b], checkout, runtime, observed.get(b)):
                                    cells[b].update(inputs)
                            for b, (claim, _, data) in cached.items():
                                _g7_reuse.copy_receipt(envelope, claim, data)
                                rows[b] = {**rows[b], 'reused_from': claim}
                                cells[b] = {'mode': 'reused', **claim}

                        gate("G7", loaded_gate)
                        if gates["G7"]["status"] == "passed":
                            if ovrtx_store is None:
                                gates["G7"] = {"status": "deferred", "detail": "Physics complete; rerun with --ovrtx-store to bind the OVRTX still"}
                                pending_ovrtx = True
                            else:
                                render_records = gate("G7", lambda: ovrtx.bind(ovrtx_store, envelope, sidecar, catalog, work, asset=asset))
    if gates["G7"]["status"] in {"blocked", "skipped"} or not backends:
        _g7_reuse.clear_outputs(envelope)
    sidecar["parity"] = rows
    if "frame_check" not in sidecar and "evidence" in gates["G13"]:
        sidecar["frame_check"] = gates["G13"]["evidence"]
    write(copy / SIDECAR, sidecar)
    if gates["G10"]["status"] == "passed":
        gate("G10", lambda: checks.privacy(copy, [SIDECAR]))
    write(envelope / SIDECAR, sidecar)
    report = {k: sidecar[k] for k in ("id", "version", "kind", "digest", "tier", "licenses", "file_licenses",
                                      "attribution", "physics_class", "parity", "variants", "parts")}
    report.update(frame=sidecar.get("frame"), frame_check=sidecar.get("frame_check"))
    report.update(schema=VERIFY_REPORT_SCHEMA, repo=catalog.tier, index_parent=snapshot.parent, backends=list(backends), gates=gates,
                  ok=all(gate["status"] in {"passed", "skipped"} or (key == "G7" and gate["status"] == "deferred")
                         or (key == "G13" and gate["status"] == "reported")
                         for key, gate in gates.items()),
                  reports={key: name for key, name in (("portable", "reports/portable.json"), ("loaded", LOADED_REPORT),
                                                                ("frame_sheet", FRAME_SHEET))
                           if (envelope / name).is_file()},
                  inputs={**{name: record(copy / name) for name in (SIDECAR, LOCK, "package.toml") if (copy / name).is_file()},
                          **({FRAME_SHEET: sheet_record} if sheet_record is not None else {}),
                          **({LOADED_REPORT: loaded_record} if loaded_record is not None else {}),
                          **(render_records or {})})
    if pending_ovrtx:
        report["g7_pending_ovrtx"] = True
    if cells:
        report['g7_cells'] = cells
        if checkout is not None:
            report['g7_sha'] = checkout.tip
    write(envelope / REPORT, report)
    return report
