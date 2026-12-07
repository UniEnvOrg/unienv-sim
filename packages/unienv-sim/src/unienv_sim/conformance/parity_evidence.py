"""Stable verification identities for the generated parity matrix (no simulator imports)."""

from collections import Counter
from hashlib import sha256
from pathlib import Path


from packaging.requirements import Requirement

try:
    import tomllib
except ModuleNotFoundError:  # Python 3.10
    import tomli as tomllib


def checkout_dependencies(checkout, distributions):
    """Return declared intra-checkout dependencies, including transitive ones."""
    packages = Path(checkout).resolve() / "packages"
    roots = set(distributions)
    seen = roots.copy()
    pending = list(roots)
    while pending:
        name = pending.pop()
        manifest = packages / name / "pyproject.toml"
        if not manifest.is_file():
            continue
        project = tomllib.loads(manifest.read_text(encoding="utf-8"))["project"]
        for dep in map(Requirement, project.get("dependencies", ())):
            if dep.name not in seen and (packages / dep.name).is_dir():
                pending.append(dep.name)
                seen.add(dep.name)
    return sorted(seen - roots)


def _package(root, name):
    path = root / "packages" / name
    if path.is_dir():
        if not (path / "src").is_dir():
            return None
        return path / "src", path / "pyproject.toml"
    return None


def _digest_sources(source, project):
    digest = sha256()
    if project.is_file():
        digest.update(project.read_bytes())
    for path in sorted(source.rglob("*")):
        if (not path.is_file() or path.suffix not in {".py", ".json", ".npz", ".urdf", ".xml", ".usd", ".glb", ".toml"}
                or any(part.startswith(".") or part == "build" or part.endswith(".egg-info")
                       for part in path.relative_to(source).parts)):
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
    roots = tuple(dict.fromkeys(("unienv-sim", *distributions)))
    keys = (*roots, *checkout_dependencies(checkout, roots))
    return {key: _digest_sources(*package) for key in keys if (package := _package(checkout, key))}


def complete_report(report, name):
    """A successful, single-backend full kit run with meaningful backend coverage."""
    if (not report or report.get("schema_version") != 1 or report.get("exit_code") != 0
            or report.get("collection_errors") or report.get("discovery_error")):
        return False
    verification = report.get("verification", {})
    if not verification.get("full_kit") or verification.get("backend_names") != [name]:
        return False
    counts = report.get("counts", {})
    entries = report.get("results", ())
    # Require meaningful backend coverage, not just generic helpers passing
    # beside an unavailable backend. Never infer a rung merely from this count.
    backend_passes = [row for row in entries if row.get("backend") == name and row.get("outcome") == "passed"]
    if (len(backend_passes) < 2 or len(entries) != verification.get("collected")
            or dict(Counter(row.get("outcome") for row in entries)) != counts):
        return False
    if any(row.get("outcome") not in {"passed", "skipped"} for row in entries):
        return False
    return bool(report.get("backends", {}).get(name, {}).get("enabled"))


def current_report(report, name, distribution, fingerprints, *, dependencies=()):
    """Only a complete report with matching sources verifies the current checkout."""
    if not complete_report(report, name):
        return False
    expected = {key: fingerprints[key] for key in ("unienv-sim", distribution, *dependencies) if key in fingerprints}
    actual = report["verification"].get("fingerprints", {})
    return bool(expected) and all(actual.get(key) == value for key, value in expected.items())


def verified_claims(report, name):
    """Tests publish a stable (consumer, feature, category) triple after checking it."""
    return {(item["consumer"], item["feature"], item["category"])
            for result in report["results"] if result.get("backend") == name and result["outcome"] == "passed"
            for item in result.get("parity", ())}


def claim(consumer, feature, category):
    return dict(consumer=consumer, feature=feature, category=category)
