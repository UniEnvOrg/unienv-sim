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
