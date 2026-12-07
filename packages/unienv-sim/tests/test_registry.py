from types import SimpleNamespace

import pytest
from unienv_sim import DeformableSpec, SceneSpec, make_world
from unienv_sim.plugins import (
    BACKENDS_GROUP,
    COMPONENTS_GROUP,
    BackendSpec,
    PhysicsCapabilities,
    PhysicsRole,
    registry,
)


@pytest.fixture
def entry_points(monkeypatch):
    entries, loads = {}, []
    monkeypatch.setattr(registry, "_RUNTIME", {})
    monkeypatch.delenv("UNIENV_SIM_DISABLE", raising=False)
    monkeypatch.setattr(registry.metadata, "entry_points", lambda *, group: entries.get(group, ()))

    def add(group, name, distribution, obj):
        def load():
            loads.append(distribution)
            return obj
        ep = SimpleNamespace(name=name, dist=SimpleNamespace(name=distribution), load=load)
        entries.setdefault(group, []).append(ep)
    return add, loads


def _spec(name, version=">=1,<2", components=None):
    return BackendSpec(name, {"World": version, "IMU": ">=2"},
                       physics=PhysicsRole("not_a_simulator:World", PhysicsCapabilities(), (), components or {}))


def test_duplicate_backend_names_identify_both_distributions(entry_points):
    add, loads = entry_points
    add(BACKENDS_GROUP, "one", "one-dist", _spec("one"))
    add(BACKENDS_GROUP, "one", "other-dist", _spec("one"))
    with pytest.raises(ValueError, match="one-dist.*other-dist"):
        registry.backends()
    assert loads == []


def test_contract_mismatch_and_env_disable_are_lazy(entry_points, monkeypatch):
    add, loads = entry_points
    add(BACKENDS_GROUP, "disabled", "heavy_dist", _spec("disabled"))
    add(BACKENDS_GROUP, "too_new", "future", _spec("too_new", ">=2"))
    monkeypatch.setenv("UNIENV_SIM_DISABLE", "heavy-dist")
    registry.register(_spec("runtime", components={"IMU": "must_not_import:Thing"}))
    statuses = registry.backends()
    assert not statuses["disabled"].enabled and "UNIENV_SIM_DISABLE" in statuses["disabled"].reason
    assert not statuses["too_new"].enabled and "World contract" in statuses["too_new"].reason
    assert statuses["runtime"].enabled and statuses["runtime"].distribution == "unregistered"
    with pytest.raises(ValueError, match="IMU contract"):
        registry.resolve_component("runtime", "IMU")
    assert "heavy_dist" not in loads


def test_component_ambiguity_and_explicit_selection(entry_points, monkeypatch, tmp_path):
    add, loads = entry_points
    registry.register(_spec("demo"))
    monkeypatch.chdir(tmp_path)
    add(COMPONENTS_GROUP, "demo:Feature", "alpha", str)
    add(COMPONENTS_GROUP, "demo:Feature", "beta", int)
    with pytest.raises(ValueError, match="alpha, beta"):
        registry.resolve_component("demo", "Feature")
    assert loads == []
    assert registry.resolve_component("demo", "Feature", impl="beta") is int
    (tmp_path / "unienv_sim.toml").write_text('[components]\n"demo:Feature" = "alpha"\n')
    assert registry.resolve_component("demo", "Feature") is str


def test_capability_guard_runs_before_implementation_import(entry_points):
    registry.register(_spec("demo"))
    scene = SceneSpec(.1, deformables=[DeformableSpec("fabric", "cloth", "not_a_file")])
    # Both the backend implementation and the asset file are intentionally absent.
    with pytest.raises(ValueError, match="demo.*cloth.*fabric"):
        make_world(scene, physics="demo").freeze_scene()


def test_refresh_installed_metadata_and_keep_runtime_choices_live(entry_points, monkeypatch):
    from unienv_sim.plugins import refresh_plugins

    add, loads = entry_points
    add(BACKENDS_GROUP, "first", "first-dist", _spec("first"))
    registry.backends().clear()
    assert registry.get_backend("first").name == "first"
    monkeypatch.setenv("UNIENV_SIM_DISABLE", "first-dist")
    loads.clear()
    assert not registry.backends()["first"].enabled and loads == []
    add(BACKENDS_GROUP, "second", "second-dist", _spec("second"))
    assert "second" not in registry.backends()
    refresh_plugins()
    assert registry.get_backend("second").name == "second"


