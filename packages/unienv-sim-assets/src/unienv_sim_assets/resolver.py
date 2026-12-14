"""Build-time package selection, policy checks, and exact references for replay."""
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, replace
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Iterable, Mapping

from unienv_sim.assets.manifest import ResolvedAssetSource, Tier, read_local_package

from . import store
from .errors import GatedAccessRequired, IntegrityError, PackageNotFound
from .layout import (LAYOUT_FILE, LAYOUT_METADATA, check_layout_documents, check_layout_payload,
                     check_layout_sidecar, read_layout)
from .licenses import LicensePolicy, LicensePolicyError, package_tier
from .ref import AssetRef, Version, _version_spec, parse_ref
from .spec import _exact_ref, _mapping, _parse_spec, _path, _sha, _string, package_digest, read_lock

PUBLIC = "UniEnvOrg/unienv-sim-assets"
NC = PUBLIC + "-nc"
_CONTEXT = ContextVar("asset_resolver_context", default=None)


@dataclass(frozen=True)
class ResolvedPackage:
    ref: str
    id: str
    version: Version
    repo: str
    release: str
    digest: str
    tier: Tier
    licenses: frozenset[str]
    path: Path
    attribution: Mapping | None = None


@dataclass(frozen=True)
class _Candidate:
    package: ResolvedPackage
    parts: dict[str, str]
    sidecar: dict | None = None
    inventory: store.Inventory | None = None
    hashes: dict | None = None
    cached: bool = False


def _repo(repo):
    return repo if "/" in repo else f"UniEnvOrg/{repo}"


def _digest(value):
    if not isinstance(value, str) or not value.startswith("sha256:"):
        raise ValueError("Expected a sha256: content digest")
    return "sha256:" + _sha(value[7:], "content digest")


def _gated(repo):
    return GatedAccessRequired(f"Accept the dataset terms at https://huggingface.co/datasets/{repo} and set HF_TOKEN.")


def _download(repo, filename, revision, token, destination):
    # local_dir avoids adding a second copy in the Hub download cache.
    from huggingface_hub import hf_hub_download
    from huggingface_hub.errors import (GatedRepoError, HfHubHTTPError, RemoteEntryNotFoundError, RepositoryNotFoundError,
                                        RevisionNotFoundError)

    try:
        return Path(hf_hub_download(repo, filename, repo_type="dataset", revision=revision,
                                    token=token, local_dir=destination))
    except GatedRepoError as exc:
        raise _gated(repo) from exc
    except RevisionNotFoundError as exc:
        raise IntegrityError(f"Missing revision {repo}@{revision} for {filename}") from exc
    except HfHubHTTPError as exc:
        status = getattr(exc.response, "status_code", None)
        if status in (401, 403):
            raise PermissionError(f"Access denied to {repo}@{revision}: {filename}") from exc
        if status == 404 or isinstance(exc, (RemoteEntryNotFoundError, RepositoryNotFoundError)):
            raise PackageNotFound(f"{repo}@{revision}: {filename} not found") from exc
        raise
    except FileNotFoundError as exc:
        raise PackageNotFound(f"{repo}@{revision}: {filename} not found") from exc


def _metadata(repo, filename, revision, token):
    with TemporaryDirectory(prefix="unienv-asset-metadata-") as temp:
        try:
            return store.read_json(_download(repo, filename, revision, token, Path(temp)))
        except ValueError as exc:
            raise IntegrityError(f"Invalid metadata for {repo}@{revision}/{filename}: {exc}") from exc


def _matches(ref, version):
    exact = ref.spec is not None and _version_spec(ref.spec)[0] == "exact"
    return ref.matches(version) and (exact or not version.prerelease)


def _exact(ref):
    return ref.spec is not None and _version_spec(ref.spec)[0] == "exact"


def _license_list(value):
    if not isinstance(value, list):
        raise ValueError("Expected a list of licence labels")
    return frozenset(_string(item, "licence label") for item in value)


def _env_enabled(name):
    return os.environ.get(name, "").upper() in {"1", "ON", "YES", "TRUE"}


def _require_tier(policy, tier, ref):
    if policy.public_only and tier != "public":
        raise LicensePolicyError(f"public-only refuses {tier} asset {ref}")


