"""Offline convex fitting with analytic solids; no asset cache or renderer."""

from dataclasses import replace

import numpy as np
import pytest

trimesh = pytest.importorskip("trimesh")
pytest.importorskip("scipy")

from unienv_sim.assets import collider_fit as cf


def test_reducer_extrema_and_coplanar_seed():
    sphere = trimesh.creation.icosphere(subdivisions=3, radius=0.035)
    points = sphere.vertices
    reduced = cf.reduce_hull(points)
    assert 4 <= len(reduced) <= 64
    for extreme in (np.min, np.max):
        np.testing.assert_allclose(extreme(reduced, axis=0), extreme(points, axis=0), atol=1e-12)
    # Each axis reaches its extremes at the antipodal ends of a single diagonal.
    points = np.vstack([points, [[0.05] * 3, [-0.05] * 3]])
    reduced = cf.reduce_hull(points, limit=12)
    assert len(reduced) == 12 and np.linalg.matrix_rank(reduced - reduced[0]) == 3
    np.testing.assert_array_equal(reduced, cf.reduce_hull(points[::-1], limit=12))


def test_interfaces_keep_spread_witnesses():
    pytest.importorskip("open3d")
    bottom = trimesh.creation.cylinder(0.04, 0.05, sections=128)
    top = bottom.copy().apply_translation([0, 0, 0.05])
    for points in cf.reduce_pieces([bottom.vertices, top.vertices]):
        shared = points[np.isclose(points[:, 2], 0.025)]
        assert len(shared) >= 4 and min(np.ptp(shared[:, :2], axis=0)) > 0.07


def test_only_accessible_walls_penalise_a_filled_box():
    pytest.importorskip("open3d")
    walls = []
    for axis in range(3):
        for side in (-1, 1):
            size = np.full(3, 0.06)
            size[axis] = 0.004
            walls.append(
                trimesh.creation.box(size).apply_translation(np.eye(3)[axis] * side * 0.028)
            )
    solid = trimesh.creation.box([0.06] * 3)
    sealed = cf.measure(trimesh.util.concatenate(walls), [solid.vertices])
    opened = cf.measure(trimesh.util.concatenate(walls[:-1]), [solid.vertices])
    assert sealed.worst < 0.01
    assert opened.excess > 20


@pytest.mark.parametrize("through", [False, True])
def test_round_rung_preserves_floor_or_bore(through):
    pytest.importorskip("open3d")
    pytest.importorskip("mujoco")
    if through:
        shape = trimesh.creation.annulus(0.028, 0.035, height=0.02, sections=96)
    else:
        profile = np.array([[0, 0], [30, 0], [44, 45], [40, 45], [26, 5], [0, 5], [0, 0]]) * 0.001
        shape = trimesh.creation.revolve(profile, sections=96)
    # A single solid hull must not pass even if all support planes match.
    shipped = [[shape.convex_hull.vertices]]
    result = cf.fit([shape], shipped=shipped, max_pieces=32, seconds=5)
    assert result.rung == "R" and 5 <= result.quality.pieces <= 32
    assert result.quality.worst < 2 and result.quality.gap < 0.1
    if through:
        assert min(result.trials[0].quality.openings) == 0
        assert min(result.quality.openings) > 0.8
    else:
        assert result.trials[0].quality.excess > 15
        assert min(np.vstack(result.pieces[0])[:, 2]) == pytest.approx(0)


@pytest.mark.parametrize("radius", [2, 40])
def test_ring_knob_split_can_miss_one_owner(radius):
    from unienv_sim.assets import _collider_rings as rings

    # A knob and the surrounding wall can be separate meshes. Only one side
    # of the radial split then contains faces for this owner.
    mesh = trimesh.creation.cylinder(20, 10, sections=12)
    basin = rings._Basin(sign=1, depth=5, level=0, knob_radius=radius)
    z = np.linspace(-5, 5, 11)
    solids, walls = rings._floors(mesh, [basin], z, np.full_like(z, 20), multipart=True)
    assert len(walls) == (1 if radius == 2 else 0)
    top = walls[0].vertices if walls else solids[0]
    np.testing.assert_allclose([top[:, 2].min(), top[:, 2].max()], [0, 5])
    assert min(points[:, 2].min() for points in solids) == -5


def test_error_and_piece_tradeoff_and_guards():
    old = cf.Quality(4.16, 0.17, 0, (1.0,), 32, {})
    few = replace(old, missing=2.0, excess=0.9, pieces=1)
    precise = replace(few, missing=1.0, pieces=16)
    above = replace(few, missing=3.0, excess=2.1)
    assert cf._classify(few, old, 2.0) == "target"
    assert cf._classify(above, old, 2.0) == "regression"
    assert cf._classify(replace(few, openings=(0.79,)), old, 2.0) == "rejected"
    assert cf._classify(replace(few, missing=2.5), old, 2.0) == "documented"
    assert cf._classify(replace(few, gap=0.15), old, 2.0) == "improved, above limit"
    candidates = [cf.Trial("C", "target", precise), cf.Trial("F", "target", few)]
    assert min(candidates, key=cf._rank).rung == "F"


def test_timeout_keeps_shipped(tmp_path, monkeypatch):
    pytest.importorskip("open3d")
    pytest.importorskip("coacd")
    shape = trimesh.creation.box([0.04] * 3)
    # Force even a tiny decomposition to miss its deadline, without slowing CI.
    (tmp_path / "coacd.py").write_text("import time\ntime.sleep(60)\n")
    monkeypatch.setenv("PYTHONPATH", str(tmp_path))
    shipped = [[shape.vertices.copy()]]
    result = cf.fit([cf.Part(shape, {"max_convex_hull": 2})], shipped=shipped, seconds=0.15)
    assert result.rung == "A" and result.pieces is shipped
    assert [t.status for t in result.trials if t.rung in "CPE"] == ["timeout"] * 3


def test_public_decomposition_and_owner_boundaries():
    pytest.importorskip("coacd")
    pytest.importorskip("open3d")
    pytest.importorskip("mujoco")
    box = trimesh.creation.box([0.04] * 3)
    raw = cf.decompose(box, {"max_convex_hull": 1, "preprocess_mode": "off"}, seconds=5)
    assert len(raw) == 1 and len(raw[0]) == 8
    adjacent = box.copy().apply_translation([0.04, 0, 0])
    result = cf.fit([box, adjacent], shipped=[[box.vertices * 0.8], [adjacent.vertices]])
    assert result.rung == "F" and list(map(len, result.pieces)) == [1, 1]
    assert result.pieces[0][0][:, 0].max() == pytest.approx(0.02)
    assert result.pieces[1][0][:, 0].min() == pytest.approx(0.02)
