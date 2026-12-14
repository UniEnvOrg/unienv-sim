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
