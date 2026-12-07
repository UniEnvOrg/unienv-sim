from types import SimpleNamespace

from unienv_sim.conformance.pytest_plugin import _Results


def test_report_preserves_custom_and_backend_properties():
    recorder = _Results()
    recorder.pytest_runtest_logreport(SimpleNamespace(
        nodeid="example", duration=1., outcome="passed", when="call", failed=False, skipped=False, longrepr=None,
        user_properties=[("source_selections", {"asset": "usd"}), ("label", "a"), ("label", "b"),
                         ("backend.blender.pbr_pixel_deltas", [1, 2]), ("outcome", "custom observation")],
    ))
    row = recorder.results["example"]
    assert row["outcome"] == "passed"
    assert row["source_selections"] == {"asset": "usd"}
    assert row["label"] == "b"
    assert row["repeated_properties"] == {"label": ["a", "b"]}
    assert row["backend_extensions"] == {"blender": {"pbr_pixel_deltas": [1, 2]}}
    assert row["properties"] == {"outcome": "custom observation"}
