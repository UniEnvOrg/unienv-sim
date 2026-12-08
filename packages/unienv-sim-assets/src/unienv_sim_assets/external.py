"""Materialize only locked external files, at their immutable upstream revision."""
from contextlib import contextmanager
from pathlib import PurePosixPath
import re
from urllib.parse import quote
from urllib.request import urlopen

from .licenses import _glob
from .spec import ExternalLock, _external, _hashes, _mapping


def _github_repo(url):
    repo = url.removeprefix("github:") if url.startswith("github:") else url.removeprefix("https://github.com/")
    if repo == url or not re.fullmatch(r"[\w.-]+/[\w.-]+", repo, re.ASCII) or {".", ".."}.intersection(repo.split("/")):
        raise ValueError(f"Expected an external GitHub repository, got {url!r}")
    return repo


def external_files(spec, locked):
    """Yield (upstream-relative path, package-relative path, expected hash)."""
    for path, digest in locked.files.items():
        if not any(_glob(tuple(path.split("/")), pattern.split("/")) for pattern in spec.include):
            raise ValueError(f"External {spec.name!r} file {path!r} does not match its include globs")
        yield path, (PurePosixPath(spec.mount) / path).as_posix(), digest


def parse_externals(rows):
    if not isinstance(rows, list):
        raise ValueError("Sidecar external must be a list of declarations with locked files")
    externals = {}
    for row in rows:
        spec = _external(row)
        _github_repo(spec.url)
        if spec.name in externals:
            raise ValueError(f"Duplicate external {spec.name!r}")
        files = _hashes(_mapping(row, "external").get("files"), f"external.{spec.name}.files")
        externals[spec.name] = spec, ExternalLock(spec.rev, files)
    return externals


@contextmanager
def open_external(spec, path):
    """Read a pinned GitHub file without populating any third-party cache."""
    file = quote((PurePosixPath(spec.path) / path).as_posix())
    url = f"https://raw.githubusercontent.com/{_github_repo(spec.url)}/{spec.rev}/{file}"
    with urlopen(url, timeout=30) as response:
        yield response