def _remote_candidate(repo, ref, version, release, digest, sidecar, policy):
    label = f"{repo}/{ref.id}@{version}"
    try:
        sidecar = _mapping(sidecar, "sidecar")
        if _digest(sidecar.get("digest")) != _digest(digest) or (ref.digest and ref.digest != digest):
            raise ValueError("Content digest differs from the index or requested digest")
        tier = sidecar.get("tier")
        if tier not in ("public", "nc") or (repo == NC and tier != "nc") or (repo == PUBLIC and tier != "public"):
            raise ValueError("Invalid published licence tier")
        _require_tier(policy, tier, label)
        licenses = _license_list(sidecar.get("licenses"))
        if licenses and package_tier(licenses) not in ("public", tier):
            raise ValueError("Published licences conflict with the declared tier")
        manifest = _mapping(sidecar.get("manifest"), "sidecar manifest")
        for row in (sidecar, _mapping(manifest.get("package", {}), "manifest package")):
            for field, expected in (("id", ref.id), ("version", str(version)), ("tier", tier), ("digest", digest)):
                if field in row and row[field] != expected:
                    raise ValueError(f"Sidecar {field} does not match {expected!r}")
        attribution = _mapping(sidecar["attribution"], "sidecar attribution") if "attribution" in sidecar else None
        inventory = store.Inventory.read(sidecar)
        is_layout = ref.id.startswith("layouts/")
        if is_layout != (sidecar.get("kind") == "layout"):
            raise ValueError("Layout id and sidecar kind disagree")
        if is_layout:
            check_layout_payload(inventory.files, attribution or {}, external=inventory.external, metadata=LAYOUT_METADATA)
            if (sidecar.get("id"), sidecar.get("version")) != (ref.id, str(version)):
                raise ValueError("Layout sidecar identity mismatch")
            check_layout_sidecar(sidecar, inventory, repo)
    except (KeyError, TypeError, ValueError) as exc:
        raise IntegrityError(f"Invalid sidecar for {label}: {exc}") from exc
    pinned = str(AssetRef(ref.id, str(version), repo, digest))
    candidate = ResolvedPackage(pinned, ref.id, version, repo, release, digest, tier, licenses,
                                store.repo_store(repo) / ref.id / str(version), attribution=attribution)
    return _Candidate(candidate, inventory.parts, sidecar, inventory)


def _select_remote(repo, ref, token, policy):
    if repo == NC:
        _require_tier(policy, "nc", str(ref))
    index = _metadata(repo, "index.json", "main", token)
    try:
        index = _mapping(index, "index")
        if type(index.get("schema")) is not int or index["schema"] != 1:
            raise ValueError("Expected index schema 1")
        _require_tier(policy, index.get("tier", "public"), str(ref))
        rows = _mapping(_mapping(index.get("packages"), "packages").get(ref.id, {}), "versions")
        parent = store.repo_store(repo) / ref.id
        installed = store.installed_names(parent)
        candidates = []
        yanks = {}
        for name, row in rows.items():
            version = Version.parse(name)
            row = _mapping(row, "version record")
            yanked = row.get("yanked") is not None
            if name in installed:
                yanks[name] = yanked
            if _matches(ref, version) and (not yanked or _exact(ref)):
                candidates.append((version, row))
        for name, yanked in yanks.items():
            try:
                store.record_yank(parent / name, yanked)
            except (IntegrityError, OSError, ValueError):
                # Broken metadata is not usable as an offline entry anyway.
                continue
        if not candidates:
            raise PackageNotFound(f"No version in {repo} matches {ref}")
        version, row = max(candidates, key=lambda item: (item[0].precedence, str(item[0])))
        release = _string(row.get("release"), "release revision")
        digest = _digest(row.get("digest"))
        licenses = _license_list(row["licenses"]) if "licenses" in row else None
    except (TypeError, ValueError) as exc:
        raise IntegrityError(f"Invalid index for {repo}: {exc}") from exc
    try:
        sidecar = _metadata(repo, f"packages/{ref.id}/{version}/sidecar.json", release, token)
    except PackageNotFound as exc:
        raise IntegrityError(f"Sidecar missing for indexed package {repo}/{ref.id}@{version}") from exc
    result = _remote_candidate(repo, ref, version, release, digest, sidecar, policy)
    if licenses is not None and licenses != result.package.licenses:
        raise IntegrityError(f"Sidecar licences differ from the index for {result.package.ref}")
    if "tier" in index and result.package.tier != index["tier"]:
        raise IntegrityError(f"Sidecar tier differs from the index for {result.package.ref}")
    # Release is in the mutable index, not part of the content digest. Preserve
    # the selected revision with cached metadata so offline does not need an index.
    return replace(result, sidecar={"release": release, "sidecar": sidecar, "yanked": row.get("yanked") is not None})


