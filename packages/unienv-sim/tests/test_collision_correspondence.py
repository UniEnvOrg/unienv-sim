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


def _door_report(named):
    from unienv_sim import Pose
    from unienv_sim.assets import AssetIR, Box, CollisionGeom, Joint, Link
    from unienv_sim.assets._loaded_model import geometry
    from unienv_sim.assets.loaded_parity import Audit, ParityTolerances, _collisions

    # The native hulls have an extra point just off the middle of a 2 m edge.
    # Nearest-corner distance penalizes the *right* match by ~111 mm, while
    # the offset between panels makes the wrong pair skip the corner term.
    links, geoms = [], {}
    for door in ('left', 'right'):
        expected, rows = [], []
        for i, (name, depth) in enumerate([('trim[0]', .006), ('panel', .003)]):
            pose = Pose((0., i * .014, 0.))
            box = Box((2., .2, depth))
            expected.append(CollisionGeom(name, box, origin=pose))
            corners = _corners((-1., -.1, -depth/2), (1., .1, depth/2))
            hull = np.vstack((corners, [0., .1000001, depth/2]))
            row = geometry('mesh', pose.position, pose.quat, vertices=hull)
            if named:
                row['native_name'] = f'__entity0:collision_{i}_{name}'
            rows.append(row)
        links.append(Link(door, collisions=tuple(expected)))
        geoms[door] = rows if door == 'left' else rows[::-1]
    ir = AssetIR('wardrobe', 'left', tuple(links), (Joint('weld', 'fixed', 'left', 'right'),))
    audit = Audit('mujoco', ir, ParityTolerances())
    _collisions(audit, {'geoms': geoms}, seed=0)
    return audit.result()['checks']


def test_mjcf_names_prevent_both_door_swaps_regardless_of_row_order():
    geometric, named = _door_report(False), _door_report(True)
    for metric in ('collision_geometry.volume', 'collision_geometry.signed_distance'):
        assert geometric[metric] == {'failed': 4}
        assert named[metric] == {'passed': 4}


def test_only_mutually_unique_mjcf_names_claim_slots():
    from unienv_sim.assets.loaded_parity import _named_collider_pairs

    def pairs(names, rows):
        return list(_named_collider_pairs(names, [{'native_name': raw} for raw in rows]))

    assert pairs(['a', 'b'], [None, 'foreign_b']) == []
    assert pairs(['a.b'], ['collision_1_axb', 'collision_2_a.b_extra']) == []
    assert pairs(['a', 'a'], ['collision_2_a']) == []
    assert pairs(['a', 'collision_2_a'], ['prefix:collision_1_collision_2_a']) == []
    # A convex decomposition emits several pieces with the same IR suffix.
    assert pairs(['a', 'b'], ['collision_1_a', 'collision_2_a', 'collision_3_b']) == [(1, 2)]


def test_unidentified_and_shared_names_fall_back_but_slots_take_priority(monkeypatch):
    from unienv_sim.assets import AssetIR, Box, CollisionGeom, Link, loaded_parity
    from unienv_sim.assets._loaded_model import geometry

    ir = AssetIR('door', 'root', (Link('root', collisions=(CollisionGeom('a', Box((1., 1., 1.))),
                                                         CollisionGeom('b', Box((2., 2., 2.))))),), ())
    calls = []
    cost = loaded_parity._correspondence_cost

    def record(*args):
        calls.append(1)
        return cost(*args)

    monkeypatch.setattr(loaded_parity, '_correspondence_cost', record)
    for names, explicit in [((None, 'raw'), False), (('collision_1_a', 'collision_2_a'), False),
                            (('collision_1_a', 'collision_2_b'), True)]:
        rows = [dict(geometry('box', (0., 0., 0.), (1., 0., 0., 0.), size=(r, r, r)), native_name=name)
                for name, r in zip(names, (1., .5))]
        if explicit:
            rows[0]['canonical_slot'] = 1
        calls.clear()
        audit = loaded_parity.Audit('mujoco', ir, loaded_parity.ParityTolerances())
        loaded_parity._collisions(audit, {'geoms': {'root': rows}}, seed=0)
        assert audit.result()['checks']['collision_geometry.volume'] == {'passed': 2}
        assert len(calls) == (1 if explicit else 4)
