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
        _hf_repo(spec.url) or _github_repo(spec.url)
        if spec.name in externals:
            raise ValueError(f"Duplicate external {spec.name!r}")
        files = _hashes(_mapping(row, "external").get("files"), f"external.{spec.name}.files")
        externals[spec.name] = spec, ExternalLock(spec.rev, files)
    return externals


@contextmanager
def open_external(spec, path):
    """Read a pinned upstream file without populating a third-party cache."""
    file = (PurePosixPath(spec.path) / path).as_posix()
    if repo := _hf_repo(spec.url):
        from tempfile import TemporaryDirectory
        from huggingface_hub import hf_hub_download

        with TemporaryDirectory(prefix="unienv-asset-external-") as temp:
            local = hf_hub_download(repo, file, repo_type="dataset", revision=spec.rev, local_dir=temp)
            with open(local, "rb") as stream:
                yield stream
        return
    file = quote(file)
    url = f"https://raw.githubusercontent.com/{_github_repo(spec.url)}/{spec.rev}/{file}"
    with urlopen(url, timeout=30) as response:
        yield response


def _hf_repo(url):
    prefix = next((p for p in ("hf://", "https://huggingface.co/datasets/") if url.startswith(p)), None)
    if prefix is None:
        return None
    repo = url.removeprefix(prefix).removeprefix("datasets/")
    if not re.fullmatch(r"[\w.-]+/[\w.-]+", repo, re.ASCII) or {".", ".."}.intersection(repo.split("/")):
        raise ValueError(f"Expected an external HF dataset repository, got {url!r}")
    return repo


def list_external(spec):
    """Bootstrap a lock by enumerating regular files at an exact upstream commit."""
    from .spec import _path

    prefix = "" if spec.path == "." else spec.path + "/"
    if repo := _hf_repo(spec.url):
        from huggingface_hub import HfApi, RepoFile

        rows = ((row.path, isinstance(row, RepoFile)) for row in HfApi().list_repo_tree(
            repo, path_in_repo=prefix.rstrip("/") or None, revision=spec.rev, repo_type="dataset", recursive=True))
    else:
        import json

        url = f"https://api.github.com/repos/{_github_repo(spec.url)}/git/trees/{spec.rev}?recursive=1"
        with urlopen(url, timeout=30) as response:
            tree = json.load(response)
        if tree.get("truncated"):
            raise ValueError(f"Truncated upstream tree for {spec.name}; supply a vetted external lock")
        rows = ((row["path"], row["mode"] in {"100644", "100755"}) for row in tree["tree"] if row["type"] != "tree")
    paths = []
    for name, regular in rows:
        if not name.startswith(prefix):
            continue
        name = _path(name.removeprefix(prefix), "external file")
        if any(_glob(tuple(name.split("/")), pattern.split("/")) for pattern in spec.include):
            if not regular:
                raise ValueError(f"External {spec.name} includes a link or a submodule: {name}")
            paths.append(name)
    if not paths:
        raise ValueError(f"No files in external {spec.name} match its include globs")
    return sorted(paths)
