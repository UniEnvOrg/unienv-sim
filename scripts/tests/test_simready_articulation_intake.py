from pathlib import Path
import runpy

import pytest


_POLICY = runpy.run_path(str(Path(__file__).resolve().parents[2]
                             / "library/objects/simready/articulation_intake.py"))


@pytest.mark.parametrize("count", [32, 33, 72, 128])
def test_body_budget_accepts_larger_source_articulations(count):
    assert _POLICY["body_budget_issue"](count) is None


def test_body_budget_rejects_source_over_cap():
    assert _POLICY["body_budget_issue"](129) == "129 bodies exceeds intake limit of 128"
