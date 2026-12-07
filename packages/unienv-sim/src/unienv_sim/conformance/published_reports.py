"""Select published evidence by payload scope, independent of filenames."""
import json


def load_published_reports(directory):
    """Read only published suites and pairing snapshots, not focused probes."""
    suites, drift, paired = {}, [], []
    pairing_snapshot = None
    for path in directory.glob("*.json"):
        report = json.loads(path.read_text(encoding="utf-8"))
        kind = report.get("kind")
        if kind == "nightly-pairings":
            if pairing_snapshot is not None:
                raise ValueError(f"Duplicate pairing snapshots: {pairing_snapshot} and {path.name}")
            pairing_snapshot = path.name
            paired = [row for row in report["pairs"] if row["status"] == "passed"]
        elif kind == "conformance-suite":
            backend = report["backend"]
            if backend in suites:
                raise ValueError(f"Duplicate suites for {backend}: {suites[backend]['file']} and {path.name}")
            suites[backend] = dict(report, file=path.name)
            drift.extend(dict(row, file=path.name) for row in report.get("drift", ())
                         if row["candidate"] == backend)
    return suites, sorted(drift, key=lambda row: (row["anchor"], row["candidate"], row["scene"])), paired
