import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time

import pytest

from unienv_sim import Asset, ObjectSpec, SceneSpec, make_world
from unienv_sim.assets import AssetError, Sphere, read_manifest
from unienv_sim.scene.alternatives import SelectionError
from unienv_sim.assets import export_cache, cache_store as store
from unienv_sim.assets.convert import ExportResult


def package(tmp_path):
    canonical, variant = tmp_path / "canonical.urdf", tmp_path / "variant.urdf"
    canonical.write_text('<robot name="part"><link name="base"><collision><geometry><box size="1 1 1"/>'
                         '</geometry></collision></link></robot>')
    variant.write_text('<robot name="part"><link name="other"/></robot>')
    data = {"canonical": "*", "sources": {"*": canonical.name, "mujoco": {"file": variant.name, "strict": False}},
            "licenses": {"*": "CC0-1.0"}, "hashes": {canonical.name: hashlib.sha256(canonical.read_bytes()).hexdigest()}}
    path = tmp_path / "manifest.json"
    path.write_text(json.dumps(data))
    return path, data


def test_manifest_check_and_persist(tmp_path):
    path, data = package(tmp_path)
    with pytest.warns(UserWarning, match="ASSET_INCONSISTENT"):
        asset = Asset.load(tmp_path)
    assert asset.manifest.licenses == {"*": "CC0-1.0"}
    assert asset.manifest.package is None
    form = asset.to_dict()
    assert form["manifest"] == str(path) and "sources" in form
    assert {"package", "ref"}.isdisjoint(form)
    assert asset.ir.root == "base" and not asset.consistency["mujoco"].ok
    with pytest.warns(UserWarning, match="ASSET_INCONSISTENT"):
        assert Asset.from_dict(asset.to_dict()).manifest.path == path
    with pytest.raises(AssetError, match="inconsistent"):
        Asset.load(path, strict_sources={"mujoco": True})
    data["sources"]["mujoco"] = {"options": [{"file": "variant.urdf", "priority": 20, "name": "different"},
                                               {"file": "canonical.urdf", "priority": 0, "name": "portable"}]}
    path.write_text(json.dumps(data))
    ranked = read_manifest(path)
    assert ranked.sources["mujoco"].options[0].value == path.parent / "variant.urdf"
    canonical = tmp_path / "canonical.urdf"
    variant = tmp_path / "variant.urdf"
    canonical.write_text('''<robot name="part"><link name="base">
      <inertial><mass value="1"/><inertia ixx=".1" ixy="0" ixz="0" iyy=".1" iyz="0" izz=".1"/></inertial>
      <visual name="visual"><geometry><box size="1 1 1"/></geometry></visual>
      <collision name="collision"><geometry><box size="1 1 1"/></geometry></collision>
      </link></robot>''')
    box = canonical.read_text()
    sphere = box.replace('<collision name="collision"><geometry><box size="1 1 1"/>',
                         '<collision name="collision"><geometry><sphere radius=".5"/>')
    variant.write_text(sphere)
    data["hashes"][canonical.name] = hashlib.sha256(canonical.read_bytes()).hexdigest()
    del data["sources"]["mujoco"]
    data["sources"]["reference:physics"] = {"file": variant.name, "strict": False}
    path.write_text(json.dumps(data))
    world = make_world(SceneSpec(.02, objects=[ObjectSpec("part", Asset.load(path), fixed=True)]), physics="reference")
    try:
        world.freeze_scene()
        row = world.build_report()["assets"]["reference:physics"]["part"]
        assert row["canonical"]["source_path"] == str(canonical) and row["source"]["source_path"] == str(variant)
        assert [(d["rule_id"], d["category"]) for d in row["decisions"]] == [("asset.collision_variant", "approximated")]
        metrics = row["collision_variant"]["base"]
        assert metrics["canonical_hull_volume_m3"] == pytest.approx(1.)
        assert metrics["variant_hull_volume_m3"] == pytest.approx(.52, rel=.03)
        assert metrics["max_sampled_signed_distance_difference_m"] == pytest.approx(.37, abs=.02)
        assert isinstance(world.physics_assets["part"].ir.links[0].collisions[0].geometry, Sphere)
    finally:
        world.close()
    data["sources"]["reference:physics"]["strict"] = True
    path.write_text(json.dumps(data))
    with pytest.raises(SelectionError, match="geometry differs"):
        Asset.load(path).handle("reference", "physics").prepare()
    data["sources"]["reference:physics"] = {
        "options": [{"file": variant.name, "priority": 0}], "strict": False,
    }
    path.write_text(json.dumps(data))
    ranked_variant = Asset.load(path).handle("reference", "physics")
    ranked_variant.prepare()
    assert ranked_variant.provenance.to_metadata()["collision_variant"]["base"] == metrics
    assert isinstance(ranked_variant.ir.links[0].collisions[0].geometry, Sphere)
    data["sources"]["reference:physics"] = {"file": variant.name, "strict": False}
    path.write_text(json.dumps(data))
    variant.write_text(sphere.replace('<visual name="visual"><geometry><box size="1 1 1"/>',
                                      '<visual name="visual"><geometry><box size="1 1 2"/>'))
    with pytest.raises(SelectionError, match="visual geometry"):
        Asset.load(path).handle("reference", "physics").prepare()
    variant.write_text(sphere.replace('mass value="1"', 'mass value="2"'))
    with pytest.warns(UserWarning, match="ASSET_INCONSISTENT"):
        inertial_variant = Asset.load(path)
    generated = inertial_variant.handle("reference", "physics")
    generated.prepare()
    assert generated.ir.links[0].inertial.mass == 1.
    assert isinstance(generated.ir.links[0].collisions[0].geometry, Sphere)
    assert generated.consistency.ok and not generated.consistency.native_differences
    canonical.write_text("modified")
    with pytest.raises(ValueError, match="SHA-256 mismatch"):
        Asset.load(path)


