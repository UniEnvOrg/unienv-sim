import importlib.util
import json
import os
import signal
from pathlib import Path
import sys

import pytest


scripts = Path(__file__).resolve().parents[1]
with pytest.MonkeyPatch.context() as setup:
    setup.syspath_prepend(str(scripts))
    adapter_modules = {name for name in sys.modules if name.startswith("unienv_sim_mujoco")}
    import nightly_gpu
    assert {name for name in sys.modules if name.startswith("unienv_sim_mujoco")} == adapter_modules

    spec = importlib.util.spec_from_file_location("nightly", scripts / "nightly.py")
    nightly = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(nightly)


@pytest.fixture(autouse=True)
def interpreter_config(monkeypatch, tmp_path):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    config = tmp_path / "unienv-sim/nightly.toml"
    config.parent.mkdir()
    config.write_text("[python]\n" + "".join(f"{name} = {json.dumps(sys.executable)}\n" for name in nightly.BACKENDS))


def test_requires_config_or_explicit_interpreter(tmp_path, capsys):
    missing = ["--config", str(tmp_path / "missing.toml"), "--backend", "mujoco", "--plan"]
    with pytest.raises(SystemExit, match="2"):
        nightly.main(missing)
    assert "Missing Python interpreters for mujoco" in capsys.readouterr().err
    assert nightly.main([*missing, "--python", f"mujoco={sys.executable}"]) == 0
    assert json.loads(capsys.readouterr().out)["interpreters"] == {"mujoco": sys.executable}


FLOORS = nightly.load_json(nightly.ROOT / "baselines/drift.json")["floors"]

def rows(values, candidate="mjx", metric="box.root_translation_m"):
    return [{"anchor": "mujoco", "candidate": candidate, "scene": scene,
             "metrics": {metric: {"rms": values[0], "max_abs": values[1]}}} for scene in sorted(nightly.DRIFT_SCENES)]


def test_drift_at_exactly_ten_percent_is_regression():
    baseline = nightly.drift_index(rows((.2, .3)), FLOORS)
    checks = nightly.check_drift("mjx", rows((.21999, .33)), baseline, FLOORS)
    assert checks["status"] == "regressed"
    assert len(checks["regressions"]) == 2
    assert all(entry["metric"].endswith("/max_abs") for entry in checks["regressions"])


def test_sub_floor_noise_is_ignored_but_above_floor_is_not():
    baseline = nightly.drift_index(rows((0., 0.)), FLOORS)
    assert nightly.check_drift("mjx", rows((1e-15, .99e-6)), baseline, FLOORS)["status"] == "passed"
    assert nightly.check_drift("mjx", rows((1e-6, 1.01e-6)), baseline, FLOORS)["status"] == "regressed"


def test_missing_new_metric_is_pending_but_lost_metrics_fail():
    assert nightly.check_drift("mjx", rows((.1, .1)), {}, FLOORS)["status"] == "pending"
    baseline = nightly.drift_index(rows((.1, .1)), FLOORS)
    with pytest.raises(ValueError, match="baseline metrics missing"):
        nightly.check_drift("mjx", rows((.1, .1), metric="arm.joint_position_rad"), baseline, FLOORS)
    with pytest.raises(ValueError, match="expected"):
        nightly.check_drift("mjx", rows((.1, .1))[:1], baseline, FLOORS)
    with pytest.raises(ValueError, match="Duplicate drift result"):
        nightly.drift_index(rows((.1, .1)) * 2, FLOORS)
    with pytest.raises(ValueError, match="invalid metric"):
        nightly.drift_index(rows((float("inf"), .1)), FLOORS)


def test_tiers_depend_on_evidence():
    green, red = {"status": "passed"}, {"status": "failed"}
    clean = dict(green, skips=[])
    documented = dict(green, skips=[{"test": "projection", "reason": "no renderer"}])
    unexplained = dict(green, skips=[{"test": "projection", "reason": None}])
    assert nightly.classify(clean, green, [green]) == "verified"
    assert nightly.classify(clean, {"status": "not_applicable"}, [green]) == "verified"
    assert nightly.classify(documented, green, [green]) == "best effort"
    assert nightly.classify(clean, {"status": "pending"}, [green]) == "best effort"
    assert nightly.classify(clean, green, [red]) == "experimental"
    assert nightly.classify(clean, {"status": "regressed"}, [green]) == "experimental"
    assert nightly.classify(unexplained, green, [green]) == "experimental"