def _select_cached(repo, ref, policy):
    if repo == NC:
        _require_tier(policy, "nc", str(ref))
    parent = store.repo_store(repo) / ref.id
    candidates = []
    names = (str(_version_spec(ref.spec)[1]),) if _exact(ref) else store.installed_names(parent)
    for name in names:
        try:
            version = Version.parse(name)
        except ValueError:
            continue
        if _matches(ref, version):
            candidates.append((version, parent / name))
    for version, path in sorted(candidates, key=lambda item: (item[0].precedence, str(item[0])), reverse=True):
        try:
            if (cached := store.cached_metadata(path)) is None:
                continue
            stamp, stored = cached
            digest = _digest(stamp.get("digest"))
            release = _string(stored.get("release"), "release revision")
            if type(stored.get("yanked", False)) is not bool:
                raise ValueError("invalid yank status")
        except (OSError, ValueError) as exc:
            raise IntegrityError(f"Invalid stored package {path}: {exc}") from exc
        if stored.get("yanked") and not _exact(ref):
            continue
        result = _remote_candidate(repo, ref, version, release, digest, stored.get("sidecar"), policy)
        return replace(result, sidecar=stored, cached=True)
    raise PackageNotFound(f"No complete stored version matches {ref} in {repo}")


def _recipe_parts(root, manifest, kind=None):
    if "alias" in manifest:
        from .layout import _ref

        return {"alias": _ref(manifest["alias"]["of"], pinned=True)}
    if kind == "layout":
        if (manifest.get("composition") is not None or manifest.get("interface") is not None
                or manifest.get("sources") != {"*": LAYOUT_FILE}):
            raise ValueError("A layout manifest must select layout.json, not a composition")
        path = root / LAYOUT_FILE
        if not store._regular(path):
            raise ValueError("Expected a plain layout.json")
        return read_layout(path, pinned=True).parts
    recipe = manifest.get("composition")
    if recipe is None:
        return {}
    data = _mapping(store.read_json(root / _path(recipe, "composition")), "composition document")
    parts = _mapping(_mapping(data.get("composition", data), "composition").get("parts"), "composition parts")
    return {name: _exact_ref(value.get("ref") if isinstance(value, dict) else value, f"parts.{name}")
            for name, value in parts.items()}


