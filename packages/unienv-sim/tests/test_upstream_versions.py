from dataclasses import replace
import json
from types import SimpleNamespace
from importlib.metadata import PackageNotFoundError, version

import pytest

from unienv_sim import CameraSpec, HostConfig, Intrinsics, SceneSpec, make_world
from unienv_sim._reference.spec import BACKEND, CAMERA
from unienv_sim.plugins import BackendSpec, registry
from unienv_sim.plugins import upstream


def test_version_report_normalizes_versions_and_skips_missing_optional_packages(monkeypatch):
    spec = BackendSpec("demo", {}, verified_with={"checked": "1.4.0", "changed": "2.0", "optional": "3"})

    def installed(name):
        if name == "optional":
            raise PackageNotFoundError(name)
        return {"checked": "1.4", "changed": "1.9"}[name]

    monkeypatch.setattr(upstream, "version", installed)
    rows = upstream.version_report(spec)
    assert rows["demo"]["installed"] == {"checked": "1.4", "changed": "1.9", "optional": None}
    assert upstream.version_warnings(rows) == [
        "demo: changed verified range 2.0, installed 1.9; run the parity rescan per docs/backends/upstream/demo.yaml"]


def test_build_report_includes_active_local_physics_and_split_render_specs(monkeypatch):
    # Reference instances exercise composition without importing either simulator.
    camera = CameraSpec("cam", (8, 6), Intrinsics(8, 8, 4, 3), outputs={"rgb": "reference-camera.flat"})
    fake_physics, fake_renderer = (replace(spec, verified_with={pkg: "1"})
                                   for spec, pkg in ((BACKEND, "physics-lib"), (CAMERA, "renderer-lib")))
    discovered = {s.name: SimpleNamespace(spec=s, enabled=True) for s in (fake_physics, fake_renderer)}
    monkeypatch.setattr(registry, "backends", lambda: discovered)
    monkeypatch.setattr(upstream, "version", lambda _: "2")
    world = make_world(SceneSpec(.02, cameras=[camera]), physics="reference", render="reference-camera")
    world.freeze_scene()
    try:
        report = json.loads(json.dumps(world.build_report()))
        assert set(report["upstream_versions"]) == {"reference", "reference-camera"}
        assert len(report["warnings"]) == 2
        assert "renderer-lib verified range 1, installed 2" in report["warnings"][1]
    finally:
        world.close()


@pytest.mark.hosting
def test_hosted_world_uses_host_distribution_metadata(monkeypatch):
    pytest.importorskip("mujoco")
    host_version = version("mujoco")
    # Pretend a different package is installed locally without changing the
    # environment of the real subprocess that owns the simulator.
    monkeypatch.setattr(upstream, "version", lambda _: pytest.fail("must not read client metadata"))
    world = make_world(SceneSpec(.02), physics="mujoco", physics_host=HostConfig())
    try:
        world.freeze_scene()
        row = world.build_report()["upstream_versions"]["mujoco"]
        assert row["installed"] == {"mujoco": host_version}
        assert "mujoco" in row["verified_with"]
    finally:
        world.close()


@pytest.mark.parametrize(("installed", "spec", "matches"), [
    ("4.1", "4.1.0", True), ("4.2", "4.1.0", False),
    ("4.2.1", ">=4.1.0,<4.3", True), ("4.3", ">=4.1.0,<4.3", False),
    ("vendor-build", "vendor-build", True), ("vendor-build", ">=4.1", False),
])
def test_satisfies(installed, spec, matches):
    assert upstream.satisfies(installed, spec) is matches


def test_hosted_range_advisory():
    spec = BackendSpec("demo", {}, verified_with={"lib": ">=1,<2"})
    assert not upstream.version_warnings(upstream.version_report(spec, ["lib==1.9"]))
    assert "verified range >=1,<2, installed 2" in upstream.version_warnings(
        upstream.version_report(spec, ["lib==2"]))[0]
