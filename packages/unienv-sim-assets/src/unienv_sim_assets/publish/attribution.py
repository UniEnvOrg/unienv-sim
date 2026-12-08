"""Collect C2 provenance without loading a scene or any simulator."""
from types import SimpleNamespace

from ..resolver import resolve
from ..spec import _path
from ..store import read_json
from .common import write


def _metadata(path):
    if path.is_file():
        data = read_json(path)
        if isinstance(data, list):
            return data
        if "assets_provenance" in data:
            return [{"build_report": data}]
        return [data if "scene" in data or "build_report" in data else {"scene": data}]
    if (path / "meta" / "unienv_episodes.json").is_file():
        return read_json(path / "meta" / "unienv_episodes.json")
    for name in ("build_report.json", "scene.json"):
        if (path / name).is_file():
            return _metadata(path / name)
    from unienv_sim.recording.episode import Episode

    episode = Episode(path)
    try:
        return [episode.metadata]
    finally:
        episode.buffer.close()


def bundle(path, *, out=None, offline=False):
    from unienv_sim.recording.episode import _licence_metadata, _recorded_packages

    docs = _metadata(path)
    records = {}

    def visit(row):
        if ref := row.get("ref"):
            records[ref] = row
        for part in row.get("parts", {}).values():
            visit(part)

    for doc in docs:
        rows = doc.get("build_report", {}).get("assets_provenance")
        if rows is not None:
            for consumer in rows.values():
                for row in consumer.values():
                    visit(row)
        else:
            # Resolve exact refs if a bare scene lacks the C2 build report.
            resolved_rows = {}
            for row in _recorded_packages(doc.get("scene", {})):
                ref = row.get("ref")
                if ref and not row.get("licenses"):
                    package = resolve(ref, offline=offline)
                    row = {**row, "licenses": sorted(package.licenses), "tier": package.tier,
                           "attribution": package.attribution or row.get("attribution", {})}
                resolved_rows[ref or str(len(resolved_rows))] = row
                visit(row)
            if resolved_rows:
                doc["build_report"] = {"assets_provenance": {"scene": resolved_rows}}
    metadata = _licence_metadata(SimpleNamespace(metadata=doc) for doc in docs)
    chunks = ["UniEnv Sim asset licences", "Licences: " + (", ".join(metadata["licenses"]) or "not recorded")]
    if metadata["non_commercial"]:
        chunks.append("NON-COMMERCIAL: one or more assets impose non-commercial terms.")
    for credit in metadata["attribution"]:
        if isinstance(credit, dict):
            if credit.get("text"):
                chunks.append(credit["text"])
            if credit.get("modified"):
                chunks.append("Modified files: " + ", ".join(credit["modified"]))
    seen = set()
    for ref, row in sorted(records.items()):
        paths = (row.get("attribution") or {}).get("notices", [])
        if not paths:
            continue
        package = resolve(ref, offline=offline)
        for relative in paths:
            file = package.path / _path(relative, "notice path")
            if not file.resolve().is_relative_to(package.path.resolve()):
                raise ValueError(f"Notice escapes asset package: {relative}")
            text = file.read_text(encoding="utf-8").strip()
            if text not in seen:
                chunks.append(f"{package.ref} — {relative}\n{text}")
                seen.add(text)
    notice = "\n\n".join(chunks) + "\n"
    if out is not None:
        out.mkdir(parents=True, exist_ok=False)
        (out / "NOTICE").write_text(notice, encoding="utf-8")
        write(out / "licenses.json", {"schema": 1, **metadata, "packages": records})
    return notice
