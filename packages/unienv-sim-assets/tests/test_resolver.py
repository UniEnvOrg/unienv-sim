"""A2 acceptance against a directory-backed fake Hub, with no network access."""
from contextlib import contextmanager
from hashlib import sha256
import io
import json
import multiprocessing as mp
import os
from pathlib import Path
import shutil
import stat
from types import SimpleNamespace
from zipfile import ZipFile, ZipInfo

import huggingface_hub
from huggingface_hub.errors import GatedRepoError
import pytest

from unienv_sim_assets import GatedAccessRequired, IntegrityError, LicensePolicy, LicensePolicyError, PackageNotFound
from unienv_sim_assets import lock, resolve, resolve_uri
from unienv_sim_assets import store
from unienv_sim_assets.ref import Version, parse_ref
from unienv_sim_assets.resolver import NC, PUBLIC
from unienv_sim_assets.spec import package_digest

ID = "objects/ycb/cup"
REV = "a" * 40
RELEASE = "release/fake.1"


def record(payload):
    return {"sha256": sha256(payload).hexdigest(), "size": len(payload)}


def encoded(row):
    return json.dumps(row, sort_keys=True).encode()


class Hub:
    def __init__(self, path):
        self.path = path
        self.gated = set()
        self.calls = []

    def download(self, repo, filename, *, repo_type, revision, local_dir, token):
        assert repo_type == "dataset" and local_dir is not None
        self.calls.append((repo, filename, revision))
        if repo in self.gated:
            raise GatedRepoError("fake terms not accepted", response=SimpleNamespace(headers={}, request=None))
        source = self.path / repo / revision / filename
        target = Path(local_dir) / filename
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)
        return str(target)

    def version(self, version, *, id=ID, repo=PUBLIC, yanked=None, new_entry=None, changed_file=False, parts=None, external=False):
        tier = "nc" if repo == NC else "public"
        license = "CC-BY-NC-4.0" if tier == "nc" else "Apache-2.0"
        base = self.path / repo
        path = base / RELEASE / "packages" / id / version
        path.mkdir(parents=True)
        manifest = {"version": 1, "package": {"ref": f"hf://{repo}/{id}@{version}", "tier": tier}}
        files = {"model.xml": b"<mujoco/>"}
        if parts is None:
            manifest["sources"] = {"*": "model.xml"}
        else:
            manifest["composition"] = "composition.json"
            files["composition.json"] = encoded({"root": "part", "parts": parts, "mounts": []})
        files["manifest.json"] = encoded(manifest)
        files["package.json"] = encoded({"id": id, "version": version, "licenses": {"**": license}})
        hashes = {name: record(payload)["sha256"] for name, payload in files.items()}
        externals = []
        if external:
            hashes["meshes/mesh.obj"] = record(b"external")['sha256']
            externals = [{"name": "mesh", "url": "github:org/test", "rev": REV, "path": "upstream", "mount": "meshes",
                          "include": ["**/*.obj"], "files": {"mesh.obj": hashes["meshes/mesh.obj"]}}]
        digest = package_digest(hashes)
        archive = path / "package.zip"
        with ZipFile(archive, "w") as zip:
            for name, payload in files.items():
                zip.writestr(name, b"<broken/>" if changed_file and name == "model.xml" else payload)
            if new_entry is not None:
                zip.writestr(new_entry, b"data")
        sidecar = {"manifest": manifest, "files": {name: record(payload) for name, payload in files.items()},
                   "archives": [{"name": archive.name, **record(archive.read_bytes())}], "digest": digest,
                   "tier": tier, "licenses": [license], "external": externals, "parts": parts or {}}
        (path / "sidecar.json").write_bytes(encoded(sidecar))
        index = base / "main/index.json"
        index.parent.mkdir(parents=True, exist_ok=True)
        data = json.loads(index.read_bytes()) if index.exists() else {"schema": 1, "tier": tier, "packages": {}}
        data["packages"].setdefault(id, {})[version] = {"release": RELEASE, "digest": digest, "yanked": yanked}
        index.write_bytes(encoded(data))
        return archive, f"hf://{repo}/{id}@{version}#{digest}"


