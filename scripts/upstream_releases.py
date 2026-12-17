#!/usr/bin/env python3
"""Advisory upstream release check for the nightly; never imports a simulator.

The nightly supplies ``{backend: BackendSpec.verified_with}``. Returned lines
are suitable for Markdown bullets; they do not affect conformance or drift gates.
Run this file directly to check the registered specs in an installed environment.
"""
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import re
import subprocess
from urllib.parse import quote
from urllib.request import Request, urlopen

from packaging.specifiers import InvalidSpecifier, SpecifierSet
from packaging.utils import canonicalize_name
from packaging.version import InvalidVersion, Version

# Only for tracked distributions released from a pinned Git source instead of
# PyPI: canonical distribution -> (official repository URL, tag glob). The glob
# should select that package's tags (e.g. "v*"). Today all tracked simulators
# and drivers have package releases; the shared PyRoki controller is not one.
GIT_SOURCES = {}

BACKEND_DOCS = Path(__file__).resolve().parents[1] / "docs/backends"
DIRECT_PACKAGES = frozenset({
    "genesis-world", "mujoco", "mujoco-mjx", "mujoco-warp", "newton", "isaaclab", "isaacsim", "ovphysx",
    "gs-madrona", "ovrtx", "bpy",
})
# These ledgers are YAML lists of mappings, with inline or indented field values.
# Only read reason/evidence (not, e.g., checked_with), without making PyYAML a
# runtime dependency of the nightly's CPU interpreter.
_EVIDENCE = re.compile(r"^  (?:reason|evidence):([^\n]*(?:\n {3,}[^\n]+)*)", re.MULTILINE)
_PACKAGE = re.compile(r"[a-zA-Z0-9]+(?:[._-]+[a-zA-Z0-9]+)*")


def _evidence_packages(backend, docs):
    names = set()
    for section in ("upstream", "sharp-bits"):
        path = docs / section / f"{backend}.yaml"
        try:
            text = path.read_text(encoding="utf-8")
        except FileNotFoundError:
            continue  # A backend need not have a ledger, including sharp-bits.
        for evidence in _EVIDENCE.findall(text):
            names.update(map(canonicalize_name, _PACKAGE.findall(evidence)))
    return names


def _stable_versions(names):
    for name in names:
        try:
            candidate = Version(name)
        except InvalidVersion:
            continue
        if not (candidate.is_prerelease or candidate.is_devrelease):
            yield candidate


def _latest_pypi(package, timeout):
    url = f"https://pypi.org/pypi/{quote(package, safe='')}/json"
    request = Request(url, headers={"User-Agent": "unienv-sim-upstream-check/1", "Accept": "application/json"})
    with urlopen(request, timeout=timeout) as response:
        data = json.load(response)
    # Use the complete release list: the latest published upload may be a
    # pre-release or yanked. No install, dependency resolution or note parsing.
    versions = [name for name, files in data["releases"].items()
                if files and any(not file.get("yanked", False) for file in files)]
    return max(_stable_versions(versions), default=None)


def _latest_git(repository, pattern, timeout):
    refs = subprocess.check_output(["git", "ls-remote", "--tags", "--refs", "--", repository, pattern],
                                   timeout=timeout, text=True, stderr=subprocess.PIPE)
    tags = [line.partition("\trefs/tags/")[2] for line in refs.splitlines()]
    return max(_stable_versions(tags), default=None)


def _above_range(latest, verified):
    """An older release or a hole in the range does not move its ceiling."""
    try:
        return latest > Version(verified)
    except InvalidVersion:
        pass
    for bound in SpecifierSet(verified):
        if bound.operator in ("<", "<=") and latest not in bound:
            return True
        if bound.operator in ("==", "===", "~=") and latest not in bound:
            if latest > Version(bound.version.removesuffix(".*")):
                return True
    return False


def release_check_lines(verified_by_backend, *, timeout=6, git_sources=None, docs=BACKEND_DOCS):
    """Report updates; advise rescans only for direct or evidence-linked packages.

    Package lookups are deduplicated across backends and bounded by a per-source
    timeout. ``git_sources`` optionally overrides ``GIT_SOURCES``. Offline or
    registry errors are reported, not mistaken for “no updates”. A new major
    version is an invitation to inspect release notes, not to relax constraints.
    """
    sources = GIT_SOURCES if git_sources is None else git_sources
    packages = sorted({canonicalize_name(pkg) for versions in verified_by_backend.values() for pkg in versions})

    def lookup(package):
        source = sources.get(package)
        try:
            latest = _latest_git(*source, timeout) if source else _latest_pypi(package, timeout)
            return latest, None if latest is not None else "no stable release found"
        except (OSError, ValueError, TypeError, KeyError, subprocess.SubprocessError) as exc:
            return None, f"{type(exc).__name__}: {exc}".splitlines()[0]

    with ThreadPoolExecutor(max_workers=8) as pool:
        releases = dict(zip(packages, pool.map(lookup, packages)))
    lines = [f"{package}: upstream release check unavailable ({error})"
             for package, (_, error) in releases.items() if error]
    for backend, versions in sorted(verified_by_backend.items()):
        rescan = DIRECT_PACKAGES | _evidence_packages(backend, docs)
        for package, verified in sorted(versions.items()):
            name = canonicalize_name(package)
            latest, _ = releases[name]
            try:
                newer = latest is not None and _above_range(latest, verified)
            except (InvalidVersion, InvalidSpecifier):
                lines.append(f"{backend}: {package} verification version {verified!r} is not a release version")
                continue
            if newer:
                line = f"{backend}: {package} {verified} → {latest}"
                if name in rescan:
                    line += f"; new release → rescan docs/backends/upstream/{backend}.yaml"
                lines.append(line)
    return lines


def main():
    from unienv_sim.plugins import backends

    verified = {name: status.spec.verified_with for name, status in backends().items() if status.enabled}
    lines = release_check_lines(verified)
    print("\n".join(lines) if lines else "No newer stable upstream releases found.")


if __name__ == "__main__":
    main()
