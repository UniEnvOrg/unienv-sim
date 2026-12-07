from copy import deepcopy

from unienv_sim.conformance.parity_evidence import checkout_fingerprints, complete_report, current_report, verified_claims


def test_only_complete_current_reports_verify_claims(tmp_path):
    package = tmp_path / "packages" / "unienv-sim"
    source = package / "src"
    source.mkdir(parents=True)
    fixture = source / "test.urdf"
    fixture.write_text("first fixture")
    fingerprints = checkout_fingerprints(tmp_path, ())
    results = [
        {"backend": "reference", "outcome": "passed", "parity": [
            {"consumer": "reference.points", "feature": "segmentation.class", "category": "exact"}]},
        {"backend": "reference", "outcome": "passed"},
        {"backend": "reference", "outcome": "skipped", "parity": [
            {"consumer": "reference.points", "feature": "segmentation.visual", "category": "native"}]},
    ]
    report = {"schema_version": 1, "exit_code": 0, "counts": {"passed": 2, "skipped": 1}, "results": results,
              "verification": {"full_kit": True, "backend_names": ["reference"], "collected": 3,
                               "fingerprints": fingerprints}, "backends": {"reference": {"enabled": True}}}
    assert current_report(report, "reference", "unienv-sim", fingerprints)
    assert verified_claims(report, "reference") == {("reference.points", "segmentation.class", "exact")}

    partial = deepcopy(report)
    partial["verification"]["full_kit"] = False
    assert not current_report(partial, "reference", "unienv-sim", fingerprints)
    partial = deepcopy(report)
    partial["results"].pop()
    assert not current_report(partial, "reference", "unienv-sim", fingerprints)
    partial = deepcopy(report)
    partial["results"][1]["outcome"] = "skipped"
    partial["counts"] = {"passed": 1, "skipped": 2}
    assert not current_report(partial, "reference", "unienv-sim", fingerprints)
    fixture.write_text("modified fixture")
    assert not current_report(report, "reference", "unienv-sim", checkout_fingerprints(tmp_path, ()))
    assert complete_report(report, "reference")  # A valid archive, not current verification.
    assert not complete_report(partial, "reference")