def test_rejects_success_exit_if_kit_report_failed(tmp_path):
    path = tmp_path / "report.json"
    report = {"schema_version": 1, "exit_code": 1, "results": [{"outcome": "failed", "id": "test"}],
              "counts": {"failed": 1}, "collection_errors": [], "discovery_error": None,
              "backends": {"ovphysx": {"enabled": True}}}
    nightly.write_json(path, report)
    job = {"status": "passed", "returncode": 0}
    assert nightly.conformance_report("ovphysx", path, job) == report
    assert job["status"] == "failed"


def test_overlay_carries_all_entry_point_groups(tmp_path, monkeypatch):
    group = "unienv_sim.native_elements"
    paths = nightly.source_overlay(tmp_path / "metadata")
    from importlib.metadata import distributions

    installed = {d.metadata["Name"]: d for d in distributions(path=[str(paths[0])])}
    handlers = {e.name for e in installed["unienv-sim-isaaclab"].entry_points if e.group == group}
    assert handlers == {"isaaclab-newton.sensor", "ovphysx.sensor"}


def test_execute_records_timeout_and_defers_busy_gpu(tmp_path, monkeypatch):
    args = nightly.parse_args(["--job-timeout", ".1"])
    waiting = []

    def blocked(*_, **kw):
        waiting.append(True)
        raise nightly.Deferred("GPU busy")

    monkeypatch.setattr(nightly, "admit", blocked)
    command = [sys.executable, "-c", "import time; time.sleep(30)"]
    never = nightly.execute("busy", command, tmp_path, {}, args, gpu=nightly.need("mujoco"))
    assert waiting and never["status"] == "deferred" and "GPU busy" in never["reason"]
    timed = nightly.execute("timeout", command, tmp_path, {}, args)
    assert timed["status"] == "failed" and "timed out" in timed["reason"]


def test_native_abort_keeps_diagnostics_in_pytest_job_log(tmp_path):
    probe = tmp_path / "test_native_abort.py"
    probe.write_text("import os, resource\n"
                     "def test_abort():\n"
                     "    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))\n"
                     "    os.write(2, b'native stderr before abort\\n')\n"
                     "    os.abort()\n", encoding="utf-8")
    args = nightly.parse_args([])
    env = {**os.environ, "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1", "PYTEST_ADDOPTS": ""}
    job = nightly.execute("native-abort", [sys.executable, "-m", "pytest", "-v", "--capture=no", probe],
                          tmp_path, env, args)
    assert job["status"] == "failed" and job["returncode"] == -signal.SIGABRT
    assert job["signal"] == "SIGABRT" and job["reason"] == "exit -6 (SIGABRT)"
    log = (tmp_path / job["log"]).read_text()
    assert "native stderr before abort" in log
    assert "Fatal Python error: Aborted" in log and "in test_abort" in log
    assert "[nightly] native-abort: exit -6 (SIGABRT)" in log


def test_plan_starts_no_simulator(tmp_path, capsys):
    assert nightly.main(["--plan", "--output-dir", str(tmp_path / "absent")]) == 0
    plan = json.loads(capsys.readouterr().out)
    assert set(plan["interpreters"]) == set(nightly.BACKENDS)
    assert set(plan["gpu"]["pinned_to_gpu0"]) == {"genesis"}
    assert plan["gpu"]["pairing_roles_pinned_to_gpu0"] == []
    assert not (tmp_path / "absent").exists()


def test_ovphysx_plan_supports_explicit_interpreter_or_deferral(tmp_path, capsys):
    config = tmp_path / "unienv-sim/nightly.toml"
    config.write_text(f"[python]\nmujoco = {json.dumps(sys.executable)}\n")
    command = ["--backend", "ovphysx", "--plan", "--output-dir", str(tmp_path / "absent")]
    assert nightly.main(command) == 0
    plan = json.loads(capsys.readouterr().out)
    assert plan["backends"] == ["ovphysx"] and "ovphysx" not in plan["interpreters"]
    assert "no [python].ovphysx interpreter" in plan["unconfigured"]["ovphysx"]
    assert nightly.main([*command, "--python", f"ovphysx={sys.executable}"]) == 0
    plan = json.loads(capsys.readouterr().out)
    assert plan["interpreters"]["ovphysx"] == sys.executable and not plan["unconfigured"]
    assert plan["gpu"]["needs_mib"]["ovphysx"] == 10240
    assert "ovphysx" not in plan["gpu"]["pinned_to_gpu0"]
    assert not (tmp_path / "absent").exists()


