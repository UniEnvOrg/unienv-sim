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


@pytest.mark.parametrize(("moving", "piece_budget"), [(0, 28), (32, 60), (71, 99), (128, 156)])
def test_collider_budget_adds_one_piece_per_moving_body(moving, piece_budget):
    assert _POLICY["collider_piece_budget"](moving, fixed_frame_allowance=28) == piece_budget


@pytest.mark.parametrize("moving", [-1, 129])
def test_collider_budget_refuses_an_invalid_moving_body_count(moving):
    with pytest.raises(ValueError, match="moving body count"):
        _POLICY["collider_piece_budget"](moving, fixed_frame_allowance=28)