def _validate_tree(root, entry):
    from unienv_sim.assets.manifest import read_manifest

    is_layout = entry.package.id.startswith("layouts/")
    manifest = _mapping(store.read_json(root / "manifest.json"), "manifest")
    if is_layout:
        files = store._file_stats(root, include_reserved=entry.sidecar is None)
        metadata = _mapping(store.read_json(root / "package.json"), "layout package.json")
        attribution = metadata.get("attribution", {})
        if attribution != (entry.package.attribution or {}):
            raise ValueError("Layout package attribution disagrees with the selected metadata")
        inventory = entry.inventory
        check_layout_payload(files, attribution, metadata=LAYOUT_METADATA, root=root)
        check_layout_documents(metadata, manifest, id=entry.package.id, version=entry.package.version,
                               files=files, hashes=inventory.hashes if inventory else entry.hashes)
        if inventory and metadata["licenses"] != entry.sidecar["sidecar"]["file_licenses"]:
            raise ValueError("Layout package licenses disagree with its sidecar")
    else:
        parsed = read_manifest(root)
        if entry.sidecar is not None:
            if any(p.relative_to(root).as_posix() not in entry.inventory.hashes for p in parsed.files()):
                raise IntegrityError(f"Manifest references files outside the verified inventory for {entry.package.ref}")
            metadata = _mapping(store.read_json(root / "package.json"), "package metadata")
        else:
            _, metadata = read_local_package(root)
        if metadata.get("kind") == "layout":
            raise ValueError("A layout must be in the layouts/ namespace")
    parts = _recipe_parts(root, manifest, metadata.get("kind"))
    if "alias" in manifest or "alias" in metadata:
        declared = _mapping(metadata.get("alias"), "package alias")
        target = parse_ref(_exact_ref(declared.get("of"), "alias.of", published_part=True))
        actual = _mapping(manifest.get("alias"), "manifest alias")
        pin = parse_ref(parts["alias"])
        listing = _mapping(metadata.get("metadata", {}), "metadata")
        if (metadata.get("kind") not in {"object", "fixture"} or target.id != pin.id or _repo(target.repo) != _repo(pin.repo)
                or target.digest not in (None, pin.digest) or not target.matches(Version.parse(pin.spec.removeprefix("=")))
                or declared.get("scale", 1.) != actual.get("scale", 1.)
                or declared.get("mass") != actual.get("mass")
                or listing.get("scale", 1.) != 1.
                or ("mass" in actual and listing.get("mass", actual["mass"]) != actual["mass"])):
            raise IntegrityError("Alias metadata disagrees with the manifest")
    if parts != entry.parts:
        raise IntegrityError(f"Recipe parts do not match the declared lock for {entry.package.ref}")
    if entry.sidecar is not None:
        if metadata.get("id") != entry.package.id or metadata.get("version") != str(entry.package.version):
            raise IntegrityError(f"Package metadata identifies the wrong package: {entry.package.ref}")
        labels = frozenset(_mapping(metadata.get("licenses", {}), "package.json licences").values())
        if not labels <= entry.package.licenses:
            raise IntegrityError(f"Package licences are missing from the sidecar: {entry.package.ref}")
        # The sidecar may add digest/provenance to the copy of the manifest:
        # the archived manifest cannot contain the digest of its own bytes.
        expected = entry.sidecar["sidecar"]["manifest"]
        if {k: v for k, v in manifest.items() if k != "package"} != {k: v for k, v in expected.items() if k != "package"}:
            raise IntegrityError(f"Manifest does not match sidecar for {entry.package.ref}")
        if "package" in manifest:
            package = _mapping(manifest["package"], "manifest package")
            if "ref" in package:
                ref = parse_ref(_exact_ref(package["ref"], "package.ref"))
                if (ref.repo is None or _repo(ref.repo) != entry.package.repo or ref.id != entry.package.id
                        or not ref.matches(entry.package.version) or ref.digest not in (None, entry.package.digest)):
                    raise IntegrityError(f"Manifest ref does not match {entry.package.ref}")


def _local_paths(ref):
    roots = os.environ.get("UNIENV_SIM_ASSETS_LOCAL", "").split(os.pathsep)
    for path in (*filter(None, roots), "library"):
        root = Path(path).expanduser().resolve()
        candidate = (root / ref.id).resolve()
        if candidate.is_relative_to(root) and (candidate / "manifest.json").is_file():
            yield candidate


