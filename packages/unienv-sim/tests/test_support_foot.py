"""Geometry tests for build-time support fitting. No simulator or live packages."""

import json

import numpy as np
import pytest

tm = pytest.importorskip("trimesh")
pytest.importorskip("scipy")
from unienv_sim.assets.support_foot import balance_support_foot

COM = (0, 0, 0.04)


def box(z=0.0, height=0.1):
    return tm.creation.box((0.1, 0.08, height)).apply_translation([0, 0, z + height / 2])


def prism(n):
    return tm.creation.cylinder(0.04, 0.1, sections=n).apply_translation([0, 0, 0.05])


@pytest.mark.parametrize("z,expected", [(-0.00001, 0.0), (0.00004, 0.00004), (0.00006, 0.0)])
def test_threshold_only_controls_downward_shift(z, expected):
    visual = box()
    piece = box(z)
    out, report = balance_support_foot([piece], visual, COM)
    assert report["ok"]
    assert report["band_shift_m"] == pytest.approx(z if z > 0.00005 else 0.0)
    assert report["raised_vertices"] == report["clamped_vertices"] == (4 if z < 0 else 0)
    assert out[0].bounds[0, 2] == pytest.approx(expected)
    assert out[0].bounds[0, 2] >= visual.bounds[0, 2]
    assert out[0].bounds[1, 2] == piece.bounds[1, 2]
    assert piece.bounds[0, 2] == pytest.approx(z)
    assert report["inradius_m"] == pytest.approx(0.04)
    assert report["required_margin_m"] == pytest.approx(0.004)
    json.dumps(report, allow_nan=False)


def test_three_quadrant_band_levels_tip_without_filling_recess():
    feet = [
        box(z).apply_translation([x, y, 0])
        for x, y, z in (
            (-0.1, -0.1, 0.0006),
            (0.1, -0.1, 0.001),
            (-0.1, 0.1, 0.0011),
            (0.1, 0.1, 0.0012),
        )
    ]
    bridge = box(0.004)
    out, report = balance_support_foot([*feet, bridge], box(), COM)
    assert report["ok"] and report["zr_m"] == pytest.approx(0.001)
    assert report["isolated_tips"] == 4
    assert report["max_raise_m"] == pytest.approx(0.0004)
    assert report["band_shift_m"] == pytest.approx(0.001)
    assert out[-1] is bridge
    assert [p.bounds[0, 2] for p in out[:-1]] == pytest.approx([0, 0, 0.0001, 0.0002])


@pytest.mark.parametrize("n,changed", [(4, False), (5, True), (6, False)])
def test_point_symmetry_and_round_square(n, changed):
    p = prism(n).convex_hull
    out, report = balance_support_foot([p], box(), COM)
    assert report["ok"]
    assert report["replaced_hulls"] == ([0] if changed else [])
    if not changed:
        assert out[0] is p
        return
    xy = np.array(report["polygon_xy_m"])
    assert len(xy) == 4
    side = np.linalg.norm(np.roll(xy, 1, axis=0) - xy, axis=1)
    # The best square in a regular pentagon is half a 90-72 degree
    # interval away from the closest edge normal at its tight corners.
    assert side == pytest.approx(
        np.full(4, np.sqrt(2) * 0.04 * np.cos(np.pi / 5) / np.cos(np.pi / 20))
    )
    assert out[0].is_volume and out[0].is_convex


def test_inscribed_principal_rectangle_uses_area_not_vertex_centroid():
    # Extra low site within the XY polygon biases the vertex mean. Its Z
    # differs slightly to make it an extreme point of the full 3-D hull.
    xyz = np.array(
        [
            [-0.12, -0.02, 0.0001],
            [-0.12, 0.02, 0.0001],
            [0.12, 0.02, 0.0001],
            [0.12, -0.02, 0.0001],
            [0.08, 0.01, 0.0],
            [0, 0, 0.1],
        ]
    )
    rotation = tm.transformations.rotation_matrix(0.11, (0, 0, 1))
    p = tm.convex.convex_hull(xyz).apply_transform(rotation)
    out, report = balance_support_foot([p], box(), COM)
    assert report["ok"] and report["replaced_hulls"] == [0]
    xy = np.array(report["polygon_xy_m"]) @ rotation[:2, :2]
    np.testing.assert_allclose(abs(xy), np.tile([0.12, 0.02], (4, 1)), atol=1e-10)
    assert out[0].is_volume


