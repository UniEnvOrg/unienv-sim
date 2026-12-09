"""Publish a verified release or mark an immutable version yanked."""
from copy import deepcopy
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

from .. import store
from ..layout import LAYOUT_METADATA, check_layout_documents, check_layout_payload, check_layout_sidecar
from ..licenses import LicensePolicyError
from ..ref import Version, parse_ref
from ..resolver import _exact, _repo
from .checks import privacy, version_transition
from ..spec import read_spec
from . import frame, parity
from .common import FRAME_SHEET, LOADED_REPORT, LOCK, NO_PHYSICS, REPORT, REPOS, SIDECAR, VERIFY_REPORT_SCHEMA, public_only, staged, write
from .pack import record
from .verify import GATES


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


def _check_dispositions(envelope, sidecar, inputs):
    admitted = {backend: row for backend, row in sidecar["parity"].items() if row.get("status") == "gave_up"}
    if not admitted and LOADED_REPORT not in inputs:
        return
    if LOADED_REPORT not in inputs:
        raise ValueError("Missing bound raw gave_up evidence; rerun verify")
    payload = _read_bound_json(envelope / LOADED_REPORT, inputs[LOADED_REPORT], "Raw gave_up report changed")
    raw_rows = payload["reports"]
    if {row["backend"] for row in raw_rows if row.get("status") == "gave_up"} != admitted.keys():
        raise ValueError("Raw and normalized gave_up backends disagree")
    package = {key: sidecar[key] for key in ("id", "version", "digest")}
    triage = read_spec(envelope / "package.toml").parity.get("triage", {})
    for backend, normalized in admitted.items():
        matching = [row for row in raw_rows if row["backend"] == backend]
        if len(matching) != 1:
            raise ValueError(f"Repeated gave_up backend in raw parity: {backend}")
        raw, = matching
        give_up = parity.validate_disposition(raw, package, authored=triage.get(backend))
        if (normalized.get("admissible") is not True or normalized.get("variant") is not None
                or normalized.get("rung") != "loaded" or normalized.get("evidence", {}).get("package") != package
                or normalized.get("give_up") != parity._sanitize(give_up)
                or normalized.get("cause") != parity._sanitize(raw.get("cause") or "unexplained")):
            raise ValueError(f"Raw and normalized gave_up evidence disagree: {backend}")
    if not any(row.get("status") in parity.PASS and row.get("admissible") is True for row in sidecar["parity"].values()):
        raise ValueError("A gave_up row cannot replace all loaded passes")


def _verified(envelope, tier, parent):
    report = store.read_json(envelope / REPORT)
    if type(report.get("schema")) is not int or report["schema"] != VERIFY_REPORT_SCHEMA:
        raise ValueError("Unsupported verify report schema; rerun verify before publishing")
    sidecar = _read_bound_json(envelope / SIDECAR, report["inputs"][SIDECAR],
                                    f"Staged {SIDECAR} changed since verification")
    if {"human_validated", "approver", "frame_sheet_confirmed"} & sidecar.keys():
        raise ValueError("Human-validation metadata is recorded at publish, not in staging")
    if report["index_parent"] != parent:
        raise ValueError("Index race: verify again against the current repository snapshot")
    for key in ("id", "version", "tier", "digest", "parity", "licenses", "file_licenses", "parts", "kind", "physics_class"):
        if report[key] != sidecar[key]:
            raise ValueError(f"Verification is not bound to the staged {key}")
    if any(report.get(key) != sidecar.get(key) for key in ("frame", "frame_check")):
        raise ValueError("Verification is not bound to the staged frame evidence")
    if sidecar["tier"] != tier or report["repo"] != tier or (tier == "nc" and public_only()):
        raise LicensePolicyError(f"Cannot publish staged tier {sidecar['tier']} to {tier}")
    if report.get("gates", {}).get("G7", {}).get("status") == "deferred":
        raise ValueError("G7 is deferred; publish requires verify --backends all")
    ver = Version.parse(sidecar["version"])
    frame_status = "skipped" if sidecar["kind"] in frame.NO_FRAME else "passed" if frame.required(ver) else "reported"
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
    if sidecar["kind"] not in NO_PHYSICS and (set(report["backends"]) != set(parity.BACKENDS) or set(sidecar["parity"]) != set(parity.BACKENDS)):
        raise ValueError("Publish requires verify --backends all")
    inventory = store.Inventory.read(sidecar)
    layout = sidecar["kind"] == "layout"
    _check_inputs(envelope, report["inputs"], inventory, layout=layout)
    _check_dispositions(envelope, sidecar, report["inputs"])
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


def publish(staging, *, catalog, dry_run=False, create_repo=False, approve=None,
            human_validated=False, approver=None):
    if human_validated and (not isinstance(approver, str) or not approver.strip()):
        raise ValueError("--human-validated requires --approver with a public name or role")
    if approver is not None and not human_validated:
        raise ValueError("--approver requires --human-validated")
    tier = catalog.tier
    if tier == "nc" and public_only():
        raise LicensePolicyError("public-only policy refuses the NC repo")
    remote = catalog.transports[tier]
    snapshot = catalog.snapshot(tier)
    index = deepcopy(snapshot.index)
    tag = _release(index, remote.reserved_releases() if snapshot.parent is not None else ())
    changes, verified, attestations = {}, {}, {}
    frame_sheets = []
    for envelope in staged(staging):
        unverified = store.read_json(envelope / SIDECAR)
        if unverified["version"] in index["packages"].get(unverified["id"], {}):
            raise ValueError(f"Version is immutable: {unverified['id']}@{unverified['version']}")
        sidecar, report, inventory = _verified(envelope, tier, snapshot.parent)
        id, version = sidecar["id"], sidecar["version"]
        base = f"packages/{id}/{version}"
        ver = Version.parse(version)
        version_transition(snapshot.index["packages"].get(id, {}), ver)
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
    for sidecar in sidecars:
        for value in sidecar["parts"].values():
            catalog.select(value)
    description = {"repo": REPOS[tier], "release": tag, "parent": snapshot.parent,
                   "paths": [*sorted(changes), "index.json"],
                   "packages": [{**s, **attestations.get((s["id"], s["version"]), {})} for s in sidecars]}
    if frame_sheets:
        description["frame_sheets"] = frame_sheets
    if dry_run:
        return description
    if approve is None or not approve(deepcopy(description)):
        raise ValueError("Publish not approved; nothing written")
    # Keep the pre-approval report as the authority: refreshing it from disk
    # would let an edit replace both an input and the hash that vouches for it.
    for envelope, (_, report, inventory) in verified.items():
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
        remote.commit(snapshot.parent, changes, tag, create=create_repo)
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