@pytest.fixture
def fake(tmp_path, monkeypatch):
    hub = Hub(tmp_path / "hub")
    monkeypatch.setattr(huggingface_hub, "hf_hub_download", hub.download)
    monkeypatch.setenv("UNIENV_SIM_CACHE", str(tmp_path / "store"))
    monkeypatch.setenv("UNIENV_SIM_CACHE_MAX_AGE_DAYS", "0")
    monkeypatch.setenv("HF_HUB_CACHE", str(tmp_path / "hf-cache"))
    monkeypatch.delenv("HF_HUB_OFFLINE", raising=False)
    monkeypatch.delenv("UNIENV_SIM_ASSETS_STRICT", raising=False)
    monkeypatch.delenv("UNIENV_SIM_ASSETS_POLICY", raising=False)
    monkeypatch.delenv("UNIENV_SIM_ASSETS_LOCAL", raising=False)
    monkeypatch.chdir(tmp_path)
    return hub


def test_lock_selects_latest_matching_sidecar_only(fake):
    for v in ("1.1.9", "1.2.0", "1.2.11", "2.0.0", "1.3.0-rc.1"):
        _, ref = fake.version(v)
        if v == "1.2.11":
            expected = ref
    fake.version("1.4.0", yanked="bad asset")
    assert lock([f"{ID}@^1.2"]) == {f"{ID}@^1.2": expected}
    assert fake.calls == [(PUBLIC, "index.json", "main"), (PUBLIC, f"packages/{ID}/1.2.11/sidecar.json", RELEASE)]


@pytest.mark.parametrize("damage", ["archive", "file", "cached file", "external"])
def test_tampering_is_an_integrity_error(fake, monkeypatch, damage):
    archive, ref = fake.version("1.2.0", changed_file=damage == "file", external=damage == "external")
    if damage == "archive":
        data = archive.read_bytes()
        archive.write_bytes(bytes([data[0] ^ 1]) + data[1:])
    if damage == "cached file":
        path = resolve(ref).path / "model.xml"
        info = path.stat()
        path.write_bytes(b"<broken/>")  # same length as <mujoco/>
        os.utime(path, ns=(info.st_atime_ns, info.st_mtime_ns))
    if damage == "external":
        monkeypatch.setattr(store, "open_external", lambda *_: io.BytesIO(b"tampered"))
    with pytest.raises(IntegrityError, match="SHA-256 or size|SHA-256 mismatch"):
        resolve(ref, strict=damage == "cached file")
    assert (store.repo_store(PUBLIC) / ID / "1.2.0").exists() == (damage == "cached file")


@pytest.mark.parametrize("kind", ["zip-slip", "link", "unlisted"])
def test_refuse_bad_archive_entries(fake, kind):
    entry = "../escape" if kind == "zip-slip" else "extra"
    if kind == "link":
        entry = ZipInfo(entry)
        entry.create_system = 3
        entry.external_attr = (stat.S_IFLNK | 0o777) << 16
    _, ref = fake.version("1.2.0", new_entry=entry)
    with pytest.raises(IntegrityError, match="relative POSIX|regular zip-v1|unlisted archive"):
        resolve(ref)
    assert not (store.repo_store(PUBLIC) / ID / "1.2.0").exists()


def test_killed_extraction_leaves_no_version(fake, monkeypatch):
    if "fork" not in mp.get_all_start_methods():
        pytest.skip("fake Hub and process interruption exercise fork")
    _, ref = fake.version("1.2.0")
    entered = mp.get_context("fork").Event()
    copy = store._copy

    def stop(*args, **kwargs):
        copy(*args, **kwargs)
        entered.set()
        mp.get_context("fork").Event().wait()

    with monkeypatch.context() as patch:
        patch.setattr(store, "_copy", stop)
        child = mp.get_context("fork").Process(target=resolve, args=(ref,))
        child.start()
        try:
            assert entered.wait(10)
            child.kill()
        finally:
            if child.is_alive():
                child.kill()
            child.join(10)
    assert child.exitcode != 0
    assert not (store.repo_store(PUBLIC) / ID / "1.2.0").exists()
    assert resolve(ref).path.is_dir()
    assert not list((store.cache_home() / "packages/.tmp").glob("*"))


def test_install_removes_archive_and_preserves_hf_cache(fake, monkeypatch, tmp_path):
    _, ref = fake.version("1.2.0", external=True)
    cache = tmp_path / "hf-cache"
    cache.mkdir()
    (cache / "sentinel").write_bytes(b"existing HF bytes")
    calls = []

    @contextmanager
    def external(spec, path):
        calls.append((spec.rev, spec.path, path))
        yield io.BytesIO(b"external")

    monkeypatch.setattr(store, "open_external", external)
    result = resolve(ref)
    assert (result.path / "meshes/mesh.obj").read_bytes() == b"external"
    assert calls == [(REV, "upstream", "mesh.obj")]
    assert not list((tmp_path / "store").rglob("*.zip"))
    assert {p.name: p.read_bytes() for p in cache.iterdir()} == {"sentinel": b"existing HF bytes"}
    with monkeypatch.context() as patch:
        # A normal hit neither hashes the inventory nor opens externals.
        patch.setattr(store, "_hashed", lambda *_a, **_k: pytest.fail("cached hit rehashed asset bytes"))
        assert resolve(ref) == result
    path = result.path / "model.xml"
    path.write_bytes(b"changed size and mtime")
    with pytest.raises(IntegrityError, match="cannot be repaired offline"):
        resolve(ref, offline=True)
    with pytest.warns(RuntimeWarning, match="re-extracting"):
        assert resolve(ref) == result
    assert path.read_bytes() == b"<mujoco/>"
    assert not list((tmp_path / "store").rglob("*.zip"))


