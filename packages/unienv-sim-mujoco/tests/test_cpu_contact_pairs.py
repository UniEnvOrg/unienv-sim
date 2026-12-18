from contextlib import closing
from dataclasses import replace

import numpy as np
import pytest
from unienv_sim import ContactPairsSpec, ObjectSpec, Pose, make_world
from unienv_sim.conformance.scenes import asset, contact_scene, initialize
from unienv_sim_mujoco._contact_pairs import _merge, _Pair
from unienv_sim_mujoco.model import mj


def _world(n=1, *, count=1, capacity=512, union=True, substeps=1):
    scene = contact_scene()
    boxes = [ObjectSpec(f'box{i}', asset('box.urdf'), pose=Pose((.2 * i, 0, .0899))) for i in range(count)]
    scene = replace(scene, objects=[scene.objects[0], *boxes], contact_pairs=ContactPairsSpec(capacity, union))
    return initialize(make_world(scene, physics='mujoco', render=False, num_envs=n,
                                 options={'timestep': .002, 'substeps': substeps}))


def test_excluded_contacts_and_flex_are_not_geom_pairs():
    from types import SimpleNamespace
    from unienv_sim_mujoco._contact_pairs import _snapshot

    contacts = [SimpleNamespace(efc_address=-1, geom=(0, 1)),
                SimpleNamespace(efc_address=0, geom=(-1, 2))]
    assert _snapshot(None, SimpleNamespace(ncon=2, contact=contacts), []) == ({}, 1)


def test_merge_retains_deepest_sample_and_peak_force():
    first = _Pair(-.002, np.array([0., 1., 0.]), 1., 3)
    second = _Pair(-.001, np.array([1., 0., 0.]), 2., 4)
    history = {}
    for sample in (first, second, second):
        _merge(history, {(0, 1): sample})
    seen = history[0, 1]
    assert (seen.dist, seen.force, seen.points) == (-.002, 2., 3)
    np.testing.assert_array_equal(seen.normal, first.normal)


def test_solved_points_and_masked_invalidation():
    with closing(_world(n=2)) as w:
        empty = w.contact_pairs()
        assert not empty.valid.any() and not empty.count.any() and not empty.union_steps.any()
        assert (empty.a == -1).all() and np.isnan(empty.normal).all()
        w.step()
        r = w.contact_pairs(clear_union=False)
        assert r.valid.all() and (r.count == 1).all() and (r.points[:, 0] == 4).all()
        np.testing.assert_allclose(r.dist[:, 0], -.0001, atol=1.e-7)
        np.testing.assert_allclose(r.normal[0, 0], [0., 0., -1.])
        m, d = w.native_snapshot(0)
        force = np.zeros(6)
        total = 0.
        for ci in range(d.ncon):
            mj.mj_contactForce(m, d, ci, force)
            total += force[0]
        assert r.normal_force[0, 0] == pytest.approx(total) and total > 0.
        w.reset(mask=[True, False])
        w.write_state({'box0': {'root_twist': np.zeros((1, 6))}}, mask=[False, True])
        assert not w.contact_pairs().valid.any()
        assert r.valid.all()  # retained readings never alias the next solve/reset


def test_transient_in_one_step_and_clear():
    with closing(_world(substeps=2)) as w:
        w.write_state({'box0': {'root_twist': [[0., 0., .5, 0., 0., 0.]]}})
        w.step()
        r = w.contact_pairs()
        assert r.count[0] == 0 and r.union.count[0] == 1 and r.union_steps[0] == 2
        assert w.contact_pairs().union_steps[0] == 0
        w.step()
        assert w.contact_pairs().union.count[0] == 0


def test_capacity_counts_distinct_pairs():
    with closing(_world(count=6, capacity=4)) as w:
        w.step()
        w.step()
        with pytest.warns(RuntimeWarning, match='capacity') as caught:
            r = w.contact_pairs()
            w.contact_pairs()
        assert len(caught) == 1
        for group in (r, r.union):
            assert group.count[0] == 4 and group.overflow[0] == 2
            assert group.a[0].tolist() == [0, 1, 2, 3]
            assert group.b[0].tolist() == [6] * 4
    with closing(_world(union=False)) as w:
        w.step()
        r = w.contact_pairs()
        assert r.union is r.union_steps is None and r.valid.all()
