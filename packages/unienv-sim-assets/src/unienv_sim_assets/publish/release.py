"""Publish a verified release or mark an immutable version yanked."""
from copy import deepcopy
from dataclasses import replace
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

from .. import store
from ..layout import LAYOUT_METADATA, check_layout_documents, check_layout_payload, check_layout_sidecar
from ..licenses import LicensePolicyError
from ..ref import AssetRef, Version, parse_ref
from ..resolver import _exact, _repo
from ..spec import package_json, read_spec
from .checks import privacy, version_transition
from . import _g7_reuse, checks, frame, ovrtx, parity
from .common import (FRAME_SHEET, LOADED_REPORT, LOCK, NO_PHYSICS, REPORT, REPOS, SIDECAR,
                     VERIFY_REPORT_SCHEMA, public_only, staged, write)
from .pack import record
from .recovery import PreparedRelease
from .transport import HuggingFace
from .verify import GATES, _bump, _loaded_evaluator


def _now():
    return datetime.now(timezone.utc)


def _release(index, reserved=()):
    prefix = f"release/{_now():%Y-%m-%d}."
    prior = [row["release"] for versions in index["packages"].values() for row in versions.values()]
    return prefix + str(1 + max((int(tag[len(prefix):]) for tag in (*prior, *reserved)
                                 if tag.startswith(prefix) and tag[len(prefix):].isdigit()), default=0))


def _check_inputs(envelope, inputs, inventory, *, layout=False, when="since verification"):
    for name in (SIDECAR, LOCK, "package.toml"):
        if record(envelope / name) != inputs[name]:
            raise ValueError(f"Staged {name} changed {when}")
    if FRAME_SHEET in inputs and (not store._regular(envelope / FRAME_SHEET) or record(envelope / FRAME_SHEET) != inputs[FRAME_SHEET]):
        raise ValueError(f"Staged {FRAME_SHEET} changed {when}")
    if LOADED_REPORT in inputs:
        path = envelope / LOADED_REPORT
        if path.parent.is_symlink() or not store._regular(path) or record(path) != inputs[LOADED_REPORT]:
            raise ValueError(f"Staged {LOADED_REPORT} changed {when}")
    if store._file_stats(envelope / "tree", include_reserved=layout).keys() != inventory.hashes.keys():
        raise ValueError(f"Plain tree listing changed {when}")
    store._verify(envelope / "tree", inventory.hashes)


def _read_bound_json(path, expected, error):
    payload = path.read_bytes()
    if {"sha256": sha256(payload).hexdigest(), "size": len(payload)} != expected:
        raise ValueError(error)
    return store.parse_json(payload)


def _check_raw_parity(envelope, sidecar, report, inventory, catalog):
    inputs, selected = report['inputs'], report['backends']
    admitted = {backend for backend, row in sidecar["parity"].items() if row.get("status") == "gave_up"}
    inspected = any("inspection_notes" in row for row in sidecar["parity"].values())
    if LOADED_REPORT not in inputs:
        if admitted or inspected:
            raise ValueError("Missing bound raw gave_up or inspection evidence; rerun verify")
        return
    payload = _read_bound_json(envelope / LOADED_REPORT, inputs[LOADED_REPORT], "Raw loaded report changed")
    explicit = parity.has_explicit_disposition(payload)
    if admitted.intersection(parity.RELEASE_BACKENDS) and not explicit:
        raise ValueError("Release backend gave_up requires a bound explicit disposition row")
    raw = parity.validate_disposition_matrix(payload, selected) if explicit else None
    if {row["backend"] for row in payload["reports"] if row.get("status") == "gave_up"} != admitted:
        raise ValueError("Raw and normalized gave_up backends disagree")
    spec = read_spec(envelope / "package.toml")
    tree = envelope / "tree"
    if (tree / "package.json").read_bytes() != package_json(replace(spec, licenses=checks.labels(spec, inventory.hashes))):
        raise ValueError("package.toml and digested package.json disagree")
    with TemporaryDirectory(prefix="unienv-publish-g7-") as tmp:
        work = Path(tmp)
        recipe = catalog.recipe_tree(tree, sidecar, work)
        asset = checks.canonical(recipe, spec.kind, inventory.hashes)
        if checks.physics_class(asset) != sidecar["physics_class"]:
            raise ValueError("Verification is not bound to the canonical physics class")
        evaluate = _loaded_evaluator(spec, asset, sidecar, inventory, catalog, work, selected)
        rows, errors = evaluate(payload)
    if errors:
        raise ValueError("; ".join(errors))
    # Reuse claims are checked separately against their original receipts.
    verified = {b: {k: v for k, v in row.items() if k != "reused_from"} for b, row in sidecar["parity"].items()}
    if rows != verified:
        raise ValueError("Raw and normalized parity rows disagree")
    if raw is not None:
        parity.require_measured_pass(raw, rows)