def test_distribution_changes_are_detected_without_refresh(tmp_path, monkeypatch):
    import shutil

    from unienv_sim.plugins._metadata import installed_entries, installed_version

    monkeypatch.syspath_prepend(str(tmp_path))
    package = "unienv-perf-test-plugin"
    group = "unienv_sim.test.live_install"

    def install(version, entry):
        path = tmp_path / f"unienv_perf_test_plugin-{version}.dist-info"
        path.mkdir()
        (path / "METADATA").write_text(f"Name: {package}\nVersion: {version}\n")
        (path / "entry_points.txt").write_text(f"[{group}]\n{entry} = unittest:TestCase\n")
        return path

    assert installed_version(package) is None and installed_entries(group) == ()
    first = install("1.0", "first")
    assert installed_version(package) == "1.0"
    assert [ep.name for ep in installed_entries(group)] == ["first"]
    shutil.rmtree(first)
    second = install("2.0", "second")
    assert installed_version(package) == "2.0"
    assert [ep.name for ep in installed_entries(group)] == ["second"]
    shutil.rmtree(second)
    assert installed_version(package) is None and installed_entries(group) == ()


def test_unrelated_cwd_and_script_directory_churn_keeps_cached_discovery(tmp_path, monkeypatch):
    from unienv_sim.plugins._metadata import installed_entries

    cwd, scripts = (tmp_path / name for name in ('cwd', 'scripts'))
    cwd.mkdir()
    scripts.mkdir()
    monkeypatch.chdir(cwd)
    monkeypatch.syspath_prepend('')
    monkeypatch.syspath_prepend(str(scripts))
    scans = []

    def discover(*, group):
        scans.append(group)
        return ()

    installed_entries('test.churn', source=discover)
    for directory in (cwd, scripts):
        (directory / 'out.json').touch()
        installed_entries('test.churn', source=discover)
        (directory / 'out.json').unlink()
        installed_entries('test.churn', source=discover)
    assert scans == ['test.churn']


def test_project_config_edits_are_shared_by_placement_and_components(monkeypatch, tmp_path):
    from unienv_sim.plugins.registry import configured_implementation
    from unienv_sim.remote.launch import by_backend

    monkeypatch.chdir(tmp_path)
    cfg = tmp_path / 'unienv_sim.toml'
    for port, component in [(7001, 'first'), (7002, 'next')]:
        cfg.write_text(f'[hosting.reference]\naddress = "tcp://127.0.0.1:{port}"\n'
                       f'[components]\n"reference:Contact" = "{component}"\n')
        assert by_backend('reference', None).address.endswith(f':{port}')
        assert configured_implementation('reference:Contact') == component


def test_provider_helpers_filter_disabled_and_do_not_load_until_selected(entry_points, monkeypatch):
    add, loads = entry_points
    registry.register(_spec("demo"))
    add(COMPONENTS_GROUP, "demo:JointState", "one-dist", str)
    add(COMPONENTS_GROUP, "demo:JointState", "off-dist", int)
    add(COMPONENTS_GROUP, "demo:other", "irrelevant", float)
    monkeypatch.setenv("UNIENV_SIM_DISABLE", "off-dist")
    candidates = [(dist, load) for _, dist, load in registry.plugin_entries(COMPONENTS_GROUP, "demo:JointState")]
    assert [name for name, _ in candidates] == ["one-dist"] and not loads
    assert registry.select_provider("unprovided", [], None) is None
    with pytest.raises(ValueError, match="No enabled provider"):
        registry.select_provider("demo:JointState", candidates, "off-dist")
    assert registry.node_override_provider("demo", "JointState", impl="generic") == ("generic", None)
    assert not loads
    assert registry.node_override_provider("demo", "JointState", impl="one_dist") == ("one-dist", str)
    assert loads == ["one-dist"]


@pytest.mark.parametrize("version, supported", [("<2", True), (">=2", False), ("not a range", False), (None, False)])
def test_supports_component_contract(version, supported):
    assert registry.supports_component_contract(_spec("example", version), "World") is supported


@pytest.mark.parametrize("backend", [None, "reference"])
def test_parity_rules_cli_prints_sorted_named_catalogue(backend, monkeypatch, capsys):
    import sys

    from unienv_sim.__main__ import main
    from unienv_sim.plugins.parity import parity_rule_catalog

    args = ["parity-rules"] if backend is None else ["parity-rules", "--backend", backend]
    monkeypatch.setattr(sys, "argv", ["unienv_sim", *args])
    main()
    rows = [line.split("\t") for line in capsys.readouterr().out.splitlines()]
    expected = parity_rule_catalog(*(() if backend is None else (backend,)))
    assert rows and [row[0] for row in rows] == sorted(expected)
    assert all((category, action) == (expected[key].category, expected[key].action) for key, category, action in rows)