def test_configured_ovphysx_dispatches_suite_and_native_audit(tmp_path, monkeypatch):
    python = tmp_path / "ov-python"
    python.symlink_to(sys.executable)
    args = nightly.parse_args(["--backend", "ovphysx", "--python", f"ovphysx={python}"])
    spec = {"physics": True, "physics_devices": ["cuda"]}
    seen = []

    def execute(name, command, cwd, env, args, *, gpu):
        assert command[0] == python and cwd == tmp_path and gpu == nightly.need("ovphysx")
        assert command[command.index("--backend" if name == "ovphysx" else "--backends") + 1] == "ovphysx"
        seen.append(name)
        return {"name": name, "status": "deferred", "reason": "busy"}

    monkeypatch.setattr(nightly, "execute", execute)
    suites, raw = nightly.run_suites(tmp_path, args, {}, ["ovphysx"], {"ovphysx": spec}, sys.executable,
                                     "source", {}, {})
    assert suites["ovphysx"]["status"] == "deferred" and raw["ovphysx"] is None
    asset = nightly.loaded_asset_job(tmp_path, {}, args, "ovphysx", spec, [])
    assert asset["status"] == "deferred" and seen == ["ovphysx", "asset-loaded-ovphysx"]


def test_missing_report_does_not_hide_admission_failure(tmp_path):
    job = {"status": "failed", "reason": "GPU admission: nvidia-smi not found"}
    assert nightly.conformance_report("ovphysx", tmp_path / "no-report.json", job) is None
    assert job["reason"] == "GPU admission: nvidia-smi not found"


def test_required_renderer_cannot_hide_in_skips(tmp_path):
    path = tmp_path / "mujoco.json"
    report = {"schema_version": 1, "exit_code": 0, "results": [{"outcome": "passed", "id": "physics"}],
              "counts": {"passed": 1}, "collection_errors": [], "discovery_error": None,
              "backends": {"mujoco": {"enabled": True, "spec": {"render": {"capabilities": {"renderers": ["gl"]}}}}}}
    nightly.write_json(path, report)
    job = {"status": "passed"}
    nightly.conformance_report("mujoco", path, job)
    assert job["status"] == "failed" and "no passing projection" in job["reason"]


@pytest.mark.parametrize("backend,required", [("mjwarp", ["raytrace"]), ("isaaclab-newton", ["ovrtx", "warp"])])
@pytest.mark.parametrize("case", ["missing_dependency", "unapproved", "wrong_module", "no_reason", "omitted",
                                  "probed_passed", "probed_skipped", "probed_and_excluded"])
def test_optional_renderer_projection_gate(tmp_path, backend, required, case):
    cap = {"renderers": [*required, "optix"], "optional_renderer_dependencies": {"optix": "warp_optix"}}
    unavailable = {"reason": "optional_dependency_unavailable", "dependency": "warp_optix"}
    excluded = {"optix": unavailable}
    probed = required.copy()
    if case == "unapproved":
        excluded[probed.pop(0)] = unavailable  # neither raytrace nor OVRTX is optional
    elif case == "wrong_module":
        unavailable["dependency"] = "other_module"
    elif case == "no_reason":
        del unavailable["reason"]
    elif case == "omitted":
        excluded.clear()
    elif case.startswith("probed_"):
        probed.append("optix")
        if case != "probed_and_excluded":
            excluded.clear()
    paths = [{"renderer": f"{backend}.{variant}", "render_device": "nvidia:cuda",
              "outcome": "skipped" if variant == "optix" and case != "probed_passed" else "passed"}
             for variant in probed]
    entry = {"enabled": True, "spec": {"render": {"capabilities": cap}},
             "renderer_probes": {"probed": probed, "excluded": excluded}}
    report = {"schema_version": 1, "exit_code": 0, "results": [{"outcome": "passed", "id": "physics"}],
              "counts": {"passed": 1}, "collection_errors": [], "discovery_error": None,
              "backends": {backend: entry}, "graphics_paths": paths}
    path = tmp_path / f"{backend}.json"
    nightly.write_json(path, report)
    job = {"status": "passed"}
    nightly.conformance_report(backend, path, job, require_gpu=True)
    if case in {"missing_dependency", "probed_passed"}:
        assert job["status"] == "passed", job
    else:
        assert job["status"] == "failed"
        reason = "no passing projection" if case in {"omitted", "probed_skipped"} else "unapproved projection exclusion"
        assert reason in job["reason"]


def test_relative_admission_prefers_primary_then_falls_back(monkeypatch):
    primary = nightly_gpu.GPU(0, "GPU-first", "RTX PRO 6000", "0x2BB410DE", 13312, 40)
    spare = nightly_gpu.GPU(1, "GPU-second", "RTX 3080", "0x220610DE", 16384, 2)
    monkeypatch.setattr(nightly_gpu, "probe", lambda **_: {0: primary, 1: spare})
    args = dict(preferred=0, fallbacks=(1,), threshold=50, timeout=.1, poll=.01)
    assert nightly_gpu.admit(nightly.need("genesis"), **args)[0] == primary
    assert nightly_gpu.admit(nightly.need("genesis", "mujoco"), **args)[0] == spare
    assert nightly_gpu.admit(nightly.need("mjwarp"), **{**args, "threshold": 39})[0] == spare