def _verified(envelope, tier):
    report = store.read_json(envelope / REPORT)
    if type(report.get("schema")) is not int or report["schema"] != VERIFY_REPORT_SCHEMA:
        raise ValueError("Unsupported verify report schema; rerun verify before publishing")
    sidecar = _read_bound_json(envelope / SIDECAR, report["inputs"][SIDECAR],
                                    f"Staged {SIDECAR} changed since verification")
    if {"human_validated", "approver", "frame_sheet_confirmed"} & sidecar.keys():
        raise ValueError("Human-validation metadata is recorded at publish, not in staging")
    for key in ("id", "version", "tier", "digest", "parity", "licenses", "file_licenses", "parts", "kind", "physics_class"):
        if report[key] != sidecar[key]:
            raise ValueError(f"Verification is not bound to the staged {key}")
    if any(report.get(key) != sidecar.get(key) for key in ("frame", "frame_check")):
        raise ValueError("Verification is not bound to the staged frame evidence")
    if sidecar["tier"] != tier or report["repo"] != tier or (tier == "nc" and public_only()):
        raise LicensePolicyError(f"Cannot publish staged tier {sidecar['tier']} to {tier}")
    if report.get("gates", {}).get("G7", {}).get("status") == "deferred":
        raise ValueError("G7 is deferred; publish requires release parity and an OVRTX still")
    ver = Version.parse(sidecar["version"])
    frame_status = "skipped" if sidecar["kind"] in frame.NO_FRAME else "passed" if frame.blocking(sidecar["kind"], ver) else "reported"
    if report.get("gates", {}).get("G13", {}).get("status") != frame_status:
        raise ValueError("G13 frame verification has not passed for this release; see verify-report.json")
    expected = {"G13": frame_status, "G7": "skipped" if sidecar["kind"] in NO_PHYSICS else "passed"}
    if report.get("ok") is not True or set(report["gates"]) != set(GATES) or any(
            row["status"] != expected.get(key, "passed") for key, row in report["gates"].items()):
        raise ValueError(f"All verification gates must pass for {sidecar['id']}")
    if frame_status == "passed":
        evidence = sidecar.get("frame_check") or {}
        sheet = evidence.get("sheet", {})
        inputs = report["inputs"]
        if evidence.get("outcome") != "passed" or not inputs.get(FRAME_SHEET) or sheet != {"path": FRAME_SHEET, **inputs[FRAME_SHEET]}:
            raise ValueError("G13 requires a frame sheet bound to the verified release inputs")
    if sidecar["kind"] not in NO_PHYSICS:
        selected = set(report["backends"])
        rows = sidecar["parity"]
        if (not set(parity.RELEASE_BACKENDS) <= selected <= set(parity.BACKENDS) or set(rows) != set(parity.BACKENDS)
                or any(rows[b] != parity.not_verified() for b in rows.keys() - selected)
                or any(rows[b]['status'] == 'not_verified' for b in selected)
                or any(not rows[b]['admissible'] for b in parity.RELEASE_BACKENDS)
                or not parity.has_release_pass(rows)):
            raise ValueError("Publish requires at least one measured pass among MuJoCo and OvPhysX")
        ovrtx.check_inputs(envelope, report['inputs'])
    inventory = store.Inventory.read(sidecar)
    layout = sidecar["kind"] == "layout"
    _check_inputs(envelope, report["inputs"], inventory, layout=layout)
    if layout:
        # A passing report from an older verifier did not enforce this policy.
        tree = envelope / "tree"
        check_layout_payload(inventory.files, sidecar["attribution"], external=inventory.external,
                             metadata=LAYOUT_METADATA, root=tree)
        check_layout_sidecar(sidecar, inventory, REPOS[tier])
        check_layout_documents(store.read_json(tree / "package.json"), store.read_json(tree / "manifest.json"),
                               id=sidecar["id"], version=ver, files=inventory.files, hashes=inventory.hashes)
    for name, expected in inventory.archives.items():
        archive = envelope / name
        if not store._regular(archive) or record(archive) != {"sha256": expected.sha256, "size": expected.size}:
            raise ValueError(f"Staged archive changed since verification: {name}")
    return sidecar, report, inventory


