from contextlib import closing
from dataclasses import replace
import warnings

import numpy as np
import pytest
from unienv_sim import ContactPairsSpec, ObjectSpec, Pose, make_world
from unienv_sim.conformance.scenes import asset, contact_scene, initialize
from unienv_sim_mujoco._contact_pairs import _Chunk, _Lookup, _merge, _normal_force, _reduce
from unienv_sim_mujoco.model import mj


def _world(n=1, *, count=1, capacity=512, union=True, union_forces=True, substeps=1, debug=False):
    scene = contact_scene()
    boxes = [ObjectSpec(f'box{i}', asset('box.urdf'), pose=Pose((.2 * i, 0, .0899))) for i in range(count)]
    pairs = ContactPairsSpec(capacity, union, union_forces)
    scene = replace(scene, objects=[scene.objects[0], *boxes], contact_pairs=pairs)
    return initialize(make_world(scene, physics='mujoco', render=False, num_envs=n, debug=debug,
                                 options={'timestep': .002, 'substeps': substeps}))


@pytest.mark.parametrize('ngeom', [4, 4097])
def test_chunk_reduction_and_merge(ngeom):
    from types import SimpleNamespace

    # Two native pieces of canonical geom 1, reversed ordering, one inactive
    # point, one flex point and a contact internal to the canonical collider.
    lookup = _Lookup([0, 1, 1, 2] + [-1] * (ngeom - 4), 3)
    assert (lookup.dense is None) == (ngeom > 4096)
    chunk = _Chunk(False, True, True)
    contacts = SimpleNamespace(geom=[[0, 1], [2, 0], [2, 3], [-1, 2], [1, 2]],
                               frame=np.eye(5, 9), dist=[-.001, -.002, -.003, -.004, -.005],
                               efc_address=[0, 1, -1, 2, 3])
    data = SimpleNamespace(ncon=5, contact=contacts, efc_force=np.array([1., 2., 8., 9.]))
    chunk.capture(data)
    contacts.dist[0] = -.002  # tie at a later substep; retain the earlier normal
    data.efc_force[0] = 3.
    chunk.capture(data)
    first, skipped = _reduce(lookup, chunk, latest=False, forces=True)
    assert first.keys.tolist() == [1] and skipped == 2
    np.testing.assert_equal(first.normal[0], [0., -1., 0.])
    assert (first.dist[0], first.force[0], first.points[0]) == (-.002, 5., 2)
    chunk.clear()
    contacts.dist[:2] = [-.001, -.001]
    data.efc_force[0] = 6.
    chunk.capture(data)
    second, _ = _reduce(lookup, chunk, latest=False, forces=True)
    seen = _merge(first, second)
    assert (seen.dist[0], seen.force[0], seen.points[0]) == (-.002, 8., 2)
    np.testing.assert_array_equal(seen.normal, first.normal)


@pytest.mark.parametrize('cone', ['pyramidal', 'elliptic'])
@pytest.mark.parametrize('dim', [1, 3, 4, 6])
def test_normal_force_matches_native(cone, dim):
    m = mj.MjModel.from_xml_string(f'''<mujoco><option cone="{cone}"/>
      <default><geom condim="{dim}"/></default>
      <worldbody><geom type="plane" size="1 1 .1"/>
        <body pos="0 0 .049"><freejoint/><geom type="box" size=".04 .04 .05" mass="1"/></body>
      </worldbody></mujoco>''')
    d = mj.MjData(m)
    d.qvel[:] = [.1, .1, -.3, .1, .2, .3]
    mj.mj_step(m, d)
    c = d.contact
    assert d.ncon == 4 and (c.dim == dim).all() and (c.efc_address >= 0).all()
    got = _normal_force(d.efc_force, c.efc_address, c.dim if cone == 'pyramidal' else None)
    expected = np.empty((d.ncon, 6))
    for i in range(d.ncon):
        mj.mj_contactForce(m, d, i, expected[i])
    assert expected[:, 0].sum() > 0.
    np.testing.assert_allclose(got, expected[:, 0], atol=1e-9, rtol=0.)


def test_solved_points_and_masked_invalidation():
    with closing(_world(n=2)) as w:
        empty = w.contact_pairs()
        assert not empty.valid.any() and not empty.count.any() and not empty.union_steps.any()
        assert (empty.a == -1).all() and np.isnan(empty.normal).all()
        w.step()
        r = w.contact_pairs(clear_union=False)
        for field in (r.solver_warnings, r.solver_warnings_cumulative):
            assert field.shape == (2,) and field.dtype == np.int32 and not field.any()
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


@pytest.mark.parametrize('boundary', ['reset', 'reload', 'close'])
def test_default_warns_at_boundary_even_if_reading_is_changed(boundary):
    w = _world(count=6, capacity=4)
    try:
        with warnings.catch_warnings():
            warnings.simplefilter('error', RuntimeWarning)
            w.step()
            reading = w.contact_pairs()
            assert reading.overflow[0] == 2
            reading.overflow.fill(0)
            reading.union.overflow.fill(0)
            w.reset(mask=[True])  # explicit masks never force a readback
        with pytest.warns(RuntimeWarning, match='Contact pairs overflow: increase contact_pairs.capacity') as caught:
            getattr(w, boundary)()
        assert len(caught) == 1
    finally:
        if boundary != 'close':
            w.close()


def test_capacity_counts_distinct_pairs():
    with closing(_world(count=6, capacity=4, debug=True)) as w:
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