def test_multi_piece_wedges_keep_their_pentagons():
    pieces = [
        prism(5).convex_hull.apply_translation([x, y, 0])
        for x, y in [(-0.1, -0.1), (0.1, -0.1), (0, 0.1)]
    ]
    out, report = balance_support_foot(pieces, box(), COM)
    assert report["ok"] and report["replacement_skipped"] == "(b) skipped: 3 hulls in band"
    assert all(a is b for a, b in zip(out, pieces))


@pytest.mark.parametrize("z", [-0.0035, 0.0035])
def test_large_adjustment_hold_scales_with_height(z):
    pieces = [box(z)]
    out, report = balance_support_foot(pieces, box(), COM)
    assert out is pieces and report["reason"] == "out of scope: large correction"
    _, report = balance_support_foot(pieces, box(height=1.0), COM)
    assert report["ok"]


@pytest.mark.parametrize("x,reason", [(0.048, "com_margin"), (0.06, "no_support_level")])
def test_unstable_support_returns_original_even_after_attempt(x, reason):
    pieces = [box(0.001)]
    out, report = balance_support_foot(pieces, box(), (x, 0, 0.05))
    assert not report["ok"] and report["reason"] == reason
    assert out is pieces and pieces[0].bounds[0, 2] == pytest.approx(0.001)


@pytest.mark.parametrize("ratio,expected", [(1.1, 1.0), (1.2, 1.2)])
def test_near_equal_principal_moments_choose_square(ratio, expected):
    # The off-centre low site forces replacement without changing the
    # rectangle's area moments. Their ratio is the squared aspect ratio.
    points = np.array([[x * ratio, y, 0.0001] for x in (-0.04, 0.04) for y in (-0.04, 0.04)])
    p = tm.convex.convex_hull(np.vstack((points, [0.01, 0.02, 0.0], [0.0, 0.0, 0.1])))
    _, report = balance_support_foot([p], box(), COM)
    assert report["ok"] and report["replaced_hulls"] == [0]
    sides = np.ptp(report["polygon_xy_m"], axis=0)
    assert sides == pytest.approx([0.08 * expected, 0.08])


@pytest.mark.parametrize("measured,t", [(0.0017, 0.003), (0.004, 0.004), (0.012, 0.005)])
def test_opt_in_sole_clips_overhang_at_plane_without_changing_sides(measured, t):
    pytest.importorskip("shapely", minversion="2")
    base = box()
    base.vertices[base.vertices[:, 2] == 0, :2] *= 1.2
    high = box(0.008)
    original = base.vertices.copy()
    foot = box(height=0.002)
    pieces = [base, high, foot]
    assert balance_support_foot(pieces, box(), COM)[0] == pieces
    result, report = balance_support_foot(
        pieces, box(), COM, mode="sole", base_thickness_m=measured
    )
    assert report["ok"] and report["raised_vertices"] == 12
    assert report["replaced_hulls"] == [2]
    assert report["band_fill"] == pytest.approx(1)
    assert report["sole_area_m2"] == pytest.approx(0.008)
    assert report["sole_thickness_m"] == t
    assert report["com_margin_m"] == pytest.approx(0.04)
    clipped, upper, sole = result
    assert upper is high and clipped.is_volume and sole.is_volume
    np.testing.assert_array_equal(original, base.vertices)
    np.testing.assert_allclose(sole.bounds, [[-0.05, -0.04, 0], [0.05, 0.04, t]])
    assert clipped.bounds[0, 2] == t
    assert clipped.bounds[1, 0] == pytest.approx(0.06 - 0.01 * t / 0.1)
    json.dumps(report, allow_nan=False)


def test_sole_does_not_bridge_recess_or_double_count_overlapping_faces():
    pytest.importorskip("shapely", minversion="2")
    ring = tm.creation.annulus(r_min=0.03, r_max=0.04, height=0.1).apply_translation([0, 0, 0.05])
    result, report = balance_support_foot(
        [box()], tm.util.concatenate([ring] * 3), COM, mode="sole"
    )
    assert report["ok"] and "sole_skipped" in report and len(result) == 1
    assert report["band_fill"] == pytest.approx(1 - (3 / 4) ** 2)


def test_sole_skips_even_a_broad_ring_with_a_central_recess():
    pytest.importorskip("shapely", minversion="2")
    ring = tm.creation.annulus(r_min=0.01, r_max=0.04, height=0.1).apply_translation([0, 0, 0.05])
    result, report = balance_support_foot([box()], ring, COM, mode="sole")
    assert report["band_fill"] > 0.9
    assert report["ok"] and "sole_skipped" in report and len(result) == 1