def _check_bump(envelope, sidecar, report, inventory, catalog, snapshot):
    id = sidecar["id"]
    versions = snapshot.index["packages"].get(id, {})
    previous, _ = version_transition(versions, Version.parse(sidecar["version"]))
    pin = None if previous is None else str(AssetRef(id, str(previous), REPOS[catalog.tier], versions[str(previous)]["digest"]))
    if report["gates"]["G8"].get("evidence", {}).get("previous") == pin:
        return  # Same predecessor bytes, declared version, and bound staged inputs.
    spec = read_spec(envelope / "package.toml")
    tree = envelope / "tree"
    if (tree / "package.json").read_bytes() != package_json(replace(spec, licenses=checks.labels(spec, inventory.hashes))):
        raise ValueError("package.toml and digested package.json disagree")
    with TemporaryDirectory(prefix="unienv-publish-g8-") as tmp:
        work = Path(tmp)
        recipe = catalog.recipe_tree(tree, sidecar, work)
        asset = checks.canonical(recipe, spec.kind, inventory.hashes)
        _bump(sidecar, spec, catalog, snapshot, asset, work)


def _check_parts(sidecars, catalog):
    for sidecar in sidecars:
        for value in sidecar["parts"].values():
            catalog.select(value, allow_yanked_exact=False)


