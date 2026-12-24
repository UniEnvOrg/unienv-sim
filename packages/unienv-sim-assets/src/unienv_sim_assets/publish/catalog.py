"""Version pins and materialization over release snapshots (never write to a repo)."""
from contextlib import contextmanager
from dataclasses import replace
from hashlib import sha256
from pathlib import Path
import shutil

from .. import external, store
from ..errors import IntegrityError, PackageNotFound
from ..licenses import LicensePolicy, LicensePolicyError
from ..ref import AssetRef, Version, parse_ref
from ..resolver import _exact, _matches, _remote_candidate, _repo, _validate_tree
from .common import REPOS, exact, public_only, write
from .pack import record
from .transport import transport


class Catalog:
    def __init__(self, tier, target=None, peer_target=None, *, local_copies=None, max_downloads=None):
        if max_downloads is not None and local_copies is None:
            raise ValueError("--max-downloads requires --local-copies")
        self.max_downloads = 100 if max_downloads is None else max_downloads
        self.local_copies = local_copies
        self.copies = None
        self.tier = tier
        self.transports = {tier: transport(tier, target)}
        peer = "nc" if tier == "public" else "public"
        if target is None or peer_target is not None:
            self.transports[peer] = transport(peer, peer_target)
        self.snapshots, self.local = {}, {}

    def prepare_externals(self, pairs, *, preflight=True):
        if self.local_copies is not None:
            self.copies = external.LocalCopies(self.local_copies, pairs, self.max_downloads, preflight=preflight)

    def open_external(self, spec, name, *, locked=True):
        if self.copies is None:
            return external.open_external(spec, name)
        return external.open_external(spec, name, copies=self.copies, locked=locked)

    def snapshot(self, tier):
        if tier not in self.snapshots:
            self.snapshots[tier] = self.transports[tier].snapshot()
        return self.snapshots[tier]

    def add(self, envelope, sidecar):
        if key := exact(sidecar):
            if key in self.local:
                raise ValueError(f"Duplicate staged package {key}")
            self.local[key] = (envelope / "tree", sidecar)

    def select(self, text, *, allow_yanked_exact=True, published=False):
        ref = parse_ref(text)
        if ref.local:
            raise PackageNotFound(f"Local-only part cannot be published: {text}")
        for tier, repo in REPOS.items():
            if ref.repo is not None and _repo(ref.repo) != repo:
                continue
            if tier == "nc" and public_only():
                if ref.repo is not None:
                    raise LicensePolicyError("public-only policy refuses NC parts")
                continue
            candidates = []
            for key in (() if published else self.local):
                pin = parse_ref(key)
                version = Version.parse(pin.spec)
                if pin.repo == repo and pin.id == ref.id and _matches(ref, version) and ref.digest in (None, pin.digest):
                    candidates.append((version, key))
            if tier in self.transports:
                versions = self.snapshot(tier).index["packages"].get(ref.id, {})
                for version, row in versions.items():
                    ver = Version.parse(version)
                    if _matches(ref, ver) and (row.get("yanked") is None or (allow_yanked_exact and _exact(ref))) and ref.digest in (None, row["digest"]):
                        candidates.append((ver, str(AssetRef(ref.id, version, repo, row["digest"]))))
            if candidates:
                return max(candidates, key=lambda item: (item[0].precedence, item[1]))[1]
        raise PackageNotFound(f"Part must be published or in this staging release: {text}")

    def locate(self, text, work, *, published=False):
        """Return a verified part's plain tree and sidecar."""
        ref = parse_ref(text)
        if not _exact(ref) or ref.repo is None:
            raise ValueError(f"Part ref must be an exact hf:// ref: {text}")
        repo = _repo(ref.repo)
        tier = next((tier for tier, name in REPOS.items() if name == repo), None)
        if tier is None or (tier == "nc" and public_only()):
            raise LicensePolicyError(f"Part repo is not permitted: {text}")
        version = Version.parse(ref.spec.removeprefix("="))
        if not published:
            for key, pair in self.local.items():
                pin = parse_ref(key)
                if pin.repo == repo and pin.id == ref.id and pin.matches(version) and ref.digest in (None, pin.digest):
                    return pair
        if tier not in self.transports:
            raise PackageNotFound(f"Missing {tier} peer transport for {text}")
        row = self.snapshot(tier).index["packages"].get(ref.id, {}).get(str(version))
        if row is None or ref.digest not in (None, row["digest"]):
            raise PackageNotFound(f"Part must be published or in this staging release: {text}")
        remote = self.transports[tier]
        base = f"packages/{ref.id}/{version}"
        folder = work / sha256(f"{repo}/{base}".encode()).hexdigest()
        tree = folder / "tree"
        if not tree.exists():
            folder.mkdir()
            sidecar = store.read_json(remote.fetch(f"{base}/sidecar.json", row["release"], folder))
            candidate = _remote_candidate(repo, ref, version, row["release"], row["digest"], sidecar,
                                          LicensePolicy(public_only=public_only()))
            tree.mkdir()

            @contextmanager
            def archive_file(name):
                yield remote.fetch(f"{base}/{name}", row["release"], folder / "download")

            store.extract_archives(candidate.inventory, tree, archive_file)
            store.fetch_externals(candidate.inventory, tree, open_file=self.open_external)
            _validate_tree(tree, replace(candidate, sidecar={"sidecar": sidecar}))
            write(folder / "sidecar.json", sidecar)
        return tree, store.read_json(folder / "sidecar.json")

    def alias_target(self, pin, kind, work, *, listing=None):
        tree, sidecar = self.locate(pin, work, published=True)
        metadata = store.read_json(tree / "package.json")
        if "alias" in metadata:
            raise ValueError("Alias chains are not supported")
        if kind not in {"object", "fixture"} or kind != sidecar["kind"] or kind != metadata["kind"]:
            raise ValueError("Alias kind must match its target")
        if listing is not None and (kind == "fixture" or listing.get("fixed") or metadata.get("metadata", {}).get("fixed")):
            raise ValueError("alias.mass cannot be set on a fixture or fixed object")
        return tree, sidecar

    def recipe_tree(self, tree, sidecar, work, visiting=frozenset()):
        """Use verified part paths for core's subprocess runner, without any network hook.

        Only a scratch copy of each recipe is rewritten; published refs stay intact.
        """
        from unienv_sim.assets.manifest import read_manifest

        manifest = read_manifest(tree)
        if manifest.alias is not None:
            pin = manifest.alias["of"]
            if sidecar["parts"] != {"alias": pin}:
                raise IntegrityError("Alias target differs from the sidecar")
            listing = (store.read_json(tree / "package.json").get("metadata", {}) if "mass" in manifest.alias else None)
            part, metadata = self.alias_target(pin, sidecar["kind"], work, listing=listing)
            if metadata["tier"] == "nc" and sidecar["tier"] == "public":
                raise LicensePolicyError(f"Public alias cannot use NC target {pin}")
            target = work / ("recipe-" + sha256(str(tree).encode()).hexdigest())
            if not target.exists():
                shutil.copytree(tree, target)
                shutil.copytree(self.recipe_tree(part, metadata, work), target / "target")
                doc = store.read_json(tree / "manifest.json")
                doc["alias"]["of"] = "target/manifest.json"
                write(target / "manifest.json", doc)
            return target
        if manifest.composition is None:
            if sidecar["parts"]:
                raise ValueError("Parts require a composition recipe")
            return tree
        if tree in visiting:
            raise ValueError(f"Cyclic part refs at {sidecar['id']}")
        recipe = store.read_json(manifest.composition)
        if recipe["parts"] != sidecar["parts"]:
            raise IntegrityError("Recipe part refs differ from the sidecar")
        patched = {}
        for name, ref in recipe["parts"].items():
            part, metadata = self.locate(ref, work)
            if metadata["tier"] == "nc" and sidecar["tier"] == "public":
                raise LicensePolicyError(f"Public composition cannot use NC part {ref}")
            patched[name] = str(self.recipe_tree(part, metadata, work, visiting | {tree}) / "manifest.json")
        target = work / ("recipe-" + sha256(str(tree).encode()).hexdigest())
        if not target.exists():
            shutil.copytree(tree, target)
            name = manifest.composition.relative_to(tree).as_posix()
            write(target / name, {**recipe, "parts": patched})
            # Pin the verified local rewrite for native probes. Keep the release
            # manifest and its exact dependency refs untouched.
            manifest_json = store.read_json(tree / "manifest.json")
            manifest_json.setdefault("hashes", {})[name] = record(target / name)["sha256"]
            write(target / "manifest.json", manifest_json)
        return target