def test_sole_holds_disjoint_low_piece_and_insufficient_com_margin():
    pytest.importorskip("shapely", minversion="2")
    pieces = [box(), box().apply_translation([0.2, 0, 0])]
    result, report = balance_support_foot(pieces, box(), COM, mode="sole")
    assert result is pieces and report["reason"] == "unsupported_outside_sole"
    pieces = [box()]
    result, report = balance_support_foot(pieces, box(), (0.048, 0, 0.04), mode="sole")
    assert result is pieces and report["reason"] == "com_margin"


def test_sole_requires_mesh_extra_only_for_opt_in(monkeypatch):
    import sys

    pieces = [box()]
    monkeypatch.setitem(sys.modules, "shapely", None)
    assert balance_support_foot(pieces, box(), COM)[1]["ok"]
    with pytest.raises(ImportError, match=r"unienv-sim\[mesh\]"):
        balance_support_foot(pieces, box(), COM, mode="sole")


@pytest.mark.parametrize("gap, expected", [(0.005, True), (0.020, False)])
def test_sole_closes_grooves_but_not_split_feet(gap, expected):
    pytest.importorskip("shapely", minversion="2")
    # Both clear the area gate; only the 5 mm groove closes over the centre.
    width = (0.25 - gap) / 2
    halves = [
        tm.creation.box((width, 0.08, 0.1)).apply_translation([sign * (width + gap) / 2, 0, 0.05])
        for sign in (-1, 1)
    ]
    result, report = balance_support_foot([box()], tm.util.concatenate(halves), COM, mode="sole")
    assert report["ok"] and report["band_fill"] == pytest.approx(1 - gap / 0.25)
    if expected:
        assert len(result) == 1 and report["merged_hull"] == 0
        assert report["sole_area_m2"] == pytest.approx(0.25 * 0.08)
    else:
        assert len(result) == 1 and report["sole_skipped"] == "disconnected or recessed visual band"


@pytest.mark.parametrize("measured", [0.0017, 0.005])
def test_sole_merges_a_single_overlap_with_all_four_cover_corners(measured):
    pytest.importorskip("shapely", minversion="2")
    high = box(0.12)
    base = box(-0.001)
    base.vertices[base.vertices[:, 2] < 0, :2] *= 0.8
    # The visual has one chamfer but fills >95% of its bounding rectangle.
    corners = [(-0.05, -0.04), (0.05, -0.04), (0.05, 0.03), (0.04, 0.04), (-0.05, 0.04)]
    visual = tm.convex.convex_hull(np.array([[x, y, z] for x, y in corners for z in (0, 0.1)]))
    result, report = balance_support_foot(
        [high, base], visual, COM, mode="sole", base_thickness_m=measured
    )
    assert 0.95 < report["band_rectangularity"] < 1
    assert report["ok"] and report["merged_hull"] == 1
    assert report["changed_hulls"] == [1] and report["sole_thickness_m"] == 0
    upper, merged = result
    assert upper is high and merged.is_volume
    assert merged.vertices[:, 2].max() == pytest.approx(0.099)
    xy = merged.vertices[merged.vertices[:, 2] == 0, :2]
    assert len(xy) == 4
    np.testing.assert_allclose(abs(xy), [[0.05, 0.04]] * 4)


def test_sole_preserves_round_base_outline():
    pytest.importorskip("shapely", minversion="2")
    (merged,), report = balance_support_foot([box()], prism(16), COM, mode="sole")
    assert report["ok"] and report["band_rectangularity"] < 0.95
    xy = merged.vertices[merged.vertices[:, 2] == 0, :2]
    assert len(xy) == 16
    np.testing.assert_allclose(np.linalg.norm(xy, axis=1), 0.04)


def test_wider_visual_band_finds_full_cover_without_moving_datum():
    pytest.importorskip("shapely", minversion="2")
    # The two outer strips are below the rest of the cover by 0.6 mm.
    low = [
        tm.creation.box((0.01, 0.08, 0.01)).apply_translation([x, 0, 0.005])
        for x in (-0.045, 0.045)
    ]
    visual = tm.util.concatenate([box(0.0006), *low])
    pieces = [box(-0.001)]
    _, default = balance_support_foot(pieces, visual, COM, mode="sole")
    assert default["band_fill"] == pytest.approx(0.2) and "sole_skipped" in default
    (merged,), wide = balance_support_foot(pieces, visual, COM, mode="sole", sole_band_m=0.001)
    assert wide["ok"] and wide["merged_hull"] == 0
    assert wide["band_rectangularity"] == pytest.approx(1)
    assert merged.bounds[0, 2] == wide["z0_m"] == default["z0_m"] == 0
    np.testing.assert_allclose(abs(merged.vertices[merged.vertices[:, 2] == 0, :2]), [[0.05, 0.04]] * 4)