@pytest.fixture
def resolver(tmp_path, monkeypatch):
    installed = tmp_path / "unienv_test_asset_resolver-1.0.dist-info"
    installed.mkdir()
    (installed / "METADATA").write_text("Name: unienv-test-asset-resolver\nVersion: 1.0\n")
    (installed / "entry_points.txt").write_text("[unienv_sim.asset_resolvers]\ntest = unienv_test_asset_resolver:resolve\n")
    (tmp_path / "unienv_test_asset_resolver.py").write_text(
        'from pathlib import Path\n'
        'calls = []\n'
        'def resolve(uri, package):\n'
        '    calls.append((uri, package))\n'
        '    return Path(__file__).parent\n')
    monkeypatch.syspath_prepend(str(tmp_path))
    yield
    sys.modules.pop("unienv_test_asset_resolver", None)


def test_asset_package_ref_scene_round_trip(tmp_path, resolver):
    path, data = package(tmp_path)
    del data["sources"]["mujoco"]
    # A published package can still name a retired physics consumer.
    data["sources"]["isaaclab:physics"] = data["sources"]["*"]
    ref = "test:part@1.0.0"
    data["package"] = {"ref": ref, "recipe": {"nested": [1, False, None]}, "library-specific": True}
    path.write_text(json.dumps(data))
    asset = Asset.load("test:part", name="authored-name")
    scene = SceneSpec(.02, objects=[ObjectSpec("part", asset)])
    document = json.dumps(scene.to_dict())
    assert str(tmp_path) not in document
    restored = SceneSpec.from_dict(json.loads(document)).objects[0].asset
    assert restored.name == asset.name == "authored-name"
    assert restored.ir.content_hash() == asset.ir.content_hash()
    assert restored.manifest.package == data["package"]
    assert restored.manifest.sources["isaaclab:physics"] == tmp_path / "canonical.urdf"
    assert restored.to_dict()["ref"] == ref
    assert restored.to_dict()["package"] == data["package"]
    from unienv_test_asset_resolver import calls

    assert calls == [("test:part", None), (ref, data["package"])]


