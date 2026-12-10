"""Index snapshots and compare-and-set commits for directory and dataset repos."""
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path, PurePosixPath
import shutil
from tempfile import TemporaryDirectory
from uuid import uuid4

from unienv_sim.assets.cache_store import lock

from ..errors import PackageNotFound
from ..resolver import _download, _gated
from ..store import parse_json
from .common import REPOS
from .pack import record
from .recovery import SidecarReadback, check_prepared_tree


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

    def reserved_releases(self):
        return ()

    def commit(self, parent, changes, release=None, *, create=False):
        with lock(self.root / ".publish.lock"):
            current = self.snapshot()
            if parent != current.parent:
                raise ValueError("Index race: repository changed since the snapshot")
            indexed = {f"packages/{id}/{version}" for id, rows in current.index["packages"].items() for version in rows}
            versions = {}
            for name, source in changes.items():
                if name.startswith("packages/"):
                    path = PurePosixPath(name)
                    versions.setdefault(str(path.parent), {})[path.name] = source
            transaction = sha256(((parent or "") + record(changes["index.json"])["sha256"]).encode()).hexdigest()
            pending = self.root / ".pending" / transaction
            pending.mkdir(parents=True, exist_ok=True)

            def identical(directory, files):
                return (directory.is_dir() and not directory.is_symlink()
                        and {p.name for p in directory.iterdir()} == files.keys()
                        and all((path := directory / name).is_file() and not path.is_symlink()
                                and record(path) == record(source) for name, source in files.items()))

            for version, files in sorted(versions.items()):
                if version in indexed:
                    raise ValueError(f"Published version is immutable: {version}")
                dest = self.root / version
                if dest.exists() or dest.is_symlink():
                    if not identical(dest, files):
                        raise ValueError(f"Unindexed version has different content: {version}")
                    continue  # Earlier attempt finished copying this unindexed version.
                ready = pending / version
                if not ready.exists():
                    ready.parent.mkdir(parents=True, exist_ok=True)
                    with TemporaryDirectory(dir=pending, prefix=".copy-") as tmp:
                        tmp = Path(tmp)
                        for name, source in files.items():
                            shutil.copyfile(source, tmp / name)
                        tmp.rename(ready)
                if not identical(ready, files):
                    raise ValueError(f"Prepared version has different content: {version}")
                dest.parent.mkdir(parents=True, exist_ok=True)
                ready.rename(dest)
            # This is the only point at which the release becomes visible to readers.
            index = pending / "index.json"
            shutil.copyfile(changes["index.json"], index)
            index.replace(self.root / "index.json")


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

    def reserved_releases(self):
        from huggingface_hub.errors import RepositoryNotFoundError

        try:
            refs = self.api.list_repo_refs(self.repo, repo_type="dataset")
        except RepositoryNotFoundError:
            return ()
        return tuple(tag.name for tag in refs.tags)

    def _info_with_files(self, revision):
        # Rich metadata identifies LFS files without resolving any payload bodies.
        info = self.api.repo_info(self.repo, revision=revision, repo_type="dataset", files_metadata=True)
        if self.tier == "nc" and info.gated != "auto":
            raise ValueError(f"{self.repo} must be auto-gated before publishing NC content")
        return info

    @staticmethod
    def _final_operations(metadata, payload, prepared):
        """Copy stored LFS objects; send regular files from the verified local snapshot."""
        from huggingface_hub import CommitOperationAdd, CommitOperationCopy

        entries = {row.rfilename: row for row in prepared.siblings or ()}
        operations = [CommitOperationAdd(path_in_repo=name, path_or_fileobj=value)
                      for name, value in metadata.items()]
        for name, source in payload.items():
            if entries[name].lfs is not None:
                operations.append(CommitOperationCopy(src_path_in_repo=name, path_in_repo=name,
                                                      src_revision=prepared.sha))
            else:
                # Hub SDK copies of Git files fetch their bodies before inlining them anyway.
                operations.append(CommitOperationAdd(path_in_repo=name, path_or_fileobj=source))
        return operations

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
        paths = {entry.rfilename for entry in info.siblings or ()}
        if release and "README.md" not in paths and create:
            header = "license: other\n"
            if self.tier == "nc":
                header += ('extra_gated_heading: Non-commercial asset terms\n'
                           'extra_gated_prompt: By requesting access, you agree to use these assets only for non-commercial purposes and comply with every applicable source licence.\n'
                           'extra_gated_button_content: Accept terms\n')
            access = ("Access is gated and the assets are for non-commercial use only."
                      if self.tier == "nc" else "The public tier contains assets with redistributable licences.")
            card = (f"---\n{header}---\n# UniEnv Sim Assets ({self.tier})\n\n{access}\n\n"
                    "Each version's sidecar records source licences and attribution. "
                    "The source licences govern use and redistribution.\n\n"
                    "For citation, see the [UniEnv project site](https://unienvorg.github.io/).\n").encode()
        else:
            card = None
        if release:
            versions = {str(PurePosixPath(name).parent) for name in changes if name.startswith("packages/")}
            for version in versions:
                if any(path.startswith(version + "/") for path in paths):
                    raise ValueError(f"Published version is immutable: {version}")
        payload = {name: source for name, source in changes.items() if name.startswith("packages/")}
        metadata = {name: source for name, source in changes.items() if name not in payload}
        try:
            if card is not None:
                # Make the licence terms visible before the first payload is prepared.
                initialized = self.api.create_commit(self.repo, [CommitOperationAdd(path_in_repo="README.md", path_or_fileobj=card)],
                                                     repo_type="dataset", revision="main", parent_commit=parent,
                                                     commit_message="Set dataset terms")
                parent = initialized.oid
            if release:
                branch = f"publish-{uuid4().hex}"
                self.api.create_branch(self.repo, branch=branch, revision=parent, repo_type="dataset")
                prepared = self.api.create_commit(self.repo, [CommitOperationAdd(path_in_repo=name, path_or_fileobj=value)
                                                               for name, value in payload.items()],
                                                  repo_type="dataset", revision=branch, parent_commit=parent,
                                                  commit_message=f"Prepare {release}")
                self.api.create_tag(self.repo, tag=release, revision=prepared.oid, repo_type="dataset")
                readable = self._info_with_files(release)
                if readable.sha != prepared.oid or not payload.keys() <= {row.rfilename for row in readable.siblings or ()}:
                    raise ValueError(f"Release revision {release} is not yet readable; index was not updated")
                operations = self._final_operations(metadata, payload, readable)
            else:
                operations = [CommitOperationAdd(path_in_repo=name, path_or_fileobj=value)
                              for name, value in metadata.items()]
            self.api.create_commit(self.repo, operations, repo_type="dataset", revision="main",
                                   parent_commit=parent, commit_message=release or "Yank asset version")
        except HfHubHTTPError as exc:
            if exc.response.status_code in (409, 412):
                raise ValueError("Index race: dataset or release tag changed since the snapshot") from exc
            raise

    def finish_prepared(self, parent, changes, release, recovery, *, dry_run):
        """Resume only the existing tag's stock readback and final main CAS."""
        from huggingface_hub.errors import HfHubHTTPError

        if (release != recovery.identity(self.repo, parent) or "index.json" not in changes
                or any(name != "index.json" and not name.startswith("packages/") for name in changes)):
            raise ValueError("Unexpected prepared release paths or identity")
        payload = {name: source for name, source in changes.items() if name != "index.json"}
        main = self._info_with_files("main")
        prepared = self._info_with_files(release)
        if (main.sha, prepared.sha) != (parent, recovery.commit):
            raise ValueError("Prepared release parent or tag changed; main was not updated")
        check_prepared_tree(main, prepared, payload)
        SidecarReadback().run(self.fetch, recovery, payload)
        visible = self.api.repo_info(self.repo, repo_type="dataset", revision=release)
        current = self._info()
        if visible.sha != recovery.commit or current is None or current.sha != parent:
            raise ValueError("Prepared release parent or tag changed during readback; main was not updated")
        if dry_run:
            return
        operations = self._final_operations({"index.json": changes["index.json"]}, payload, prepared)
        try:
            self.api.create_commit(self.repo, operations, repo_type="dataset", revision="main",
                                   parent_commit=parent, commit_message=release)
        except HfHubHTTPError as exc:
            status = exc.response.status_code
            if status in (409, 412):
                raise ValueError("Index race: dataset changed; do not replay prepared recovery") from exc
            raise ValueError(f"Final main commit reported HTTP {status}; inspect remote heads before retrying") from exc


def transport(tier, target):
    if target is None:
        return HuggingFace(tier)
    if not target.startswith("dir://") or not target[6:]:
        raise ValueError("Expected --target dir://PATH")
    return Directory(tier, Path(target[6:]).expanduser().resolve())