@pytest.mark.parametrize("band", [-0.001, 0, 0.00101, np.nan, np.inf])
def test_sole_visual_band_is_bounded(band):
    with pytest.raises(ValueError, match="sole_band_m"):
        balance_support_foot([box()], box(), COM, mode="sole", sole_band_m=band)


def _bar():
    pytest.importorskip("shapely", minversion="2")
    return tm.util.concatenate(
        [
            tm.creation.box((0.02, 0.04, 0.05)).apply_translation((x, 0, 0.025))
            for x in (-0.035, 0.035)
        ]
    )


def test_island_shared_hull_splits_at_gap_and_preserves_live_inputs():
    visual = _bar()
    pieces = [box(-0.001)]
    original = pieces[0].vertices.copy()
    result, report = balance_support_foot(pieces, visual, COM, mode="islands")
    assert report["ok"] and report["rest_tilt_deg"] == 0
    assert len(result) == len(report["islands"]) == 2
    assert report["max_raise_m"] == pytest.approx(0.0015)
    assert report["com_margin_m"] > 0.019
    json.dumps(report)
    np.testing.assert_array_equal(pieces[0].vertices, original)
    for island in report["islands"]:
        assert island["area_m2"] == pytest.approx(0.02 * 0.04)
        assert island["pad_area_m2"] == pytest.approx(0.02 * 0.04 * 0.995**2)
        assert island["owner"] == 0 and island["split_pieces"] == [0, 1]
        hull = result[island["output_hull"]]
        assert hull.is_volume
        low = hull.vertices[hull.vertices[:, 2] < 0.0005 - 1e-12]
        assert len(low) == 4 and np.all(abs(low[:, 0]) > 0.025)
        assert np.ptp(low[:, 0]) == pytest.approx(0.0199)
    assert result[0].bounds[1, 0] == pytest.approx(0)
    assert result[1].bounds[0, 0] == pytest.approx(0)


def test_island_holds_single_component():
    pytest.importorskip("shapely", minversion="2")
    pieces = [box()]
    result, report = balance_support_foot(pieces, box(), COM, mode="islands")
    assert result is pieces and not report["ok"]
    assert report["reason"] == "single_island_use_sole"


def test_island_tilt_limit_and_round_trip():
    matrix = tm.transformations.rotation_matrix(np.radians(4), [1, 2, 0])
    visual = _bar().apply_transform(matrix)
    pieces = [box().apply_transform(matrix)]
    center = matrix[:3, :3] @ COM
    result, report = balance_support_foot(
        pieces, visual, center, mode="islands", max_rest_tilt_deg=3
    )
    assert result is pieces and report["reason"] == "rest_tilt"
    assert report["rest_tilt_deg"] == pytest.approx(4.0)
    result, report = balance_support_foot(pieces, visual, center, mode="islands")
    assert report["ok"] and report["round_trip_error_m"] < 1e-12
    for part in result:
        # Returned vertices are in the input body frame, not the fitting frame.
        vertices = part.vertices @ matrix[:3, :3]
        assert (abs(vertices[:, 2]) < 1e-10).sum() == 4
        assert vertices[:, 2].min() >= -1e-12
        assert vertices[:, 2].max() == pytest.approx(0.1)


def test_island_rejects_split_plane_through_another_visual_patch():
    third = tm.creation.box((0.01, 0.01, 0.05)).apply_translation((0, 0.06, 0.025))
    visual = tm.util.concatenate([_bar(), third])
    pieces = [box(), third]
    result, report = balance_support_foot(pieces, visual, COM, mode="islands")
    assert result is pieces and report["reason"] == "cut_crosses_band"


def test_island_assignment_and_correction_guards():
    visual = _bar()
    pieces = [box().apply_translation((0.04, 0.0, 0.0))]
    result, report = balance_support_foot(pieces, visual, COM, mode="islands")
    assert result is pieces and report["reason"] == "no_island_owner"
    pieces = [box(-0.0026)]
    result, report = balance_support_foot(pieces, visual, COM, mode="islands")
    assert result is pieces and report["reason"] == "out of scope: large correction"


@pytest.mark.parametrize("clearance", [0.00024, 0.00101, np.nan])
def test_island_clearance_is_bounded(clearance):
    with pytest.raises(ValueError, match="island_clearance_m"):
        balance_support_foot(
            [box()], box(), COM, mode="islands", island_clearance_m=clearance
        )