def _local_candidate(path, ref, policy, *, metadata_only=False):
    try:
        is_layout = ref.id.startswith("layouts/")
        if is_layout:
            files = store._file_stats(path, include_reserved=True)
            if not LAYOUT_METADATA <= files.keys():
                raise ValueError("Local layouts must be staged trees containing package.json and manifest.json")
            metadata_path = path / "package.json"
            metadata = _mapping(store.read_json(metadata_path), "layout package.json")
        else:
            metadata_path, metadata = read_local_package(path)
        manifest = _mapping(store.read_json(path / "manifest.json"), "manifest")
        spec = None
        if metadata_path.suffix == ".toml":
            spec = _parse_spec(metadata)
            id, version = spec.id, spec.version
            licenses = frozenset(spec.licenses.values())
            attribution = spec.attribution
        else:
            id, version = metadata.get("id"), Version.parse(_string(metadata.get("version"), "version"))
            licenses = frozenset(_mapping(metadata.get("licenses", {}), "licences").values())
            attribution = _mapping(metadata.get("attribution", {}), "package attribution")
        if id != ref.id or not _matches(ref, version):
            return None
        tier = package_tier(licenses)
        _require_tier(policy, tier, str(ref))
        if is_layout != (metadata.get("kind") == "layout"):
            raise ValueError("Layout id and package kind disagree")
        if is_layout:
            check_layout_payload(files, attribution, metadata=LAYOUT_METADATA, root=path)
            check_layout_documents(metadata, manifest, id=id, version=version, files=files)
        hashes = None
        if (path / "package.lock.json").is_file():
            locked = read_lock(path / "package.lock.json")
            specs = spec.external if spec is not None else ()
            hashes = locked.all_files(specs)
            digest, parts = locked.digest, dict(locked.parts)
            if package_digest(hashes, alias_parts=parts if "alias" in manifest else None) != digest:
                raise ValueError("Local lock does not match its digest")
        elif metadata_only:
            parts, digest = _recipe_parts(path, manifest, metadata.get("kind")), ""
        else:
            parts = _recipe_parts(path, manifest, metadata.get("kind"))
            # Unstaged local directories are not immutable. Supply a content
            # digest for the current files without writing a lock into the root.
            hashes = {}
            for file in sorted(path.rglob("*")):
                if file.is_symlink():
                    raise ValueError(f"Linked local package entry: {file}")
                if file.is_file():
                    with file.open("rb") as stream:
                        hashes[file.relative_to(path).as_posix()] = store._hashed(stream)[0]
            digest = package_digest(hashes, alias_parts=parts if "alias" in manifest else None)
        exact = str(AssetRef(ref.id, str(version), local=True))
        return _Candidate(ResolvedPackage(exact, id, version, "local", "", digest, tier, licenses, path, attribution=attribution), parts,
                          hashes=hashes)
    except PermissionError:
        raise  # LicensePolicyError is an access denial, not corrupt metadata.
    except (OSError, TypeError, ValueError) as exc:
        raise IntegrityError(f"Invalid local package {path}: {exc}") from exc


class _Resolver:
    def __init__(self, policy, offline, token, strict=None, *, metadata_only=False):
        self.policy = policy if policy is not None else LicensePolicy(os.environ.get("UNIENV_SIM_ASSETS_POLICY") == "public-only")
        self.offline = bool(offline) or _env_enabled("HF_HUB_OFFLINE")
        self.token = token
        self.metadata_only = metadata_only
        self.strict = _env_enabled("UNIENV_SIM_ASSETS_STRICT") if strict is None else strict
        self.selected = {}
        self.done = set()

    def _select(self, ref, *, prefer_cached=False):
        if not ref.local:
            repos = [_repo(ref.repo)] if ref.repo else [PUBLIC] if self.policy.public_only else [PUBLIC, NC]
            for repo in repos:
                try:
                    if self.offline or ((ref.digest or prefer_cached) and _exact(ref)):
                        try:
                            return _select_cached(repo, ref, self.policy)
                        except PackageNotFound:
                            if self.offline:
                                raise
                    return _select_remote(repo, ref, self.token, self.policy)
                except PackageNotFound:
                    if ref.repo:
                        raise
        if ref.local or not self.offline:
            candidates = [entry for path in _local_paths(ref)
                          if (entry := _local_candidate(path, ref, self.policy, metadata_only=self.metadata_only))]
            if candidates:
                return max(candidates, key=lambda entry: entry.package.version.precedence)
        raise PackageNotFound(f"No package matches {ref}" + (" in the offline store" if self.offline else ""))

    def visit(self, text, visiting, order, *, prefer_cached=False):
        ref = parse_ref(text)
        if ref not in self.selected:
            self.selected[ref] = self._select(ref, prefer_cached=prefer_cached)
        entry = self.selected[ref]
        pinned = entry.package.ref
        self.selected[parse_ref(pinned)] = entry
        if pinned in visiting:
            raise IntegrityError(f"Cyclic package parts at {pinned}")
        if pinned not in order:
            for part in entry.parts.values():
                self.visit(part, visiting | {pinned}, order, prefer_cached=entry.cached)
            order[pinned] = entry
        return entry.package

    def resolve(self, text):
        order = {}
        result = self.visit(text, set(), order)
        for entry in order.values():
            package = entry.package
            if package.ref in self.done:
                continue
            if entry.sidecar is None:
                try:
                    store._verify(package.path, entry.hashes)
                    _validate_tree(package.path, entry)
                except (ValueError, OSError) as exc:
                    raise IntegrityError(f"Invalid local package {package.path}: {exc}") from exc
            else:
                def fetch(name, destination):
                    return _download(package.repo, f"packages/{package.id}/{package.version}/{name}",
                                     package.release, self.token, destination)

                layout = package.id.startswith("layouts/")
                store.materialize(package.path, digest=package.digest, sidecar=entry.sidecar, inventory=entry.inventory,
                                  fetch=None if self.offline else fetch, validate=lambda path: _validate_tree(path, entry),
                                  strict=self.strict or layout, layout=layout)
            if entry.parts.keys() == {"alias"}:
                _, metadata = read_local_package(package.path)
                if "alias" in metadata:
                    target = self.selected[parse_ref(entry.parts["alias"])].package
                    _, other = read_local_package(target.path)
                    if "alias" in other or other.get("kind") != metadata["kind"]:
                        raise IntegrityError("Alias chains and mismatched target kinds are forbidden")
                    if "mass" in metadata["alias"] and (metadata["kind"] == "fixture" or any(
                            doc.get("metadata", {}).get("fixed") for doc in (metadata, other))):
                        raise IntegrityError("alias.mass cannot be set on a fixture or fixed object")
            self.done.add(package.ref)
        return result


