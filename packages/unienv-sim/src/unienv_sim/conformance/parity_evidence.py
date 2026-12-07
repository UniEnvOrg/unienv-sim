"""Stable verification identities for the generated parity matrix (no simulator imports)."""

from collections import Counter
from functools import lru_cache
from hashlib import sha256
from pathlib import Path


def _package(root, name):
    path = root / "packages" / name
    if path.is_dir():
        if not (path / "src").is_dir():
            return None
        return path / "src", path / "pyproject.toml"
    return None


@lru_cache(maxsize=24)
def _digest_sources(source, project):
    digest = sha256()
    if project.is_file():
        digest.update(project.read_bytes())
    for path in sorted(source.rglob("*.py")):
        if ".git" in path.parts or "build" in path.parts:
            continue
        digest.update(path.relative_to(source).as_posix().encode())
        digest.update(b"\0" + path.read_bytes() + b"\0")
    return digest.hexdigest()


def checkout_fingerprints(checkout, distributions):
    """Fingerprint core, requested distributions and shared backend adapters.

    Reports remain current when only docs or committed report JSON have changed;
    any change to the source used by a row invalidates that row's verification.
    """
    checkout = Path(checkout).resolve()
    keys = dict.fromkeys(("unienv-sim", "unienv-sim-mujoco", *distributions))
    return {key: _digest_sources(*package) for key in keys if (package := _package(checkout, key))}


def current_report(report, name, distribution, fingerprints):
    """Only a complete, passing kit invocation with matching sources is evidence."""
    if (not report or report.get("schema_version") != 1 or report.get("exit_code") != 0
            or report.get("collection_errors") or report.get("discovery_error")):
        return False
    verification = report.get("verification", {})
    if not verification.get("full_kit") or verification.get("backend_names") != [name]:
        return False
    counts = report.get("counts", {})
    entries = report.get("results", ())
    if (not counts.get("passed") or len(entries) != verification.get("collected")
            or dict(Counter(row.get("outcome") for row in entries)) != counts):
        return False
    if any(row.get("outcome") not in {"passed", "skipped"} for row in entries):
        return False
    if not report.get("backends", {}).get(name, {}).get("enabled"):
        return False
    shared = ("unienv-sim-mujoco",) if name in {"mjwarp", "mjx"} else ()
    expected = {key: fingerprints[key] for key in ("unienv-sim", distribution, *shared) if key in fingerprints}
    actual = verification.get("fingerprints", {})
    return bool(expected) and all(actual.get(key) == value for key, value in expected.items())


def verified_claims(report, name):
    """Tests publish a stable (consumer, feature, category) triple after checking it."""
    return {(item["consumer"], item["feature"], item["category"])
            for result in report["results"] if result.get("backend") == name and result["outcome"] == "passed"
            for item in result.get("parity", ())}


def claim(consumer, feature, category):
    return dict(consumer=consumer, feature=feature, category=category)