def publish(staging, *, catalog, dry_run=False, create_repo=False, approve=None,
            human_validated=False, approver=None, host_env=(), supervisor=None, recovery=None):
    if human_validated and (not isinstance(approver, str) or not approver.strip()):
        raise ValueError("--human-validated requires --approver with a public name or role")
    if approver is not None and not human_validated:
        raise ValueError("--approver requires --human-validated")
    tier = catalog.tier
    if tier == "nc" and public_only():
        raise LicensePolicyError("public-only policy refuses the NC repo")
    remote = catalog.transports[tier]
    if recovery is not None and (type(recovery) is not PreparedRelease or not isinstance(remote, HuggingFace) or create_repo):
        raise ValueError("Prepared recovery is only for an existing Hub dataset; do not pass --create-repo")
    # Do not inherit staged candidates or an index cached by a prior operation.
    catalog.snapshots, catalog.local = {}, {}
    snapshot = catalog.snapshot(tier)
    index = deepcopy(snapshot.index)
    if recovery is None:
        tag = _release(index, remote.reserved_releases() if snapshot.parent is not None else ())
    else:
        tag = recovery.identity(REPOS[tier], snapshot.parent)
        if any(row["release"] == tag for versions in index["packages"].values() for row in versions.values()):
            raise ValueError("Prepared release is already indexed")
    changes, verified, attestations = {}, {}, {}
    frame_sheets, g7_cells = [], {}
    checkout = None
    runtimes = {}
    if supervisor is not None and (type(supervisor) is not parity.SupervisedRunner or host_env):
        raise ValueError('Pass a stock SupervisedRunner instead of --host-env')
    if supervisor is not None:
        supervisor = supervisor._snapshot()
    for envelope in staged(staging):
        unverified = store.read_json(envelope / SIDECAR)
        checks.package_lane(unverified["id"], tier)
        if unverified["version"] in index["packages"].get(unverified["id"], {}):
            raise ValueError(f"Version is immutable: {unverified['id']}@{unverified['version']}")
        sidecar, report, inventory = _verified(envelope, tier)
        if (sidecar["id"], sidecar["version"]) != (unverified["id"], unverified["version"]):
            raise ValueError("Staged identity changed while planning the release")
        smoke = set(report['backends']) != set(parity.BACKENDS)
        if any('reused_from' in row for row in sidecar['parity'].values()) and smoke not in runtimes:
            checkout = _g7_reuse.checkout()
            runtimes[smoke] = _g7_reuse.Runtime(host_env, supervisor, ovphysx_smoke=smoke)
        _g7_reuse.validate_publish(envelope, report, sidecar, checkout, runtimes.get(smoke))
        if sidecar['parity']:
            g7_cells[sidecar['id']] = {
                b: {'mode': 'reused', **row['reused_from']} if 'reused_from' in row else
                {'mode': {'gave_up': 'disposition', 'not_verified': 'not_verified'}.get(row['status'], 'fresh')}
                for b, row in sidecar['parity'].items()}
        id, version = sidecar["id"], sidecar["version"]
        base = f"packages/{id}/{version}"
        ver = Version.parse(version)
        catalog.add(envelope, deepcopy(sidecar))
        if frame.required(ver):
            if not human_validated:
                raise ValueError(f"{id}@{version} requires --human-validated and --approver")
            attestation = {"human_validated": True, "approver": approver.strip()}
            if sidecar["kind"] not in frame.NO_FRAME:
                digest = report["inputs"][FRAME_SHEET]["sha256"]
                attestation["frame_sheet_confirmed"] = {"sha256": digest}
                frame_sheets.append({"id": id, "version": version, "path": str((envelope / FRAME_SHEET).resolve()), "sha256": digest})
            attestations[id, version] = attestation
        for name in (SIDECAR, *inventory.archives):
            changes[f"{base}/{name}"] = envelope / name
        index["packages"].setdefault(id, {})[version] = {
            "release": tag, "digest": sidecar["digest"], "kind": sidecar["kind"], "licenses": sidecar["licenses"],
            "size": sum(row["size"] for row in sidecar["archives"]), "yanked": None}
        verified[envelope] = sidecar, report, inventory
    # A version verified in a larger staging group cannot be published alone
    # if that would strand a reference. Check the actual release subset again.
    sidecars = [sidecar for sidecar, _, _ in verified.values()]
    _check_parts(sidecars, catalog)
    # Complete the catalog before revalidating raw G7: a recipe can reference
    # another envelope in this release regardless of staging traversal order.
    for envelope, (sidecar, report, inventory) in verified.items():
        _check_bump(envelope, sidecar, report, inventory, catalog, snapshot)
        _check_raw_parity(envelope, sidecar, report, inventory, catalog)
        if sidecar['kind'] not in NO_PHYSICS:
            ovrtx.check(envelope, sidecar, report['inputs'], catalog)
    description = {"repo": REPOS[tier], "release": tag, "parent": snapshot.parent,
                   "paths": [*sorted(changes), "index.json"],
                   "packages": [{**s, **attestations.get((s["id"], s["version"]), {})} for s in sidecars]}
    if frame_sheets:
        description["frame_sheets"] = frame_sheets
    if g7_cells:
        description["g7_cells"] = g7_cells
    if recovery is not None:
        recovery.check_plan(description)
    if dry_run and recovery is None:
        return description
    if not dry_run and (approve is None or not approve(deepcopy(description))):
        raise ValueError("Publish not approved; nothing written")
    # The target is protected by the atomic commit. Refresh peer indexes too
    # before consuming pins which could have been changed during approval.
    catalog.snapshots = {tier: snapshot}
    _check_parts(sidecars, catalog)
    # Keep the pre-approval report as the authority: refreshing it from disk
    # would let an edit replace both an input and the hash that vouches for it.
    if runtimes:
        checkout = _g7_reuse.checkout()
        runtimes = {smoke: _g7_reuse.Runtime(host_env, supervisor, ovphysx_smoke=smoke) for smoke in runtimes}
    for envelope, (sidecar, report, inventory) in verified.items():
        smoke = set(report['backends']) != set(parity.BACKENDS)
        _g7_reuse.validate_publish(envelope, report, sidecar, checkout, runtimes.get(smoke))
        if sidecar['kind'] not in NO_PHYSICS:
            ovrtx.check_inputs(envelope, report['inputs'])
        _check_inputs(envelope, report["inputs"], inventory, layout=report["kind"] == "layout", when="during approval")
        if store.read_json(envelope / REPORT) != report:
            raise ValueError(f"Staged {REPORT} changed during approval")
    with TemporaryDirectory(prefix="unienv-release-") as tmp:
        # Check the copied bytes too, not just the live files before copying.
        import shutil

        work = Path(tmp)
        for relative, source in changes.items():
            dest = work / relative
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, dest)
            _, report, inventory = verified[source.parent]
            if source.name == SIDECAR:
                sidecar = _read_bound_json(dest, report["inputs"][SIDECAR],
                                                f"Sidecar changed during approval: {relative}")
                if attestation := attestations.get((sidecar["id"], sidecar["version"])):
                    # Approval is release metadata, not a mutation of the verified staging tree.
                    write(dest, {**sidecar, **attestation})
                    privacy(dest.parent, [SIDECAR])
            else:
                expected = inventory.archives[source.name]
                if record(dest) != {"size": expected.size, "sha256": expected.sha256}:
                    raise ValueError(f"Archive changed during approval: {relative}")
            changes[relative] = dest
        write(work / "index.json", index)
        changes["index.json"] = work / "index.json"
        if recovery is None:
            remote.commit(snapshot.parent, changes, tag, create=create_repo)
        else:
            remote.finish_prepared(snapshot.parent, changes, tag, recovery, dry_run=dry_run)
    return description


