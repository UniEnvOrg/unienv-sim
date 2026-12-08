"""Adapter for the core asset parity CLI's JSON report, and the G7 policy."""
import subprocess
import sys

from dataclasses import fields, replace
from pathlib import PurePosixPath

from ..bump import _B7, _content, _dynamics_changes
from ..external import external_files
from ..store import read_json
from .checks import scrub

BACKENDS = tuple(_B7)
PASS = {"passed", "passed_with_approximation", "passed_with_documented_gaps"}


def run(tree, output, *, backends=(), host_env=()):
    command = [sys.executable, "-m", "unienv_sim", "assets", "parity", str(tree),
               "--out", str(output), "--workers", "1"]
    if backends:
        command.extend(("--backends", ",".join(backends)))
        for value in host_env:
            command.extend(("--host-env", value))
    result = subprocess.run(command, check=False)
    # The runner exits nonzero for individual failed rows. The report, not
    # its aggregate return code, tells us whether those rows are admissible.
    if not output.is_file():
        raise ValueError(f"Core parity emitted no report (exit {result.returncode})")
    return read_json(output)


def _sanitize(value):
    if isinstance(value, str):
        return scrub(value)
    if isinstance(value, list):
        return [_sanitize(item) for item in value]
    if isinstance(value, dict):
        return {key: _sanitize(item) for key, item in value.items()}
    return value


def _described(value):
    return isinstance(value, str) and bool(value.strip())


def _give_up(value):
    if not isinstance(value, dict):
        return False
    reason, attempts = value.get("reason"), value.get("attempts")
    return (isinstance(reason, dict) and reason.get("kind") in {"upstream", "unknown"}
            and _described(reason.get("detail"))
            and (reason["kind"] != "upstream" or _described(reason.get("reference")))
            and isinstance(attempts, list) and bool(attempts)
            and all(isinstance(attempt, dict) and {"remedy", "variant", "params", "result", "evidence"} <= attempt.keys()
                    and _described(attempt["remedy"]) and _described(attempt["result"]) and bool(attempt["evidence"])
                    for attempt in attempts))


def _variant_findings(spec, asset, locked):
    from unienv_sim.assets._resources import replace_ir
    from unienv_sim.assets.asset import _read

    def without_collisions(ir):
        return replace_ir(ir, links=tuple(replace(link, collisions=()) for link in ir.links))

    def contact_policy_changed(a, b):
        for before, after in zip(a.links, b.links):
            known = {g.name: (g.contact, g.groups) for g in before.collisions}
            choices = tuple(known.values())
            if any((g.contact, g.groups) != known[g.name] if g.name in known
                   else (g.contact, g.groups) not in choices for g in after.collisions):
                return True
        return False

    findings, errors = {}, []
    authored = {key for key, source in spec.sources.items()
                if key != "*" and not key.endswith(":render") and "." not in key
                and isinstance(source, dict) and source.get("strict") is False}
    for key in sorted(authored - spec.variants.keys()):
        errors.append(f"Physics variant {key!r} has no provenance")
    if asset is None:
        return findings, errors
    for key, provenance in spec.variants.items():
        source = asset.manifest.sources[key]
        if not hasattr(source, "is_file"):
            errors.append(f"Variant {key!r} must name one physics source file")
            continue
        ir = _read(source, cached=True).ir
        a, b = asset.ir, ir
        a_nc, b_nc = without_collisions(a), without_collisions(b)
        different = _content(a_nc, physics=True) != _content(b_nc, physics=True)
        if "generated" in provenance and (different or contact_policy_changed(a, b)):
            errors.append(f"Generated variant {key!r} changes visuals, inertials, or other non-geometry data")
        if "found" in provenance:
            found = provenance["found"]
            relative = PurePosixPath(source.relative_to(asset.manifest.path.parent).as_posix())
            if not any(item.url == found["url"] and item.rev == found["rev"]
                       and relative.is_relative_to(item.mount)
                       and (PurePosixPath(item.path) / relative.relative_to(item.mount)).as_posix() == found["path"]
                       and any(dest == relative.as_posix() for _, dest, _ in external_files(item, lock))
                       for item, lock in locked.values()):
                errors.append(f"Found variant {key!r} does not identify a pinned external source")
            dynamics = [detail for _, detail in _dynamics_changes(a, b, 0)]
            diffs = [f"{field.name} differs from the canonical IR" for field in fields(a_nc)
                     if field.compare and field.name != "provenance" and getattr(a_nc, field.name) != getattr(b_nc, field.name)]
            if different and not diffs:
                diffs.append("Non-collision resource bytes differ from canonical")
            findings[key] = {"differences": [*diffs, *dynamics], "dynamics_changed": bool(dynamics)}
    return findings, errors