def test_genesis_suite_pins_gpu0_without_pinning_split_pairings(monkeypatch):
    primary = nightly_gpu.GPU(0, "GPU-first", "RTX PRO 6000", "0x2BB410DE", 21000, 10)
    spare = nightly_gpu.GPU(1, "GPU-second", "RTX 3080", "0x220610DE", 18000, 2)
    monkeypatch.setattr(nightly_gpu, "probe", lambda **_: {0: primary, 1: spare})
    args = dict(preferred=1, fallbacks=(0,), threshold=50, timeout=.1, poll=.01)
    assert nightly_gpu.admit(nightly.SUITE_NEEDS["genesis"], **args)[0] == primary
    assert nightly_gpu.admit(nightly.need("genesis", "mujoco"), **args)[0] == spare


def test_gpu_selection_is_passed_to_child(tmp_path, monkeypatch):
    spare = nightly_gpu.GPU(1, "GPU-second", "RTX 3080", "0x220610DE", 16000, 2)
    monkeypatch.setattr(nightly, "admit", lambda *_, **__: (spare, 1.25))
    program = "import json, os; print(json.dumps([os.environ[k] for k in " \
              "('CUDA_VISIBLE_DEVICES', 'MUJOCO_EGL_DEVICE_ID', 'EGL_DEVICE_ID')]))"
    job = nightly.execute("selected", [sys.executable, "-c", program], tmp_path, {}, nightly.parse_args([]),
                          gpu=nightly.need("mjwarp"))
    assert job["status"] == "passed" and job["gpu"] == 1 and job["wait_seconds"] == 1.25
    assert job["admission"] == {"free_mib": 16000, "utilization": 2}
    assert json.loads((tmp_path / job["log"]).read_text()) == ["GPU-second", "0", "1"]


def test_gpu_telemetry_ignores_devices_with_unavailable_counters(monkeypatch):
    seen = []

    def smi(command, *, timeout, text):
        seen.append((command, timeout, text))
        return '0, GPU-first, "GPU, primary", 0x2BB410DE, 12288, 25\n1, GPU-next, GPU second, 0x220610DE, N/A, 3\n'

    monkeypatch.setattr(nightly_gpu.subprocess, "check_output", smi)
    rows = nightly_gpu.probe(timeout=2.)
    assert set(rows) == {0} and rows[0].name == "GPU, primary" and rows[0].free_mib == 12288
    assert seen[0][0][0] == "nvidia-smi" and seen[0][1:] == (2., True)


def test_deferred_full_run_preserves_snapshot_and_is_not_a_failure(tmp_path, monkeypatch, capsys):
    config = tmp_path / "unienv-sim/nightly.toml"
    config.write_text("[python]\n" + "".join(f"{name} = {json.dumps(sys.executable)}\n"
                       for name in nightly.BACKENDS if name != "ovphysx"))
    args = nightly.parse_args(["--reports-dir", str(tmp_path / "support"), "--pair", "mujoco=ovphysx.ovrtx"])
    directory = tmp_path / "run"
    directory.mkdir()
    args.reports_dir.mkdir()
    snapshot = args.reports_dir / "isaaclab-newton.json"
    snapshot.write_text("previous evidence")
    specs = {name: {"physics": name != "blender", "renderers": [], "verified_with": {name: "1"}}
             for name in nightly.BACKENDS}
    for physics, selection in args.pairs:
        renderer, variant = selection.split(".")
        specs[renderer]["renderers"].append(variant)
    monkeypatch.setattr(nightly, "full_specs", lambda *_: specs)
    loaded = {"name": "asset-loaded-mjx", "status": "deferred", "reason": "busy", "backend": "mjx",
              "log": "asset-loaded-mjx.log", "seconds": 0., "wait_seconds": 60.}
    monkeypatch.setattr(nightly, "run_assets", lambda *a: [
        loaded, nightly.loaded_asset_job(directory, a[2], args, "ovphysx", specs["ovphysx"], [])])
    advisory = "mujoco: mujoco 1 → 2; new release → rescan docs/backends/upstream/mujoco.yaml"

    def check_upstream(directory, python, env, discovered):
        assert discovered == specs
        return [advisory]

    monkeypatch.setattr(nightly, "upstream_advisories", check_upstream)

    def defer(name, command, cwd, env, args, *, gpu=None):
        assert "ovphysx" not in name  # No child is started for an unconfigured interpreter.
        return {"name": name, "status": "deferred", "reason": "busy", "log": f"{name}.log",
                "seconds": 0., "wait_seconds": 60.}

    monkeypatch.setattr(nightly, "execute", defer)
    assert nightly.run(args, directory) == 0
    outcome = nightly.load_json(directory / "summary.json")
    assert outcome["status"] == "deferred" and not outcome["failures"] and not outcome["regressions"]
    assert outcome["backends"]["isaaclab-newton"]["drift"]["status"] == "deferred"
    assert outcome["backends"]["ovphysx"]["drift"]["status"] == "deferred"
    assert outcome["backends"]["ovphysx"]["checks"]["asset-loaded-ovphysx"] == "deferred"
    assert next(job for job in outcome["pairings"] if job["renderer"] == "ovphysx.ovrtx")["status"] == "deferred"
    assert "no [python].ovphysx interpreter" in (directory / "ovphysx.log").read_text()
    assert outcome["backends"]["mjx"]["checks"][loaded["name"]] == "deferred"
    assert loaded["name"] not in outcome["backends"]["isaaclab-newton"]["checks"]
    assert outcome["upstream_advisories"] == [advisory]
    assert f"## Upstream releases (advisory)\n\n- {advisory}" in (directory / "summary.md").read_text()
    assert snapshot.read_text() == "previous evidence" and len(list(args.reports_dir.iterdir())) == 1
    assert "DEFERRED nightly" in capsys.readouterr().out