def test_unknown_asset_scheme_lists_installed_resolvers(resolver):
    for load in (lambda: Asset.load("not-installed:part"),
                 lambda: Asset.from_dict({"ref": "not-installed:part", "package": {}})):
        with pytest.raises(AssetError, match=r"Unknown asset scheme 'not-installed'.*Installed schemes: .*\btest\b"):
            load()
    assert "unienv_test_asset_resolver" not in sys.modules


@pytest.mark.parametrize("metadata, error", [(None, "package must be an object"),
                                             ({"ref": 7}, "package.ref must be a URI with a scheme"),
                                             ({"ref": "no-scheme-ref"}, "package.ref must be a URI with a scheme")])
def test_manifest_validates_package_envelope(tmp_path, metadata, error):
    path, data = package(tmp_path)
    data["package"] = metadata
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError, match=error):
        read_manifest(path)


def test_manifest_cannot_reference_outside_package(tmp_path):
    folder = tmp_path / "pkg"
    folder.mkdir()
    path, data = package(folder)
    outside = tmp_path / "outside.urdf"
    outside.write_text("outside")
    (folder / "escape.urdf").symlink_to(outside)
    data["sources"]["mujoco"] = "escape.urdf"
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError, match="escapes the package"):
        read_manifest(path)


def test_export_version_namespace_and_lru(tmp_path, monkeypatch):
    home = tmp_path / "cache"
    monkeypatch.setenv("UNIENV_SIM_CACHE", str(home))
    monkeypatch.setenv("UNIENV_SIM_CACHE_MAX_AGE_DAYS", "0")
    assert export_cache.root() == home / "exports"
    part = tmp_path / "part.urdf"
    part.write_text('<robot name="part"><link name="base"/></robot>')
    ir = Asset.load(part).ir

    class Exporter:
        target, version = "fixture", "1"
        writes = 0

        def export(self, ir, directory, **kwargs):
            self.writes += 1
            file = directory / "payload"
            file.write_bytes(b"content")
            return ExportResult(file, (file,))

    exporter = Exporter()
    monkeypatch.setattr(export_cache, "simulator_versions", lambda backend: ("1",))
    v1 = export_cache.export_cached(ir, exporter, "render", False, backend="mujoco").path
    assert export_cache.export_cached(ir, exporter, "render", False, backend="mujoco").path == v1
    monkeypatch.setattr(export_cache, "simulator_versions", lambda backend: ("2",))
    v2 = export_cache.export_cached(ir, exporter, "render", False, backend="mujoco").path
    assert v1 != v2 and exporter.writes == 2
    os.utime(store.last_use(v1.parent), (1, 1))
    kept_bytes = store._size(v2.parent)
    assert store.prune(max_size=kept_bytes)["removed"] == 1
    assert not v1.exists() and v2.exists()


def test_stale_lock_recovery_after_process_exit(tmp_path):
    path = tmp_path / "entry.lock"
    script = '''from pathlib import Path
import os, sys
from unienv_sim.assets.cache_store import lock
with lock(Path(sys.argv[1])):
    os._exit(23)
'''
    assert subprocess.run([sys.executable, "-c", script, str(path)]).returncode == 23
    inode = path.stat().st_ino
    with store.lock(path, blocking=False) as acquired:
        assert acquired
    assert path.stat().st_ino == inode


def test_expiry_runs_in_background_once_per_day(tmp_path, monkeypatch):
    monkeypatch.setenv("UNIENV_SIM_CACHE_MAX_AGE_DAYS", "30")
    entry = tmp_path / "imports/hash/example.json"
    entry.parent.mkdir(parents=True)
    entry.write_text("{}")
    store.mark_used(entry)
    os.utime(store.last_use(entry), (1, 1))
    store.start_expiry(tmp_path)
    deadline = time.monotonic() + 3
    while entry.exists() and time.monotonic() < deadline:
        time.sleep(.01)
    assert not entry.exists()
    assert (tmp_path / ".last-sweep").exists()
    entry.write_text("{}")
    store.mark_used(entry)
    os.utime(store.last_use(entry), (1, 1))
    store.start_expiry(tmp_path)
    assert entry.exists()