def evaluate(payload, spec, asset, physics_class, *, selected=BACKENDS, locked=None):
    """Normalize the stable report fields, and refuse unsupported assertions."""
    variants, errors = _variant_findings(spec, asset, locked or {})
    reports = {}
    for report in payload.get("reports", []):
        name = report["backend"]
        if name not in selected or name in reports:
            errors.append(f"Unexpected or repeated backend row {name}")
        reports[name] = report
    triage = spec.parity.get("triage", {})
    rows, exercised = {}, set()
    differences = {k: list(v.problems) for k, v in asset.consistency.items()
                   if isinstance(spec.sources.get(k), dict) and spec.sources[k].get("strict") is False and v.problems} if asset else {}
    for backend in BACKENDS:
        report = reports.get(backend, {})
        evidence = report.get("evidence") if isinstance(report.get("evidence"), dict) else {}
        selections = evidence.get("asset_selection") or {}
        physics = selections.get(f"{backend}:physics") or selections.get("physics")
        if not physics:
            physics = next((row for consumer, row in selections.items() if consumer.endswith(":physics")), {})
        key = report.get("variant") or physics.get("source_key")
        if key is None:
            # Older reports have no selection for a failed native build. Do
            # not claim a variant was exercised based on its manifest alone.
            key = "*" if report.get("status") in PASS and set(spec.sources) == {"*"} else None
        raw_status = report.get("status", "not_run")
        items = report.get("items", [])
        causes = {item.get("cause") for item in items if item.get("status") in {"failed", "unavailable"}}
        cause = report.get("cause") or (next(iter(causes)) if len(causes) == 1 else None)
        authored = triage.get(backend, {})
        give_up = report.get("give_up") or authored.get("give_up")
        status = raw_status
        if key in spec.variants and raw_status in PASS:
            exercised.add(key)
        if key not in (None, "*") and key in spec.sources and key not in spec.variants:
            if isinstance(spec.sources[key], dict) and spec.sources[key].get("strict") is False:
                errors.append(f"{backend}: selected variant {key!r} has no provenance")
        elif key not in (None, "*") and key not in spec.sources and spec.composition is None:
            errors.append(f"{backend}: reported unknown variant {key!r}")
        if spec.variants and raw_status in PASS and key is None:
            errors.append(f"{backend}: loaded report did not identify its physics source")
        evidence = {**evidence, **({"items": items} if items else {})}
        if "realization" in report:
            evidence["realization"] = report["realization"]
        if report.get("evidence") and not isinstance(report["evidence"], dict):
            evidence["reported"] = report["evidence"]
        if key in variants and variants[key]["differences"]:
            evidence["variant_differences"] = variants[key]["differences"]
            if raw_status in PASS and variants[key]["dynamics_changed"]:
                status = "passed_with_approximation"
        if differences:
            evidence["strict_false_differences"] = differences
            if key in differences and status == "passed":
                status = "passed_with_approximation"
        admissible = False
        if status in PASS:
            admissible = status != "passed_with_approximation" or bool(evidence)
        elif status != "not_run" and (status == "gave_up" or authored.get("status") == "gave_up"):
            status, admissible = "gave_up", _give_up(give_up)
        elif status in {"failed", "refused"}:
            if cause not in {"asset_defect", "resource_budget", "worker_timeout"} and not causes & {
                    "asset_defect", "resource_budget", "worker_timeout"}:
                cause = authored.get("cause", cause)
                reference = report.get("reference") or authored.get("reference") or evidence.get("reference")
                if reference:
                    evidence["reference"] = reference
                tracking = report.get("tracking") or authored.get("tracking")
                admissible = (cause == "upstream" and _described(reference)) or (cause == "adapter_refusal" and _described(tracking))
        rows[backend] = _sanitize({"status": status, "rung": report.get("rung") or "loaded", "variant": key,
                                   "cause": cause or (None if status in PASS else "unexplained"), "evidence": evidence,
                                   "tracking": report.get("tracking") or authored.get("tracking"), "give_up": give_up,
                                   "admissible": admissible})
        if physics_class == "rigid" and not admissible:
            errors.append(f"{backend}: {status} ({rows[backend]['cause']}) is not admissible")
    if not any(row["status"] in PASS and row["admissible"] for row in rows.values()):
        errors.append("No backend passed loaded parity")
    if selected == BACKENDS:
        for key in spec.variants.keys() - exercised:
            errors.append(f"Variant {key!r} did not pass loaded parity")
    return rows, errors