def resolve(ref: str, *, policy: LicensePolicy | None = None, offline: bool | None = None,
            token: str | bool | None = None, strict: bool | None = None) -> ResolvedPackage:
    """Select from metadata, check every part's policy, then materialize the result."""
    return _Resolver(policy, offline, token, strict).resolve(ref)


def lock(refs: Iterable[str]) -> dict[str, str]:
    """Pin selectors using only metadata; do not fetch any archives or externals."""
    resolver = _Resolver(None, None, None, metadata_only=True)
    order = {}
    return {ref: resolver.visit(ref, set(), order).ref for ref in refs}


def load(ref: str, *, policy: LicensePolicy | None = None, offline: bool | None = None,
         token: str | bool | None = None, strict: bool | None = None, **asset_load_kwargs):
    """Load the resolved asset, sharing resolution settings with its part refs."""
    from unienv_sim.assets import Asset

    resolver = _Resolver(policy, offline, token, strict)
    if strict is not None:
        asset_load_kwargs["strict"] = strict
    return Asset.load(_asset_source(resolver, resolver.resolve(ref)), **asset_load_kwargs)


def resolve_uri(uri: str, package: Mapping | None) -> Path:
    """Path-only resolver for callers that do not need provenance."""
    return resolve_source(uri, package).path


def _asset_source(resolver, package):
    @contextmanager
    def context():
        state = _CONTEXT.set(resolver)
        try:
            yield
        finally:
            _CONTEXT.reset(state)

    def retry():
        fresh = _Resolver(resolver.policy, resolver.offline, resolver.token, resolver.strict)
        return _asset_source(fresh, fresh.resolve(package.ref))

    attribution = package.attribution
    if package.repo != "local":
        # Already verified and extracted by the store. Older sidecars may
        # omit attribution even though package.json has it.
        metadata = store.read_json(package.path / "package.json")
        attribution = _mapping(metadata.get("attribution", {}), "package attribution") or attribution
    return ResolvedAssetSource(package.path, {
        "ref": package.ref, "id": package.id, "version": str(package.version), "tier": package.tier,
        **({"digest": package.digest} if package.repo != "local" else {}),
        **({"attribution": attribution} if attribution else {}),
    }, context, retry if package.repo != "local" else None,
       digest=package.digest, licenses=tuple(sorted(package.licenses)))


def resolve_source(uri: str, package: Mapping | None) -> ResolvedAssetSource:
    """Entry point with verified identity; document-supplied metadata is not trusted."""
    resolver = _CONTEXT.get() or _Resolver(None, None, None)
    return _asset_source(resolver, resolver.resolve(uri))