def yank(text, reason, *, catalog, dry_run=False, approve=None):
    ref = parse_ref(text)
    tier = catalog.tier
    if tier == "nc" and public_only():
        raise LicensePolicyError("public-only policy refuses the NC repo")
    if not _exact(ref) or ref.local or (ref.repo is not None and _repo(ref.repo) != REPOS[tier]) or not reason.strip():
        raise ValueError("yank requires an exact version in the target repo and a non-empty reason")
    version = str(Version.parse(ref.spec.removeprefix("=")))
    remote = catalog.transports[tier]
    snapshot = catalog.snapshot(tier)
    index = deepcopy(snapshot.index)
    record = index["packages"].get(ref.id, {}).get(version)
    if record is None or ref.digest not in (None, record["digest"]):
        raise ValueError(f"Version is not published: {text}")
    if record.get("yanked") is not None:
        raise ValueError(f"Version is already yanked: {text}")
    record["yanked"] = {"reason": reason.strip(), "at": _now().isoformat()}
    description = {"repo": REPOS[tier], "paths": ["index.json"], "yank": str(ref), "reason": reason.strip()}
    if dry_run:
        return description
    if approve is None or not approve(deepcopy(description)):
        raise ValueError("Yank not approved; nothing written")
    with TemporaryDirectory(prefix="unienv-yank-") as tmp:
        path = Path(tmp) / "index.json"
        write(path, index)
        remote.commit(snapshot.parent, {"index.json": path})
    return description