@pytest.mark.parametrize("backend", ["blender", "ovphysx"])
def test_publish_keeps_package_evidence_out_of_full_kit_counts(tmp_path, backend):
    from unienv_sim.conformance.parity_evidence import complete_report

    path = tmp_path / f"{backend}.json"
    package = {"id": "tests/test_pixels.py::test_rect_disk_flux_and_size", "outcome": "passed"}
    if backend == "blender":  # Legacy mixed report; OvPhysX has no previous file.
        removed = {"id": "test_removed.py::test_old", "outcome": "passed"}
        nightly.write_json(path, {"source_revision": "old", "results": [package, removed]})
    job = {"timestamp": "now", "source_commit": "new", "status": "passed", "tier": "best effort",
           "drift": {"status": "passed"}, "checks": {}}
    raw = {"schema_version": 1, "exit_code": 0, "backends": {backend: {"enabled": True}},
           "verification": {"full_kit": True, "backend_names": [backend], "collected": 2},
           "counts": {"passed": 2}, "results": [
               {"id": f"test_world.py::test_{i}", "backend": backend, "outcome": "passed"} for i in range(2)]}
    for _ in range(2):  # Preserve the archive exactly once across publications.
        nightly.publish(tmp_path, {backend: job}, {backend: raw}, [], "now")
        report = nightly.load_json(path)
        assert complete_report(report, backend)
        assert report["results"] == raw["results"]
        if backend == "blender":
            assert report["package_results"] == [dict(package, source_commit="old", environment={})]
        else:
            assert "package_results" not in report


