"""Index snapshots and compare-and-set commits for directory and dataset repos."""
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path, PurePosixPath
import shutil
from tempfile import TemporaryDirectory

from unienv_sim.assets.cache_store import lock

from ..errors import PackageNotFound
from ..resolver import _download, _gated
from ..store import parse_json
from .common import REPOS


@dataclass(frozen=True)
class Snapshot:
    parent: str | None
    index: dict


def _snapshot(parent, payload, tier):
    index = parse_json(payload) if payload is not None else {"schema": 1, "tier": tier, "packages": {}}
    if index.get("schema") != 1 or index.get("tier") != tier or not isinstance(index.get("packages"), dict):
        raise ValueError(f"Expected a schema 1 index for the {tier} repo")
    return Snapshot(parent, index)


class Directory:
    def __init__(self, tier, root):
        self.tier, self.root = tier, root

    def snapshot(self):
        path = self.root / "index.json"
        try:
            payload = path.read_bytes()
        except FileNotFoundError:
            return _snapshot(None, None, self.tier)
        return _snapshot(sha256(payload).hexdigest(), payload, self.tier)

    def fetch(self, name, revision, dest):
        path = self.root / name
        if not path.is_file():
            raise PackageNotFound(str(path))
        return path  # Immutable version files; dir:// doesn't retain historical indexes.

    def commit(self, parent, changes, release=None, *, create=False):
        with lock(self.root / ".publish.lock"):
            if parent != self.snapshot().parent:
                raise ValueError("Index race: repository changed since the snapshot")
            versions = {str(PurePosixPath(name).parent) for name in changes if name.startswith("packages/")}
            for version in versions:
                if (self.root / version).exists():
                    raise ValueError(f"Published version is immutable: {version}")
            with TemporaryDirectory(dir=self.root, prefix=".publish-") as tmp:
                tmp = Path(tmp)
                for name, source in changes.items():
                    dest = tmp / name
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(source, dest)
                installed = []
                try:
                    for version in sorted(versions):
                        dest = self.root / version
                        dest.parent.mkdir(parents=True, exist_ok=True)
                        (tmp / version).rename(dest)
                        installed.append(dest)
                    (tmp / "index.json").replace(self.root / "index.json")
                except BaseException:
                    # A process crash can leave unindexed versions; never overwrite those.
                    for dest in reversed(installed):
                        dest.rename(tmp / dest.relative_to(self.root))
                    raise


class HuggingFace:
    def __init__(self, tier):
        from huggingface_hub import HfApi

        self.tier, self.repo, self.api = tier, REPOS[tier], HfApi()

    def fetch(self, name, revision, dest):
        return _download(self.repo, name, revision, None, dest)

    def _info(self):
        from huggingface_hub.errors import GatedRepoError, RepositoryNotFoundError

        try:
            info = self.api.repo_info(self.repo, repo_type="dataset", revision="main")
        except GatedRepoError as exc:
            raise _gated(self.repo) from exc
        except RepositoryNotFoundError:
            return None
        if self.tier == "nc" and info.gated != "auto":
            raise ValueError(f"{self.repo} must be auto-gated before publishing NC content")
        return info

    def snapshot(self):
        info = self._info()
        if info is None:
            return _snapshot(None, None, self.tier)
        with TemporaryDirectory(prefix="unienv-index-") as tmp:
            try:
                path = self.fetch("index.json", info.sha, Path(tmp))
            except PackageNotFound:
                path = None
            return _snapshot(info.sha, path.read_bytes() if path is not None else None, self.tier)

    def commit(self, parent, changes, release=None, *, create=False):
        from huggingface_hub import CommitOperationAdd
        from huggingface_hub.errors import HfHubHTTPError

        info = self._info()
        if (info.sha if info is not None else None) != parent:
            raise ValueError("Index race: dataset changed since the snapshot")
        changes = dict(changes)
        if parent is None:
            if not create:
                raise ValueError("Dataset does not exist; pass --create-repo for its first approved publish")
            self.api.create_repo(self.repo, repo_type="dataset", private=self.tier == "nc", exist_ok=False)
            if self.tier == "nc":
                self.api.update_repo_settings(self.repo, repo_type="dataset", gated="auto", private=False)
            info = self._info()
            if any(row.rfilename != ".gitattributes" for row in info.siblings or ()):
                raise ValueError("Index race: newly created dataset is no longer empty")
            parent = info.sha
            header = "license: other\n"
            if self.tier == "nc":
                header += ('extra_gated_heading: Non-commercial asset terms\n'
                           'extra_gated_prompt: By requesting access, you agree to use these assets only for non-commercial purposes and comply with every applicable source licence.\n'
                           'extra_gated_button_content: Accept terms\n')
            changes["README.md"] = (f"---\n{header}---\n# UniEnv Sim Assets ({self.tier})\n\n"
                                    "Each version's sidecar records source licences and attribution. "
                                    "The source licences govern use and redistribution.\n").encode()
        else:
            paths = {entry.rfilename for entry in info.siblings or ()}
            versions = {str(PurePosixPath(name).parent) for name in changes if name.startswith("packages/")}
            for version in versions:
                if any(path.startswith(version + "/") for path in paths):
                    raise ValueError(f"Published version is immutable: {version}")
        operations = [CommitOperationAdd(path_in_repo=name, path_or_fileobj=value)
                      for name, value in changes.items()]
        try:
            result = self.api.create_commit(self.repo, operations, repo_type="dataset", revision="main",
                                            parent_commit=parent, commit_message=release or "Yank asset version")
        except HfHubHTTPError as exc:
            if exc.response.status_code in (409, 412):
                raise ValueError("Index race: dataset changed since the snapshot") from exc
            raise
        if release:
            try:
                self.api.create_tag(self.repo, tag=release, revision=result.oid, repo_type="dataset")
            except HfHubHTTPError as exc:
                raise ValueError(f"Commit {result.oid} succeeded; tag {release} failed, repair the tag before retrying") from exc


def transport(tier, target):
    if target is None:
        return HuggingFace(tier)
    if not target.startswith("dir://") or not target[6:]:
        raise ValueError("Expected --target dir://PATH")
    return Directory(tier, Path(target[6:]).expanduser().resolve())
