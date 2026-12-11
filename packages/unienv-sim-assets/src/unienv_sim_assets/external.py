"""Materialize only locked external files, at their immutable upstream revision."""
from contextlib import contextmanager
from functools import lru_cache
from pathlib import PurePosixPath
import re
from urllib.parse import quote, urlsplit
from urllib.request import HTTPRedirectHandler, build_opener, urlopen

from .licenses import _glob
from .spec import ExternalLock, _external, _hashes, _mapping


def _github_repo(url):
    repo = url.removeprefix("github:") if url.startswith("github:") else url.removeprefix("https://github.com/")
    if repo == url or not re.fullmatch(r"[\w.-]+/[\w.-]+", repo, re.ASCII) or {".", ".."}.intersection(repo.split("/")):
        raise ValueError(f"Expected an external GitHub repository, got {url!r}")
    return repo


def external_files(spec, locked):
    """Yield (upstream-relative path, package-relative path, expected hash)."""
    if spec.rev != locked.rev or spec.sha256 is not None and locked.files != {spec.path: spec.sha256}:
        raise ValueError(f"External {spec.name!r} does not match its declared pin")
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
        if spec.sha256 is None:
            _hf_repo(spec.url) or _github_repo(spec.url)
        if spec.name in externals:
            raise ValueError(f"Duplicate external {spec.name!r}")
        files = _hashes(_mapping(row, "external").get("files"), f"external.{spec.name}.files")
        externals[spec.name] = spec, ExternalLock(spec.rev, files)
    return externals


@contextmanager
def open_external(spec, path):
    """Read a pinned upstream file without populating a third-party cache."""
    if spec.sha256 is not None:
        if path != spec.path:
            raise ValueError(f"Unexpected file name for URL external {spec.name!r}")
        _public_https(spec.url)
        with build_opener(_PublicRedirects()).open(spec.url, timeout=30) as response:
            yield response
        return
    file = (PurePosixPath(spec.path) / path).as_posix()
    if target := _hf_repo(spec.url):
        from tempfile import TemporaryDirectory
        from huggingface_hub import hf_hub_download

        with TemporaryDirectory(prefix="unienv-asset-external-") as temp:
            repo_type, repo = target
            local = hf_hub_download(repo, file, repo_type=repo_type, revision=spec.rev, local_dir=temp,
                                    token=_hf_transfer_token(repo_type, repo, spec.rev))
            with open(local, "rb") as stream:
                yield stream
        return
    file = quote(file)
    url = f"https://raw.githubusercontent.com/{_github_repo(spec.url)}/{spec.rev}/{file}"
    with urlopen(url, timeout=30) as response:
        yield response


@lru_cache(maxsize=128)
def _require_public_hf_revision(repo_type, repo, revision):
    from huggingface_hub import HfApi

    # Authorization for the transfer must not turn a private or gated input
    # into a purportedly public dependency. HF access is repository-wide at a
    # commit; check the exact pinned revision anonymously, not the default ref.
    info = HfApi().repo_info(repo, revision=revision, repo_type=repo_type, token=False)
    if info.sha != revision or info.private is not False or info.gated is not False:
        raise ValueError(f"External Hub revision must be public and ungated: {repo_type}/{repo}@{revision}")


def _hf_transfer_token(repo_type, repo, revision):
    from huggingface_hub import get_token

    token = get_token()
    if not token:
        return False  # The transfer itself proves anonymous access.
    _require_public_hf_revision(repo_type, repo, revision)
    return token


def _public_https(url):
    from ipaddress import ip_address
    from socket import SOCK_STREAM, getaddrinfo

    parsed = urlsplit(url)
    if (parsed.scheme != "https" or not parsed.hostname or parsed.port not in (None, 443)
            or parsed.username is not None):
        raise ValueError("External download requires a public HTTPS endpoint")
    addresses = getaddrinfo(parsed.hostname, 443, type=SOCK_STREAM)
    if not addresses or any(not ip_address(row[4][0]).is_global for row in addresses):
        raise ValueError("External download resolved to a non-public address")


class _PublicRedirects(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        _public_https(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _hf_repo(url):
    # Preserve the original hf://ORG/NAME dataset spelling. Models are explicit.
    for prefix, kind in (("hf://datasets/", "dataset"), ("hf://models/", "model"),
                         ("https://huggingface.co/datasets/", "dataset"), ("https://huggingface.co/models/", "model"),
                         ("hf://", "dataset"), ("https://huggingface.co/", "model")):
        if url.startswith(prefix):
            repo = url.removeprefix(prefix)
            if not re.fullmatch(r"[\w.-]+/[\w.-]+", repo, re.ASCII) or {".", ".."}.intersection(repo.split("/")):
                raise ValueError(f"Expected an external HF {kind} repository, got {url!r}")
            return kind, repo
    return None


def list_external(spec):
    """Bootstrap a lock by enumerating regular files at an exact upstream commit."""
    from .spec import _path

    prefix = "" if spec.path == "." else spec.path + "/"
    if spec.sha256 is not None:
        raise ValueError("URL externals provide an authored file pin and cannot be enumerated")
    if target := _hf_repo(spec.url):
        from huggingface_hub import HfApi, RepoFile

        repo_type, repo = target
        rows = ((row.path, isinstance(row, RepoFile)) for row in HfApi().list_repo_tree(
            repo, path_in_repo=prefix.rstrip("/") or None, revision=spec.rev, repo_type=repo_type, recursive=True,
            token=_hf_transfer_token(repo_type, repo, spec.rev)))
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