def test_parallel_export_publishes_one_complete_entry(tmp_path, monkeypatch):
    monkeypatch.setenv("UNIENV_SIM_CACHE", str(tmp_path / "cache"))
    monkeypatch.setenv("UNIENV_SIM_CACHE_MAX_AGE_DAYS", "0")
    script = '''from pathlib import Path
import sys, time
from unienv_sim.assets import AssetIR, Link, ExportResult
from unienv_sim.assets.export_cache import export_cached
class Exporter:
    target, version = "fixture", "1"
    def export(self, ir, directory, **kwargs):
        with open(sys.argv[1], "ab") as count:
            count.write(b"export\\n")
        time.sleep(.15)
        file = directory / "test.data"
        file.write_bytes(b"complete")
        return ExportResult(file, (file,))
result = export_cached(AssetIR("fixture", "base", (Link("base"),), ()), Exporter(), "physics", False)
assert result.path.read_bytes() == b"complete"
'''
    count = tmp_path / "count"
    workers = [subprocess.Popen([sys.executable, "-c", script, str(count)]) for _ in range(3)]
    try:
        assert [worker.wait(timeout=30) for worker in workers] == [0, 0, 0]
    finally:
        for worker in workers:
            if worker.poll() is None:
                worker.kill()
                worker.wait()
    assert count.read_bytes() == b"export\n"


def test_consistency_cache_keeps_alias_and_authored_contents_in_key(tmp_path, monkeypatch):
    from unienv_sim.assets import _consistency

    monkeypatch.setenv("UNIENV_SIM_CACHE", str(tmp_path / "cache"))
    source = '<robot name="part"><link name="base"/></robot>'
    a, b = tmp_path / "first.urdf", tmp_path / "second.urdf"
    a.write_text(source)
    b.write_text(source)
    calls = []
    original = _consistency.compare_structure

    def compare(*args, **kwargs):
        calls.append(kwargs["physics"])
        return original(*args, **kwargs)

    monkeypatch.setattr(_consistency, "compare_structure", compare)
    refs = {"*": a, "mujoco": b, "mujoco:render": b}
    for _ in range(2):
        assert all(report.ok for report in Asset.load(refs).consistency.values())
    assert calls == [True, False]

    # A native slot pointing to the exact canonical parse has no comparison
    # work, but explicit aliases are still checked.
    assert Asset.load({"*": a, "mujoco": a}).consistency["mujoco"].ok
    assert calls == [True, False]
    with pytest.raises(AssetError, match="inconsistent"):
        Asset.load({"*": a, "mujoco": a}, body_map={"mujoco": {"base": "other"}})
    assert calls == [True, False, True]
    b.write_text(source.replace("base", "other"))
    with pytest.raises(AssetError, match="inconsistent"):
        Asset.load(refs)
    assert calls == [True, False, True, True]


def test_hosted_native_free_joint_does_not_inherit_limits(tmp_path):
    mj = pytest.importorskip("mujoco")
    from unienv_sim import ObjectSpec, SceneSpec, make_world
    from unienv_sim.conformance.scenes import initialize

    native = tmp_path / "native.xml"
    native.write_text('''<mujoco><default><joint limited="true"/></default>
        <worldbody><geom type="plane" size="1 1 .05"/>
          <body name="moving" pos="0 0 .4"><freejoint name="free"/>
            <geom type="sphere" size=".1" mass="1"/>
          </body>
        </worldbody></mujoco>''')
    (tmp_path / "manifest.json").write_text(json.dumps({"sources": {"*": "native.xml", "mujoco": "native.xml"}}))
    asset = Asset.load(tmp_path)
    world = make_world(SceneSpec(.02, objects=[ObjectSpec("part", asset, fixed=True)]), physics="mujoco")
    try:
        initialize(world)
        model = world.native[0]
        assert model.nq == 7 and model.nv == 6
        assert not model.jnt_limited.any()
        assert model.jnt_type[-1] == mj.mjtJoint.mjJNT_BALL
    finally:
        world.close()
