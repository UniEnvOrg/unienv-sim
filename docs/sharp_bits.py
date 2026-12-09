"""Validate route ledgers and insert their measured Sharp bits into backend pages."""
import ast
import json
import re
from collections import defaultdict
from math import isfinite
from pathlib import Path

import yaml

PAGES = {
    "mujoco.md": ("mujoco", "mujoco.gl", "mujoco.filament"),
    "mujoco-warp.md": ("mjwarp", "mjwarp.raytrace"),
    "mjx.md": ("mjx",),
    "genesis.md": ("genesis", "genesis.raster", "genesis.batch", "genesis.nyx"),
    "isaac-lab.md": ("isaaclab", "isaaclab.rtx", "isaaclab-newton", "isaaclab-newton.warp",
                     "isaaclab-newton.ovrtx", "ovphysx", "ovphysx.ovrtx"),
    "blender.md": ("blender.cycles", "blender.eevee"),
}
MARKER = "<!-- generated sharp bits -->"
ENVS = ("1", "64", "1024")
REQUIRED = {"route", "what", "impact", "guidance", "status", "evidence"}
_tables = {}


def _evidence(root, reference):
    name, _, function = reference.partition("::")
    hits = []
    for path in (root / "packages").rglob(name) if name else ():
        if path.is_file() and path.suffix == ".py":
            for node in ast.parse(path.read_text(encoding="utf-8")).body:
                if isinstance(node, ast.FunctionDef) and node.name == function:
                    hits.append(f"{path.relative_to(root).as_posix()}#L{node.lineno}")
    if len(hits) != 1:
        raise ValueError(f"expected exactly one test for {reference!r}, got {hits}")
    return hits[0]


def _measurements(benchmarks, data):
    if not isinstance(benchmarks, dict):
        raise ValueError("benchmarks must map case keys to field lists")
    lines = []
    for case, fields in benchmarks.items():
        if not isinstance(fields, list) or not fields or not all(isinstance(f, str) for f in fields):
            raise ValueError(f"{case}: expected a non-empty list of fields")
        for field in fields:
            values = []
            unit = "bytes" if field == "mutable_model_bytes" else "ms"
            for n in ENVS:
                result = data[case][n]
                value = result[field] if field in {"step_ms", "mutable_model_bytes"} else result["measurements_ms"][field]
                if type(value) not in (int, float) or not isfinite(value) or value < 0:
                    raise ValueError(f"{case}[{n}].{field} must be a nonnegative finite number")
                note = f"{value:.4g} {unit}"
                if (spread := result.get("spread_ms", {}).get(field)) is not None:
                    lo, q1, q3, hi = (spread[k] for k in ("min_ms", "q1_ms", "q3_ms", "max_ms"))
                    if not 0 <= lo <= q1 <= value <= q3 <= hi < float("inf") or spread["samples"] < 2:
                        raise ValueError(f"{case}[{n}].{field}: inconsistent sample spread")
                    note += f" (IQR {q1:.4g}–{q3:.4g}, range {lo:.4g}–{hi:.4g} ms; n={spread['samples']})"
                values.append(note)
            lines.append(f"`{case}` · {field.replace('_', ' ')}: {' / '.join(values)}")
    return lines


def _cell(text):
    return text.replace("|", r"\|").replace("\n", " ")


def _inspection_sections(backend_docs, route):
    """Render scoped observation limitations from the upstream ledger, not the timing registry."""
    path = backend_docs / "upstream" / f"{route}.yaml"
    if not path.is_file():
        return []
    entries = yaml.safe_load(path.read_text(encoding="utf-8"))
    blocks, seen = [], set()
    for row in entries or ():
        checks = row.get("coverage_checks")
        if checks is None:
            continue
        feature = row.get("feature", "")
        if (not isinstance(feature, str) or not re.fullmatch(r"[a-z0-9_.-]+", feature) or feature in seen
                or row.get("rung") != "refused" or not isinstance(checks, list) or not checks
                or not all(isinstance(check, str) and check.strip() for check in checks)
                or not all(isinstance(row.get(k), str) and row[k].strip() for k in ("reason", "fallback"))):
            raise ValueError(f"{path.name}: invalid inspection coverage entry {feature!r}")
        seen.add(feature)
        anchor = f"inspection-{route}-{feature}"
        scoped = ", ".join(f"`{check}`" for check in checks)
        blocks.extend((f"##### `{feature}` {{ #{anchor} }}", f"**Checks affected:** {scoped}.",
                       row["reason"], f"**How to read the result:** {row['fallback']}"))
    return ["#### Inspection coverage", *blocks] if blocks else []


def on_config(config):
    root = Path(__file__).resolve().parents[1]
    backend_docs = root / "docs/backends"
    repository = config.repo_url.rstrip("/")
    data = json.loads((backend_docs / "data/runtime-writes.json").read_text(encoding="utf-8"))["measurements"]
    routes = {route for page in PAGES.values() for route in page}
    rows = defaultdict(list)
    covered = set()
    for path in sorted((backend_docs / "sharp-bits").glob("*.yaml")):
        entries = yaml.safe_load(path.read_text(encoding="utf-8"))
        if not isinstance(entries, list) or not entries:
            raise ValueError(f"{path.name}: expected a non-empty list of Sharp bits")
        for i, row in enumerate(entries, 1):
            try:
                if (not isinstance(row, dict) or set(row) - (REQUIRED | {"benchmarks"})
                        or not all(isinstance(row.get(k), str) and row[k].strip() for k in REQUIRED)):
                    raise ValueError(f"required fields: {', '.join(sorted(REQUIRED))}")
                if row["route"] not in routes or row["status"] not in {"default", "opt-in", "refused"}:
                    raise ValueError("unknown route or status")
                evidence = _evidence(root, row["evidence"])
                cases = row.get("benchmarks", {})
                measured = _measurements(cases, data)
                covered.update(cases)
                impact = "<br>".join([row["impact"], *measured])
                proof = f"[{row['evidence']}]({repository}/blob/main/{evidence})"
                cells = (row["what"], impact, row["guidance"], row["status"], proof)
                rows[row["route"]].append("| " + " | ".join(map(_cell, cells)) + " |")
            except (ValueError, KeyError) as exc:
                raise ValueError(f"{path.name}, Sharp bits entry {i}: {exc}") from exc
    if missing := routes - rows.keys():
        raise ValueError(f"Missing Sharp bits routes: {', '.join(sorted(missing))}")
    if missing := data.keys() - covered:
        raise ValueError(f"Unreferenced runtime-write measurements: {', '.join(sorted(missing))}")
    for page, page_routes in PAGES.items():
        if (backend_docs / page).read_text(encoding="utf-8").count(MARKER) != 1:
            raise ValueError(f"{page}: expected one Sharp bits marker")
        blocks = ["## Sharp bits", "Measurements are in order of 1 / 64 / 1024 environments, "
                  "on the [audit hardware](data/runtime-writes.json). Timings include completion of device work."]
        for route in page_routes:
            blocks.extend((f"### `{route}`", "\n".join(("| What | Impact | What to do | Status | Evidence |",
                           "| --- | --- | --- | --- | --- |", *rows[route]))))
            blocks.extend(_inspection_sections(backend_docs, route))
        _tables[f"backends/{page}"] = "\n\n".join(blocks)
    return config


def on_page_markdown(markdown, page, **_):
    if table := _tables.get(page.file.src_uri):
        return markdown.replace(MARKER, table)
    return markdown
