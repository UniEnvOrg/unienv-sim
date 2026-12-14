"""Language lookup for locked object versions, without a Hub or asset downloads."""
import json
from hashlib import sha256

import pytest
from unienv_sim_assets import resolver, store
from unienv_sim_assets.spec import package_digest
from unienv_sim_collection.objects import language_for, load_catalog

ID = "objects/test/cup"
LOCAL = f"local://{ID}@0.1.0"
HOSTED = f"hf://{resolver.PUBLIC}/{ID}@0.1.0"
LANGUAGE = {"noun": "cup", "noun_aliases": ["mug"], "part_nouns": {"grip": "handle"},
            "language_provenance": {"source": "visual-review"}, "language_annotations": ["blue cup"]}


def _stage(root, version, metadata, *, mesh=b"mesh"):
    path = root / ID
    path.mkdir(parents=True)
    package = {"id": ID, "version": version, "licenses": {"**": "MIT"}, "metadata": {"mass": .2, **metadata}}
    manifest = {"package": {"id": ID, "version": version}, "sources": {"*": "model.xml"}}
    files = {"package.json": json.dumps(package).encode(), "manifest.json": json.dumps(manifest).encode(),
             "model.xml": b"<mujoco/>", "mesh.obj": mesh}
    for name, data in files.items():
        (path / name).write_bytes(data)
    hashes = {name: sha256(data).hexdigest() for name, data in files.items()}
    digest = package_digest(hashes)
    (path / "package.lock.json").write_text(json.dumps({"files": hashes, "digest": digest}))
    return {"tier": "public", "licenses": ["MIT"], "manifest": manifest, "digest": digest,
            "files": {name: {"size": len(files[name]), "sha256": value} for name, value in hashes.items()},
            "archives": [{"name": "package.zip", "size": 1, "sha256": "a" * 64}]}


@pytest.fixture
def pinned(tmp_path, monkeypatch):
    def unexpected(*args, **kwargs):
        pytest.fail("language lookup must not download or materialize packages")

    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("UNIENV_SIM_ASSETS_LOCAL", str(tmp_path / "old"))
    monkeypatch.setenv("UNIENV_SIM_CACHE", str(tmp_path / "cache"))
    monkeypatch.setattr(resolver, "_download", unexpected)
    monkeypatch.setattr(store, "materialize", unexpected)
    return _stage(tmp_path / "old", "0.1.0", {"language_annotations": ["cup"]})


def test_exact_language(pinned):
    expected = {"language_annotations": ["cup"], "source_version": "0.1.0", "matched": "exact"}
    assert language_for(LOCAL) == expected
    assert language_for(f"{HOSTED}#{pinned['digest']}") == expected
    assert language_for(f"{HOSTED}#sha256:" + "0" * 64) == {}


def test_local_patch_language(tmp_path, pinned):
    _stage(tmp_path / "library", "0.1.1", LANGUAGE)
    assert load_catalog("test")["cup"].noun == "cup"
    assert language_for(f"{LOCAL}#{pinned['digest']}") == {**LANGUAGE, "source_version": "0.1.1", "matched": "geometry"}
    assert language_for(f"{LOCAL}#sha256:" + "0" * 64) == {}


@pytest.mark.parametrize("version,mesh", [("0.1.1", b"changed"), ("0.2.0", b"mesh")])
def test_incompatible_patch(tmp_path, pinned, version, mesh):
    _stage(tmp_path / "library", version, LANGUAGE, mesh=mesh)
    assert language_for(LOCAL) == {}


def test_offline_sidecar_and_digest(tmp_path, pinned):
    _stage(tmp_path / "library", "0.1.1", LANGUAGE)
    ref = f"{HOSTED}#{pinned['digest']}"
    assert language_for(ref) == {}  # A local package is not a cached hosted pin.
    cached = store.repo_store(resolver.PUBLIC) / ID / "0.1.0"
    cached.mkdir(parents=True)
    (cached / store.STAMP).write_text(json.dumps({"digest": pinned["digest"]}))
    (cached / store.SIDECAR).write_text(json.dumps({"release": "abc", "sidecar": pinned}))
    assert language_for(ref) == {**LANGUAGE, "source_version": "0.1.1", "matched": "geometry"}
    assert language_for(f"{HOSTED}#sha256:" + "0" * 64) == {}


def test_online_only_requests_metadata(tmp_path, pinned, monkeypatch):
    _stage(tmp_path / "library", "0.1.1", LANGUAGE)
    monkeypatch.delenv("HF_HUB_OFFLINE", raising=False)
    row = {"release": "abc", "digest": pinned["digest"]}
    documents = {"index.json": {"schema": 1, "packages": {ID: {"0.1.0": row}}},
                 f"packages/{ID}/0.1.0/sidecar.json": pinned}
    monkeypatch.setattr(resolver, "_metadata", lambda repo, filename, *args: documents[filename])
    assert language_for(HOSTED, offline=False) == {**LANGUAGE, "source_version": "0.1.1", "matched": "geometry"}


@pytest.mark.parametrize("ref", [ID + "@0.1.0", "local://robots/test/cup@0.1.0", f"local://{ID}",
                                 f"local://{ID}@^0.1.0", f"local://{ID}@0.1", LOCAL + "#sha256:bad"])
def test_requires_exact_object_ref(ref):
    with pytest.raises(ValueError):
        language_for(ref)


def test_authored_library_package_without_manifest_is_discovered(tmp_path, monkeypatch):
    from pathlib import Path

    from unienv_sim_collection.objects import language_for, load_catalog

    source = Path(__file__).resolve().parents[3] / "library" / "objects" / "ycb"
    package = next(p for p in sorted(source.glob("*")) if (p / "package.lock.json").is_file())
    assert not (package / "manifest.json").exists()
    monkeypatch.chdir(source.parents[2])
    monkeypatch.delenv("UNIENV_SIM_ASSETS_LOCAL", raising=False)
    assert package.name in load_catalog("ycb", tier=None)
    import tomllib

    version = tomllib.loads((package / "package.toml").read_text())["version"]
    assert language_for(f"local://objects/ycb/{package.name}@{version}")["matched"] == "exact"