def test_publish_scrubs_final_reports_without_changing_private_results(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", "/srv/staff/a.user")
    monkeypatch.setenv("CONDA_PREFIX", "/opt/conda/envs/lab")
    monkeypatch.setenv("UNIENV_SIM_CACHE", "/mnt/local-cache")
    monkeypatch.setattr(nightly.getpass, "getuser", lambda: "a.user")
    path = tmp_path / "mjwarp.json"
    nightly.write_json(path, {
        "environment": {"anchor_python": "~/.local/envs/lab/bin/python"},
        "results": [{"id": "tests/old", "outcome": "passed", "path": "build/private/tmp/pytest-of-old/pytest-2/a"}],
        "supplemental_probes": {"old": {"path": "/home/other/.cache/assets/test.obj"}},
    })
    job = {"timestamp": "now", "source_commit": "abc", "status": "passed", "tier": "verified",
           "drift": {"status": "passed"}, "checks": {"asset": "passed"}}
    raw = {"mjwarp": {"counts": {"passed": 1}, "results": [{
        "id": "tests/current", "outcome": "passed", "seconds": 0.125,
        "message": "a.user: ('/srv/staff/a.user/.cache/x', '/tmp/pytest-of-a.user/pytest-3/test_a/f.xml')",
        "paths": [f"{nightly.ROOT}/packages/test.py", "/opt/conda/envs/lab/bin/python", "/mnt/local-cache/exports/x"],
    }]}}
    pair = {"physics": "mjwarp", "renderer": "test", "status": "failed", "deformable_reason": "/tmp/job/cache/x"}
    private = json.dumps((raw, job, pair))
    nightly.publish(tmp_path, {"mjwarp": job}, raw, [pair], "now")
    report = nightly.load_json(path)
    current, = report["results"]
    carried, = report["package_results"]
    assert current["message"] == "<user>: ('<home>/.cache/x', '<tmp>/pytest-3/test_a/f.xml')"
    assert current["paths"] == ["packages/test.py", "<env>/bin/python", "<cache>/exports/x"]
    assert current["seconds"] == 0.125 and report["counts"] == {"passed": 1}
    assert carried["path"] == "<tmp>/pytest-2/a"
    assert carried["environment"]["anchor_python"] == "<home>/.local/envs/lab/bin/python"
    assert report["supplemental_probes"]["old"]["path"] == "<home>/.cache/assets/test.obj"
    pairs = nightly.load_json(tmp_path / "nightly-pairings.json")
    assert pairs["pairs"][0]["deformable_reason"] == "<tmp>/job/cache/x"
    assert nightly.scrub_report(report) == report
    assert json.dumps((raw, job, pair)) == private


def test_scrub_preserves_nonlocal_paths_and_identifiers(monkeypatch):
    monkeypatch.setattr(nightly.getpass, "getuser", lambda: "a.user")
    data = ["https://example.org/tmp/asset", "assets/home/name/file", "/World/tmp/body", "robot/link[@name='base']",
            "aXuser", "a.users", "data.user", "<home>/.cache/x", "<tmp>/pytest-1/x", 5, True, None]
    assert nightly.scrub_report(data) == data


def test_release_check_receives_spec_versions_and_timeout_is_advisory(tmp_path, monkeypatch):
    specs = {"mujoco": {"physics": True, "verified_with": {"mujoco": "4.0.1"}},
             "blender": {"physics": False, "verified_with": {"bpy": "5.2.0"}}}

    def check_output(command, *, input, cwd, env, text, timeout, stderr):
        assert json.loads(input) == {name: row["verified_with"] for name, row in specs.items()}
        assert command[0] == sys.executable and "from upstream_releases import release_check_lines" in command[2]
        assert cwd == tmp_path and "PYTHONPATH" in env and text and 0 < timeout <= 30
        raise nightly.subprocess.TimeoutExpired(sys.executable, timeout)

    monkeypatch.setattr(nightly.subprocess, "check_output", check_output)
    lines = nightly.upstream_advisories(tmp_path, sys.executable, {"PYTHONPATH": ""}, specs)
    assert len(lines) == 1 and "Upstream release check unavailable" in lines[0] and "timed out" in lines[0]


def test_loaded_parity_is_strict_and_uses_configured_python_and_gpu(tmp_path, monkeypatch):
    args = nightly.parse_args(["--python", f"mjx={sys.executable}", "--corpus-source", str(tmp_path / "corpus")])
    package = nightly.make_hosted_fixture(tmp_path)

    def execute(label, command, cwd, env, args, *, gpu):
        assert label == "asset-loaded-mjx" and cwd == tmp_path and gpu == nightly.need("mjx")
        assert command[:5] == [Path(sys.executable), "-m", "unienv_sim", "assets", "parity"]
        assert package in command
        assert "--host-env" not in command
        assert command[command.index("--backends") + 1] == "mjx"
        assert "--require-coverage" not in command and command[command.index("--device") + 1] == "cuda:0"
        assert env["JAX_PLATFORMS"] == "cuda"
        sources = [command[i+1] for i, arg in enumerate(command) if arg == "--source"]
        assert sources == [*(nightly.CORPUS_FIXTURE / name for name in nightly.CORPUS_SUBSET), tmp_path / "corpus"]
        rows = [{"source": str(p), "status": "passed", "backend": "mjx"}
                for p in [*sources[:-1], package / "manifest.json"]]
        rows[0]["status"] = "incomplete"
        nightly.write_json(command[command.index("--out") + 1],
                           {"schema": 1, "reports": rows, "failed": 0, "incomplete": 1})
        return {"status": "passed", "returncode": 0}  # refuse incomplete evidence even on a zero exit

    monkeypatch.setattr(nightly, "execute", execute)
    row = nightly.loaded_asset_job(tmp_path, {}, args, "mjx",
                                   {"physics_devices": ["cpu", "cuda"]}, [package])
    assert row["backend"] == "mjx" and row["status"] == "failed" and row["assets"] == 4
    assert "1 incomplete" in row["reason"]


def test_loaded_parity_uses_an_explicit_interpreter_and_rejects_empty_reports(tmp_path, monkeypatch):
    args = nightly.parse_args(["--python", f"mujoco={sys.executable}"])
    package = nightly.make_hosted_fixture(tmp_path)

    def execute(label, command, cwd, env, args, *, gpu):
        assert command[0] == Path(sys.executable)
        assert "--host-env" not in command and command[command.index("--device") + 1] == "cpu"
        assert gpu is None
        nightly.write_json(command[command.index("--out") + 1],
                           {"schema": 1, "reports": [], "failed": 0, "incomplete": 0})
        return {"status": "passed"}

    monkeypatch.setattr(nightly, "execute", execute)
    row = nightly.loaded_asset_job(tmp_path, {}, args, "mujoco",
                                   {"physics_devices": ["cpu"]}, [package])
    assert row["status"] == "failed" and "missing or inconsistent" in row["reason"]


@pytest.mark.parametrize("code, status", [(0, "passed"), (1, "failed"), (5, "failed")])
def test_hosting_tier_is_harmless_until_marker_exists(tmp_path, monkeypatch, code, status):
    def execute(name, command, *_):
        assert name == "core-hosting" and command[command.index("-m", 3) + 1] == "hosting"
        return {"name": name, "status": status, "returncode": code}

    monkeypatch.setattr(nightly, "execute", execute)
    checks = nightly.run_hosting(tmp_path, sys.executable, {}, nightly.parse_args([]))
    assert checks == ([] if code == 5 else [{"name": "core-hosting", "status": status, "returncode": code}])


@pytest.mark.parametrize("backend", ["genesis", "isaaclab-newton"])
def test_documented_coverage_binds_reported_check_to_current_ledger(backend):
    item = {"check": "actuator_response.impedance", "status": "unavailable", "coverage": "documented_limitation",
            "limitation": f"docs/backends/upstream/{backend}.yaml:asset_parity.live_constraint_rows"}
    row = {"source": "fixture.xml", "status": "passed_with_documented_gaps", "items": [item]}
    assert nightly.documented_coverage([row], backend) == [
        {"source": "fixture.xml", "ledger_keys": ["asset_parity.live_constraint_rows"]}]
    assert nightly.documented_coverage([row], "ovphysx") == []
    assert nightly.documented_coverage([{**row, "items": [{**item, "check": "actuator_response"}]}], backend) == []
    assert nightly.documented_coverage([{**row, "items": [item, {**item, "limitation": None}]}], backend) == []


def test_documented_coverage_requires_scoped_entry_from_trusted_ledger(tmp_path, monkeypatch):
    upstream = tmp_path / "docs/backends/upstream"
    upstream.mkdir(parents=True)
    monkeypatch.setattr(nightly, "ROOT", tmp_path)
    feature = "asset_parity.live_constraint_rows"
    ledger = upstream / "genesis.yaml"
    metadata = f"""- feature: {feature}
  rung: refused
  fallback: Keep the independent response comparison.
  reason: No same-pose resistance readback.
  checked_with: {{genesis-world: '1.5.0'}}
  recheck_when: API changes.
  probe: null
"""
    item = {"check": "actuator_response.impedance", "status": "unavailable", "coverage": "documented_limitation",
            "limitation": f"docs/backends/upstream/genesis.yaml:{feature}"}
    rows = [{"source": "fixture.xml", "status": "passed_with_documented_gaps", "items": [item]}]
    assert nightly.documented_coverage(rows, "genesis") == []
    ledger.write_text(metadata)
    assert nightly.documented_coverage(rows, "genesis") == []
    ledger.write_text(metadata + "  coverage_checks: [actuator_response.impedance]\n")
    assert nightly.documented_coverage(rows, "genesis") == [{"source": "fixture.xml", "ledger_keys": [feature]}]


def test_ovphysx_cooked_readback_covers_only_two_incomplete_checks():
    key = "asset_parity.cooked_collision_readback"
    items = [dict(check=check, status="unavailable", cause="coverage", ledger_key=key)
             for check in ("collision_geometry", "collision_filter")]
    row = dict(source="fixture.xml", status="incomplete", items=items)
    assert nightly.documented_coverage([row], "ovphysx") == [{"source": "fixture.xml", "ledger_keys": [key]}]
    for extra in ({**items[0], "check": "kinematics"}, {**items[0], "status": "failed"}):
        assert nightly.documented_coverage([{**row, "items": [*items, extra]}], "ovphysx") == []
    assert nightly.documented_coverage([{**row, "status": "failed"}], "ovphysx") == []


def test_legacy_coverage_keeps_exact_scope_and_backend():
    item = {"status": "unavailable", "cause": "coverage", "check": "actuator_response.impedance",
            "ledger_key": "asset_parity.live_constraint_rows"}
    row = {"source": "fixture.xml", "status": "incomplete", "items": [item]}
    assert nightly.documented_coverage([row], "genesis") == [
        {"source": "fixture.xml", "ledger_keys": [item["ledger_key"]]}]
    assert nightly.documented_coverage([{**row, "items": [{**item, "check": "actuator_response"}]}], "genesis") == []
    assert nightly.documented_coverage([row], "ovphysx") == []
    for check in ("collision_geometry", "collision_filter"):
        cooked = {**item, "check": check, "ledger_key": "asset_parity.cooked_collision_readback"}
        assert nightly.documented_coverage([{**row, "items": [cooked]}], "ovphysx") == [
            {"source": "fixture.xml", "ledger_keys": [cooked["ledger_key"]]}]


def test_newton_optix_uses_normal_pairing(capsys):
    assert nightly.main(["--plan"]) == 0
    plan = json.loads(capsys.readouterr().out)
    route = "isaaclab-newton.optix"
    assert ["mujoco", route] in plan["pairings"]
    assert ["mujoco", route] not in plan["experimental_pairings"]
    assert route not in plan["interpreters"]


@pytest.mark.parametrize("physics,route", nightly.EXPERIMENTAL_PAIRS)
def test_experimental_pairing_uses_its_own_interpreter(physics, route, capsys, tmp_path, monkeypatch):
    backend, variant = route.split(".")
    assert nightly.main(["--plan"]) == 0
    plan = json.loads(capsys.readouterr().out)
    assert [physics, route] in plan["experimental_pairings"]
    assert [physics, route] not in plan["pairings"]
    python = tmp_path / "optix-python"
    python.symlink_to(sys.executable)
    args = nightly.parse_args(["--python", f"{route}={python}"])
    assert (physics, route) in args.pairs
    args.pairs = [(physics, route)]
    specs = {physics: {"physics": True}, backend: {"renderers": [variant]}}
    monkeypatch.setattr(nightly, "execute", lambda label, command, *a, **kw: {"status": "deferred", "command": command})
    job, = nightly.run_pairings(tmp_path, args, {}, specs, specs)
    assert job["tier"] == "experimental"
    assert job["command"][job["command"].index("--renderer-python") + 1] == python


def test_range_plan_filters_matrix_without_installing(monkeypatch, capsys):
    monkeypatch.setattr(nightly.backend_overlay, 'prepare', lambda *_: pytest.fail('overlay started'))
    assert nightly.main(['--range-top', '--backend', 'mjwarp', '--backend', 'blender', '--plan']) == 0
    assert json.loads(capsys.readouterr().out)['range_top'] == ['mjwarp']


def test_range_top_uses_floor_anchor_same_admission_and_separate_reports(tmp_path, monkeypatch):
    args = nightly.parse_args(['--range-top', '--backend', 'mujoco', '--backend', 'mjx'])
    calls = []
    specs = {name: {'physics': True} for name in args.backend}

    def fake_execute(label, cmd, cwd, env, options, *, gpu):
        calls.append((label, cmd, gpu))
        return {'status': 'passed', 'name': label}

    monkeypatch.setattr(nightly, 'execute', fake_execute)
    monkeypatch.setattr(nightly.backend_overlay, 'prepare', lambda *a, **kw: ('top', 'floor-anchor'))
    config, baseline = nightly.read_baseline(args.baseline)
    monkeypatch.setattr(nightly, 'conformance_report', lambda name, *a, **kw: {
        'drift': [row for row in config['drift'] if row['candidate'] == name]})
    params = (tmp_path, args, {}, args.backend, specs, 'floor', 'sha', config, baseline)
    suites, _ = nightly.run_suites(*params)
    extra, _ = nightly.run_suites(*params, top=True)
    assert suites['mujoco']['drift']['status'] == 'not_applicable'
    assert '--anchor-python' not in calls[0][1]
    for name, (label, cmd, gpu) in zip(args.backend, calls[2:], strict=True):
        assert label == 'range-top-' + name
        assert extra[label]['report'] == label + '.json'
        assert extra[label]['drift']['status'] == 'passed'
        assert gpu == nightly_gpu.SUITE_NEEDS[name]
        assert cmd[0] == 'top' and cmd[cmd.index('--anchor-python') + 1] == 'floor-anchor'
        assert ('--drift-same-backend' in cmd) == (name == 'mujoco')


def test_range_top_setup_error_fails_only_that_lane(tmp_path, monkeypatch):
    args = nightly.parse_args(['--range-top', '--backend', 'mujoco'])

    def bad_wheel(*a, **kw):
        raise ValueError('hash mismatch')

    monkeypatch.setattr(nightly.backend_overlay, 'prepare', bad_wheel)
    config, baseline = nightly.read_baseline(args.baseline)
    suites, _ = nightly.run_suites(tmp_path, args, {}, args.backend, {'mujoco': {'physics': True}},
                                    'floor', 'sha', config, baseline, top=True)
    failures, _, _ = nightly.classify_all(suites, [], [], full=False)
    assert 'hash mismatch' in failures[0]
    assert not (tmp_path / 'mujoco.json').exists()
