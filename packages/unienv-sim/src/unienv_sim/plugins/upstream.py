"""Advisory capability verification versions; no simulator imports or network calls."""
from importlib.metadata import PackageNotFoundError, version

from packaging.utils import canonicalize_name
from packaging.version import InvalidVersion, Version


def version_report(spec, hosted_versions=None):
    """Read Python distribution metadata where the backend runs, not on its client.

    The existing remote handshake carries ``name==version`` records; ``=absent``
    records and fields omitted by an older host both give no installed version.
    Missing optional packages are not version mismatches.
    """
    if not spec.verified_with:
        return {}

    def local(name):
        try:
            return version(name)
        except PackageNotFoundError:
            return None

    if hosted_versions is None:
        installed = {name: local(name) for name in spec.verified_with}
    else:
        host = {}
        for record in hosted_versions:
            name, separator, value = record.partition("==")
            if separator:
                host[canonicalize_name(name)] = value
        installed = {name: host.get(canonicalize_name(name)) for name in spec.verified_with}
    return {spec.name: {"verified_with": dict(spec.verified_with), "installed": installed}}


def _same_version(left, right):
    try:
        return Version(left) == Version(right)
    except InvalidVersion:
        return left == right


def version_warnings(rows):
    """Human-readable build report advisories; do not disable any capability."""
    return [f"{backend}: capabilities verified with {package} {verified}, installed {installed}; "
            f"run the parity rescan per docs/backends/upstream/{backend}.yaml"
            for backend, row in sorted(rows.items())
            for package, verified in sorted(row["verified_with"].items())
            if (installed := row["installed"].get(package)) is not None and not _same_version(installed, verified)]
