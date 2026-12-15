"""Collider correspondence must not swap congruent pieces with equal bounding boxes."""
import numpy as np
from scipy.optimize import linear_sum_assignment

from unienv_sim.assets.loaded_parity import _correspondence_cost


def _brace(sign):
    # A thin bar along one diagonal of the same 0.4 x 0.4 m square.
    t = np.linspace(-.2, .2, 9)
    line = np.stack([t, sign * t, np.zeros_like(t)], 1)
    return np.concatenate([line + [0., 0., dz] for dz in (-.01, .01)])


def test_crossed_braces_with_equal_boxes_are_not_swapped():
    a, b = _brace(1.), _brace(-1.)
    assert np.allclose(a.min(0), b.min(0)) and np.allclose(a.max(0), b.max(0))
    for want, got in (([a, b], [a, b]), ([a, b], [b, a])):
        rows, cols = linear_sum_assignment([[_correspondence_cost(u, v) for v in got] for u in want])
        assert all(np.array_equal(want[i], got[j]) for i, j in zip(rows, cols))


def test_unavailable_observations_keep_their_costs():
    cloud = _brace(1.)
    assert _correspondence_cost(None, None) == 0.
    assert _correspondence_cost(cloud, None) == 1e9
    assert _correspondence_cost(cloud, cloud) == 0.



def _box_surface(lo, hi, n, rng):
    """Dense samples on a box's faces, like a canonical collider cloud."""
    lo, hi = np.asarray(lo), np.asarray(hi)
    points = rng.uniform(lo, hi, (n, 3))
    axis = rng.integers(0, 3, n)
    side = rng.integers(0, 2, n).astype(bool)
    points[np.arange(n), axis] = np.where(side, hi[axis], lo[axis])
    return points


def _corners(lo, hi):
    return np.array([[x, y, z] for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2])])


def test_dense_canonical_and_sparse_native_lid_pieces_are_not_swapped():
    """ArtVIP laptop lid: a shell and its screen panel with nearly the same box.

    The canonical clouds are dense surface samples and the native ones hull
    vertices, so raw nearest-point distance penalised each piece against
    itself and the assignment swapped them.
    """
    from unienv_sim.assets.loaded_parity import _hull_shape

    rng = np.random.default_rng(0)
    boxes = [((-.0351, -.0057, -.0003), (.2893, .0072, .2263)),
             ((-.0337, -.0056, .0100), (.2878, .0042, .2248))]
    want = [_box_surface(lo, hi, 5000, rng) for lo, hi in boxes]
    got = [_corners(lo, hi) for lo, hi in boxes]
    old = linear_sum_assignment([[_correspondence_cost(u, v) for v in got] for u in want])[1]
    assert list(old) == [1, 0]  # the failure this guards against
    shapes = [_hull_shape(c) for c in want], [_hull_shape(c) for c in got]
    for order in ([0, 1], [1, 0]):
        cost = [[_correspondence_cost(u, got[j], su, shapes[1][j]) for j in order] for u, su in zip(want, shapes[0])]
        cols = linear_sum_assignment(cost)[1]
        assert [order[j] for j in cols] == [0, 1]
    flat = _brace(1.)
    assert _hull_shape(None) is None and _hull_shape(flat)[1] == 0. and _hull_shape(flat)[0] is flat
