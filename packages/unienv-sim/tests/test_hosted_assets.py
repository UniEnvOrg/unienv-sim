import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time

import pytest

from unienv_sim import Asset
from unienv_sim.assets import AssetError, read_manifest
from unienv_sim.assets import _cache, _cache_store as store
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
    (tmp_path / "canonical.urdf").write_text("modified")
    with pytest.raises(ValueError, match="SHA-256 mismatch"):
        Asset.load(path)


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
    assert _cache.root() == home / "exports"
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
    monkeypatch.setattr(_cache, "simulator_versions", lambda backend: ("1",))
    v1 = _cache.export_cached(ir, exporter, "render", False, backend="mujoco").path
    assert _cache.export_cached(ir, exporter, "render", False, backend="mujoco").path == v1
    monkeypatch.setattr(_cache, "simulator_versions", lambda backend: ("2",))
    v2 = _cache.export_cached(ir, exporter, "render", False, backend="mujoco").path
    assert v1 != v2 and exporter.writes == 2
    os.utime(store.last_use(v1.parent), (1, 1))
    kept_bytes = store._size(v2.parent)
    assert store.prune(max_size=kept_bytes)["removed"] == 1
    assert not v1.exists() and v2.exists()


def test_stale_lock_recovery_after_process_exit(tmp_path):
    path = tmp_path / "entry.lock"
    script = '''from pathlib import Path
import os, sys
from unienv_sim.assets._cache_store import lock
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
from unienv_sim.assets._cache import export_cached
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