def test_gated_and_public_only_apply_to_each_part(fake):
    _, nc = fake.version("1.2.0", repo=NC)
    _, recipe = fake.version("0.1.0", id="robots/assembled/recipe", parts={"part": nc})
    fake.gated.add(NC)
    with pytest.raises(GatedAccessRequired, match=f"datasets/{NC}.*HF_TOKEN"):
        resolve(nc)
    fake.calls.clear()
    with pytest.raises(LicensePolicyError, match="public-only refuses nc"):
        resolve(recipe, policy=LicensePolicy(public_only=True))
    assert not any(repo == NC or file.endswith(".zip") for repo, file, _ in fake.calls)
    with pytest.MonkeyPatch.context() as monkeypatch:
        monkeypatch.setenv("UNIENV_SIM_ASSETS_POLICY", "public-only")
        with pytest.raises(LicensePolicyError):
            resolve_uri(nc, {"tier": "public"})


def test_offline_sees_complete_store_versions_only(fake, monkeypatch):
    _, ref = fake.version("1.2.0")
    actual = resolve(ref)
    fake.version("1.3.0")
    fake.calls.clear()
    monkeypatch.setenv("HF_HUB_OFFLINE", "1")
    assert resolve(f"hf://{PUBLIC}/{ID}@^1.2") == actual
    assert lock([f"{ID}@^1.2"]) == {f"{ID}@^1.2": ref}
    with pytest.raises(PackageNotFound):
        resolve(f"hf://{PUBLIC}/{ID}@1.3.0", offline=True)
    assert fake.calls == []


def test_local_root_is_read_in_place(fake, monkeypatch, tmp_path):
    root = tmp_path / "local"
    path = root / ID
    path.mkdir(parents=True)
    (path / "package.toml").write_text(f'id = "{ID}"\nversion = "1.2.2"\nkind = "object"\n[licenses]\n"**" = "MIT"\n')
    (path / "model.xml").write_bytes(b"<mujoco/>")
    (path / "manifest.json").write_bytes(encoded({"sources": {"*": "model.xml"}}))
    monkeypatch.setenv("UNIENV_SIM_ASSETS_LOCAL", str(root))
    before = sorted(path.iterdir())
    result = resolve(f"local://{ID}@^1.2")
    assert result.path == path and result.ref == f"local://{ID}@1.2.2"
    assert resolve(f"{ID}@^1.2").path == path
    assert sorted(path.iterdir()) == before and not (tmp_path / "store").exists()


def test_pre1_caret_stays_in_the_selected_minor(fake):
    _, zero = fake.version("0.3.0")
    _, patch = fake.version("0.3.2")
    fake.version("0.4.0")
    fake.version("0.9.0")
    for suffix in ("^0.3", "^0.3.1"):
        ref = f"{ID}@{suffix}"
        assert lock([ref]) == {ref: patch}
    assert not parse_ref(f"{ID}@^0.3.1").matches(Version.parse("0.3.0"))
    assert resolve(zero).version == Version.parse("0.3.0")


def test_prerelease_and_yanked_stay_exact_opt_in_for_default_and_range_lookup(fake):
    _, stable = fake.version('0.1.0')
    _, pre = fake.version('0.1.1-lod.1')
    _, yanked = fake.version('0.1.2', yanked='withdrawn')
    _, only = fake.version('0.1.1-rc.1', id='objects/test/prerelease_only')
    for candidate in (ID, f'{ID}@0.1', f'{ID}@^0.1.0'):
        assert lock([candidate]) == {candidate: stable}
    assert resolve(pre).ref == pre
    assert resolve(yanked).ref == yanked
    assert resolve(only).ref == only
    from unienv_sim_assets import PackageNotFound
    with pytest.raises(PackageNotFound):
        resolve(f'hf://{PUBLIC}/objects/test/prerelease_only')
