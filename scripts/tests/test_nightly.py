import importlib.util
import json
from pathlib import Path
import sys

import pytest


spec = importlib.util.spec_from_file_location("nightly", Path(__file__).resolve().parents[1] / "nightly.py")
nightly = importlib.util.module_from_spec(spec)
spec.loader.exec_module(nightly)


def rows(values, candidate="mjx", metric="box.root_translation_m"):
    return [{"anchor": "mujoco", "candidate": candidate, "scene": scene,
             "metrics": {metric: {"rms": values[0], "max_abs": values[1]}}} for scene in sorted(nightly.DRIFT_SCENES)]


def test_drift_at_exactly_ten_percent_is_regression():
    baseline = nightly.drift_index(rows((.2, .3)), nightly.FLOORS)
    checks = nightly.check_drift("mjx", rows((.21999, .33)), baseline, nightly.FLOORS)
    assert checks["status"] == "regressed"
    assert len(checks["regressions"]) == 2
    assert all(entry["metric"].endswith("/max_abs") for entry in checks["regressions"])


def test_sub_floor_noise_is_ignored_but_above_floor_is_not():
    baseline = nightly.drift_index(rows((0., 0.)), nightly.FLOORS)
    assert nightly.check_drift("mjx", rows((1e-15, .99e-6)), baseline, nightly.FLOORS)["status"] == "passed"
    assert nightly.check_drift("mjx", rows((1e-6, 1.01e-6)), baseline, nightly.FLOORS)["status"] == "regressed"


def test_missing_new_metric_is_pending_but_lost_metrics_fail():
    assert nightly.check_drift("mjx", rows((.1, .1)), {}, nightly.FLOORS)["status"] == "pending"
    baseline = nightly.drift_index(rows((.1, .1)), nightly.FLOORS)
    with pytest.raises(ValueError, match="baseline metrics missing"):
        nightly.check_drift("mjx", rows((.1, .1), metric="arm.joint_position_rad"), baseline, nightly.FLOORS)
    with pytest.raises(ValueError, match="expected"):
        nightly.check_drift("mjx", rows((.1, .1))[:1], baseline, nightly.FLOORS)
    with pytest.raises(ValueError, match="Duplicate drift result"):
        nightly.drift_index(rows((.1, .1)) * 2, nightly.FLOORS)
    with pytest.raises(ValueError, match="invalid metric"):
        nightly.drift_index(rows((float("inf"), .1)), nightly.FLOORS)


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
              "backends": {"isaaclab": {"enabled": True}}}
    nightly.write_json(path, report)
    job = {"status": "passed", "returncode": 0}
    assert nightly.conformance_report("isaaclab", path, job) == report
    assert job["status"] == "failed"


def test_overlay_carries_all_entry_point_groups(tmp_path, monkeypatch):
    group = "unienv_sim.native_elements"
    paths = nightly.source_overlay(tmp_path / "metadata")
    from importlib.metadata import distributions

    installed = {d.metadata["Name"]: d for d in distributions(path=[str(paths[0])])}
    handlers = {e.name for e in installed["unienv-sim-isaaclab"].entry_points if e.group == group}
    assert handlers == {"isaaclab.sensor", "isaaclab-newton.sensor"}


def test_execute_records_timeout_and_honors_idle_guard(tmp_path, monkeypatch):
    args = nightly.parse_args(["--job-timeout", ".1"])
    waiting = []

    def blocked(*_):
        waiting.append(True)
        raise TimeoutError("GPU busy")

    monkeypatch.setattr(nightly, "idle_window", blocked)
    command = [sys.executable, "-c", "import time; time.sleep(30)"]
    never = nightly.execute("busy", command, tmp_path, {}, args, gpu=True)
    assert waiting and never["status"] == "failed" and "GPU busy" in never["reason"]
    timed = nightly.execute("timeout", command, tmp_path, {}, args)
    assert timed["status"] == "failed" and "timed out" in timed["reason"]


def test_plan_starts_no_simulator(tmp_path, capsys):
    assert nightly.main(["--plan", "--output-dir", str(tmp_path / "absent")]) == 0
    plan = json.loads(capsys.readouterr().out)
    assert set(plan["interpreters"]) == set(nightly.DEFAULT_ENVS)
    assert not (tmp_path / "absent").exists()


def test_missing_report_does_not_hide_idle_failure(tmp_path):
    job = {"status": "failed", "reason": "idle guard: GPU busy"}
    assert nightly.conformance_report("isaaclab", tmp_path / "no-report.json", job) is None
    assert job["reason"] == "idle guard: GPU busy"


def test_required_renderer_cannot_hide_in_skips(tmp_path):
    path = tmp_path / "mujoco.json"
    report = {"schema_version": 1, "exit_code": 0, "results": [{"outcome": "passed", "id": "physics"}],
              "counts": {"passed": 1}, "collection_errors": [], "discovery_error": None,
              "backends": {"mujoco": {"enabled": True, "spec": {"render": {"capabilities": {"renderers": ["gl"]}}}}}}
    nightly.write_json(path, report)
    job = {"status": "passed"}
    nightly.conformance_report("mujoco", path, job)
    assert job["status"] == "failed" and "no passing projection" in job["reason"]