@pytest.mark.parametrize('forces', [True, False])
def test_chunk_boundary_and_force_mask(forces):
    with closing(_world(union_forces=forces)) as w:
        for _ in range(128):
            w.step()
        peek = w.contact_pairs(clear_union=False)
        assert peek.normal_force[0, 0] > 0. and peek.union_steps[0] == 128
        assert bool(np.isfinite(peek.union.normal_force[0, 0])) == forces
        w.step()
        r = w.contact_pairs()
        assert r.union_steps[0] == 129 and r.union.dist[0, 0] <= peek.union.dist[0, 0]
        if forces:
            assert r.union.normal_force[0, 0] == max(peek.union.normal_force[0, 0], r.normal_force[0, 0])
        else:
            assert np.isnan(r.union.normal_force[0, 0])
        again = w.contact_pairs()
        assert again.union_steps[0] == 0 and again.union.count[0] == 0
        np.testing.assert_array_equal(r.normal_force, again.normal_force)


@pytest.mark.parametrize('n', [1, 2])
def test_collision_refresh_preserves_step_and_readback(n):
    def state(w):
        m, d = w.native_snapshot(0)
        spec = mj.mjtState.mjSTATE_INTEGRATION
        buf = np.empty(mj.mj_stateSize(m, spec))
        mj.mj_getState(m, d, buf, spec)
        return buf.tobytes()

    def trial(refresh):
        with closing(_world(n=n)) as w:
            w.reset()
            if refresh:
                with pytest.raises(ValueError, match='refresh'):
                    w.contact_pairs(refresh='forward')
                r = w.contact_pairs(refresh='collision')
                assert r.solved is False and r.valid.all() and (r.count == 1).all()
                assert np.isnan(r.normal_force[:, 0]).all()
                assert not w.contact_pairs().valid.any()
            w.write_state({'box0': {'root_pose': [[0., 0., .0895, 1., 0., 0., 0.]] * n}})
            if refresh:
                before = state(w)
                r = w.contact_pairs(refresh='collision')
                assert state(w) == before
                np.testing.assert_allclose(r.dist[:, 0], -.0005, atol=1.e-7)
            w.step()
            if refresh:
                before = state(w)
                r = w.contact_pairs(refresh='collision')
                assert state(w) == before
                assert (r.union_steps == 1).all() and (r.union.normal_force[:, 0] > 0.).all()
                r.union.dist.fill(1.)
            r = w.contact_pairs()
            assert r.solved is True and (r.normal_force[:, 0] > 0.).all()
            assert (r.union_steps == 1).all() and (r.union.dist[:, 0] < 0.).all()
            w.step()
            return state(w)

    assert trial(False) == trial(True)


@pytest.mark.parametrize('write', [True, False])
def test_invalidation_drops_only_selected_pending_rows(write):
    with closing(_world(n=2)) as w:
        w.step()
        w.step()
        if write:
            w.write_state({'box0': {'root_pose': [[0., 0., .2, 1., 0., 0., 0.]]}}, mask=[True, False])
        else:
            w.reset(mask=[True, False])
        r = w.contact_pairs(clear_union=False)
        assert r.valid.tolist() == [False, True]
        assert r.union.count.tolist() == [0, 1] and r.union_steps.tolist() == [0, 2]
        w.step()
        after = w.contact_pairs()
        assert after.union_steps.tolist() == [1, 3]
        assert after.union.count.tolist() == [int(not write), 1]


def test_cloth_on_box_native_force():
    from unienv_sim import ClothGrid, DeformableSpec, SceneSpec

    towel = DeformableSpec('towel', 'cloth', ClothGrid((.06, .09), (4, 4)), pose=Pose((0., 0., .0949)))
    scene = SceneSpec(.001, objects=[ObjectSpec('table', asset('box.urdf'), fixed=True)],
                      deformables=[towel], contact_pairs=ContactPairsSpec(8))
    with closing(initialize(make_world(scene, physics='mujoco', render=False))) as w:
        for _ in range(120):
            w.step()
        r = w.contact_pairs()
        assert r.count[0] == 1 and not r.skipped_flex[0]
        assert w.contact_pair_names[r.a[0, 0]][:2] == ('table', 'box')
        assert w.contact_pair_names[r.b[0, 0]] == ('towel', 'surface', 'surface')
        m, d = w.native_snapshot(0)
        force = np.zeros((d.ncon, 6))
        for i, contact in enumerate(d.contact):
            assert 0 in contact.flex
            mj.mj_contactForce(m, d, i, force[i])
        assert r.points[0, 0] == np.count_nonzero(d.contact.efc_address >= 0)
        assert r.normal_force[0, 0] > 0
        np.testing.assert_allclose(r.normal_force[0, 0], np.abs(force[:, 0]).sum(), rtol=1e-12)


def test_flex_self_and_unbound_endpoints():
    from types import SimpleNamespace

    # Flex 1 has no scene owner. Preserve native normal orientation on the diagonal.
    c = SimpleNamespace(geom=np.full((2, 2), -1), flex=np.array([[0, 0], [1, 0]]),
                        frame=np.eye(2, 9), dist=[-.001, -.002], efc_address=[0, 1])
    chunk = _Chunk(False, True, True, np.array([1, -1, -1], np.int32))
    chunk.capture(SimpleNamespace(ncon=2, contact=c, efc_force=np.array([1., 2.])))
    result, skipped = _reduce(_Lookup([0, 1, -1], 2, ngeom=1), chunk, latest=True, forces=True)
    assert skipped == 1 and result.keys.tolist() == [3] and result.force.tolist() == [1.]
    np.testing.assert_equal(result.normal[0], [1., 0., 0.])
