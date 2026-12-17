"""Advisory capability verification versions; no simulator imports or network calls."""
from importlib.metadata import version

from packaging.specifiers import InvalidSpecifier, SpecifierSet
from packaging.utils import canonicalize_name
from packaging.version import InvalidVersion, Version

from ._metadata import installed_version


def version_report(spec, hosted_versions=None):
    """Read Python distribution metadata where the backend runs, not on its client.

    The existing remote handshake carries ``name==version`` records; ``=absent``
    records and fields omitted by an older host both give no installed version.
    Missing optional packages are not version mismatches.
    """
    if not spec.verified_with:
        return {}

    if hosted_versions is None:
        installed = {name: installed_version(name, source=version) for name in spec.verified_with}
    else:
        host = {}
        for record in hosted_versions:
            name, separator, value = record.partition("==")
            if separator:
                host[canonicalize_name(name)] = value
        installed = {name: host.get(canonicalize_name(name)) for name in spec.verified_with}
    return {spec.name: {"verified_with": dict(spec.verified_with), "installed": installed}}


def satisfies(installed: str, spec: str) -> bool:
    """Match a PEP 440 range or a legacy bare version (including vendor strings)."""
    try:
        requirement = spec if spec.lstrip().startswith(("=", "!", "~", "<", ">")) else f"=={spec}"
        return Version(installed) in SpecifierSet(requirement)
    except (InvalidVersion, InvalidSpecifier):
        return installed == spec


def version_warnings(rows):
    """Human-readable build report advisories; do not disable any capability."""
    return [f"{backend}: {package} verified range {verified}, installed {installed}; "
            f"run the parity rescan per docs/backends/upstream/{backend}.yaml"
            for backend, row in sorted(rows.items())
            for package, verified in sorted(row["verified_with"].items())
            if (installed := row["installed"].get(package)) is not None and not satisfies(installed, verified)]
