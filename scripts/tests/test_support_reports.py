import json

import pytest

from unienv_sim.conformance.published_reports import load_published_reports


def test_suite_selection_ignores_focused_reports_and_filenames(tmp_path):
    drift = {"anchor": "mujoco", "candidate": "isaaclab", "scene": "drop"}
    focused = {"kind": "probe", "backend": "isaaclab", "counts": {"passed": 1}, "drift": [drift]}
    suite = {"kind": "conformance-suite", "backend": "isaaclab", "counts": {"passed": 94}, "drift": [drift]}
    legacy = {"backends": {"isaaclab": {"counts": {"passed": 6}}}, "drift": [drift]}
    for name, payload in [("aaa-usd-preflight", focused), ("aaa-legacy", legacy), ("zzz-nightly", suite)]:
        (tmp_path / f"{name}.json").write_text(json.dumps(payload))
    reports, drift_rows, pairings = load_published_reports(tmp_path)
    assert reports["isaaclab"]["counts"] == {"passed": 94}
    assert drift_rows == [dict(drift, file="zzz-nightly.json")]
    assert pairings == []

    (tmp_path / "duplicate.json").write_text(json.dumps(suite))
    with pytest.raises(ValueError, match="Duplicate suites for isaaclab"):
        load_published_reports(tmp_path)
