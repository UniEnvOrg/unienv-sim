"""Materialize only locked external files, at their immutable upstream revision."""
from collections import Counter, defaultdict
from contextlib import contextmanager
from functools import lru_cache
from hashlib import sha1, sha256
from pathlib import Path, PurePosixPath
import re
from urllib.parse import quote, urlsplit
from urllib.request import HTTPRedirectHandler, build_opener, urlopen
from warnings import warn

from unienv_sim.errors import UnienvSimError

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


# The Hub accepts 1,000 form fields, including `expand`.
_PATHS_PER_REQUEST = 999


def _mismatch(path, digest, row):
    from . import store

    if row is None:
        return "missing Hub file"
    if path.parent.is_symlink() or not store._regular(path):
        return "not a plain local file"
    content = sha256()
    blob = sha1(f"blob {row.size}\0".encode(), usedforsecurity=False) if row.lfs is None else None
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            content.update(chunk)
            if blob is not None:
                blob.update(chunk)
        size = stream.tell()
    if content.hexdigest() != digest:
        return "local SHA-256 mismatch"
    if size != row.size or (blob is not None and blob.hexdigest() != row.blob_id) or (
            row.lfs is not None and (row.lfs.sha256, row.lfs.size) != (digest, size)):
        return "Hub metadata mismatch"


def _prove(root, target, revision, pins):
    """Return the local files matching both the lock and this immutable Hub tree."""
    from huggingface_hub import HfApi, RepoFile

    kind, repo = target
    api = HfApi()
    proofs = {}
    paths = [name for name, digest in pins.items() if digest and (root / digest[:2] / digest).exists()]
    for start in range(0, len(paths), _PATHS_PER_REQUEST):
        batch = paths[start:start + _PATHS_PER_REQUEST]
        rows = api.get_paths_info(repo, batch, revision=revision, repo_type=kind, token=False)
        files = {row.path: row for row in rows if isinstance(row, RepoFile)}
        for name in batch:
            digest = pins[name]
            path = root / digest[:2] / digest
            reason = _mismatch(path, digest, files.get(name))
            if reason:
                warn(f"{reason} for {kind}/{repo}@{revision}/{name}; cannot use local copy", stacklevel=2)
            proofs[name] = (None if reason else path), reason
    return proofs


class DownloadLimit(UnienvSimError):
    """A local-copies operation would exceed its explicit download budget."""


class LocalCopies:
    """Operation-local proofs. A predecessor can reuse only the very same upstream path at the same commit."""

    def __init__(self, root, pairs, max_downloads=100, *, preflight=True):
        self.root = root.resolve(strict=True)
        if not self.root.is_dir():
            raise ValueError("--local-copies must name a directory")
        if max_downloads < 0:
            raise ValueError("--max-downloads must be nonnegative")
        self.max_downloads = max_downloads
        self.downloads = Counter()
        self.counts = Counter()
        self.pins = defaultdict(dict)
        self.proven = {}
        requested = []
        for spec, locked in pairs:
            target = None if spec.sha256 is not None else _hf_repo(spec.url)
            for name, _, digest in external_files(spec, locked):
                if target:
                    file = (PurePosixPath(spec.path) / name).as_posix()
                    pins = self.pins[target, spec.rev]
                    if pins.setdefault(file, digest) != digest:
                        warn(f"Conflicting SHA-256 pins for {spec.url}@{spec.rev}/{file}; cannot use local copy")
                        pins[file] = None
                requested.append((spec, name))
        if preflight:
            planned = Counter(self._match(spec, name)[1] for spec, name in requested)
            planned.pop(None, None)
            self._check_budget(planned)

    def _check_budget(self, reasons):
        total = sum(reasons.values())
        if total > self.max_downloads:
            detail = ", ".join(f"{key}: {count}" for key, count in reasons.items())
            raise DownloadLimit(f"{total} external downloads ({detail}) exceed --max-downloads {self.max_downloads}")

    def _match(self, spec, name):
        if spec.sha256 is not None or not (target := _hf_repo(spec.url)):
            return None, "non-Hub external"
        key = target, spec.rev
        if key not in self.proven:
            _require_public_hf_revision(*target, spec.rev)
            self.proven[key] = _prove(self.root, target, spec.rev, self.pins[key])
        file = (PurePosixPath(spec.path) / name).as_posix()
        if file not in self.pins[key]:
            return None, "outside lock batch"
        if self.pins[key][file] is None:
            return None, "conflicting pins"
        return self.proven[key].get(file, (None, "missing local copy"))

    def lookup(self, spec, name, *, locked=True):
        local, reason = self._match(spec, name)
        if not locked:
            local, reason = None, "new external"
        if reason:
            # G8 predecessors, dependencies and bootstrap paths may only
            # become known during materialization. Limit actual attempts too.
            self.downloads[reason] += 1
            self._check_budget(self.downloads)
        return local


def fill_local_copies(library, sources, out):
    """Copy only locked external content; never modify or link the source trees."""
    from tempfile import TemporaryDirectory
    from . import store
    from .spec import read_lock

    if not library.is_dir():
        raise ValueError(f"Expected a library directory: {library}")
    out = out.resolve()
    for source in sources:
        root = source.resolve()
        if not source.is_dir() or source.is_symlink() or out.is_relative_to(root) or root.is_relative_to(out):
            raise ValueError(f"Expected a source directory separate from the local copies: {source}")
    wanted = {digest for path in library.rglob("package.lock.json")
              for lock in read_lock(path).external.values() for digest in lock.files.values()}
    out.mkdir(parents=True, exist_ok=True)
    copied = 0
    with TemporaryDirectory(dir=out) as tmp:
        for source in sources:
            for path in source.rglob("*"):
                if not wanted:
                    return copied
                if path.is_symlink() or not path.is_file():
                    continue
                with path.open("rb") as stream:
                    digest, size = store._hashed(stream)
                    if digest not in wanted:
                        continue
                    wanted.remove(digest)
                    dest = out / digest[:2] / digest
                    if dest.parent.is_symlink() or dest.is_symlink():
                        raise ValueError("Symlink in local copies directory")
                    if dest.exists():
                        if store._regular(dest):
                            with dest.open("rb") as existing:
                                if store._hashed(existing) == (digest, size):
                                    continue
                        raise ValueError(f"Invalid existing local copy: {digest}")
                    stream.seek(0)
                    temp = Path(tmp) / digest
                    store._copy(stream, temp, digest, size=size)
                    dest.parent.mkdir(exist_ok=True)
                    temp.rename(dest)
                    copied += 1
    return copied


@contextmanager
def open_external(spec, path, *, copies=None, locked=True):
    """Serve a proven local file or download normally. All consumers still rehash the stream."""
    if copies is not None:
        local = copies.lookup(spec, path, locked=locked)
        if local is not None:
            with local.open("rb") as stream:
                copies.counts["metadata_proven"] += 1
                yield stream
            return
    with _download(spec, path) as stream:
        if copies is not None:
            copies.counts["downloaded"] += 1
        yield stream


@contextmanager
def _download(spec, path):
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
