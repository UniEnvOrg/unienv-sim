"""Mechanical checks on both local coupling backends; no prebuilt assets needed."""
from contextlib import closing
from math import pi, tau

import numpy as np
import pytest
from unienv_sim import Asset, ObjectSpec, Pose, SceneSpec, make_env, make_world
from unienv_sim.assets.ir import AssetIR, CollisionGeom, Inertial, Link, Sphere
from unienv_sim.conformance.scenes import host, initialize
from unienv_sim.errors import UnsupportedError
from unienv_sim_collection.scenes import JarLid, sample_jar_recipe, screw_top_jar


@pytest.fixture
def physics(collection_backend):
    if collection_backend not in ('mujoco', 'mjwarp'):
        pytest.skip('Requires a local runtime coupling backend')
    return collection_backend


def _world(physics, *extra, n=3):
    scene = SceneSpec(.02, objects=[screw_top_jar('jar', fixed=True), *extra])
    return make_world(scene, num_envs=n, physics=physics, render=False,
                      options={'timestep': .001, 'cone': 'elliptic', 'integrator': 'implicitfast', 'impratio': 10.})


def _load(w, values):
    # Hinge torque (N m), axial pull (N). No motors or position writes.
    if w.backend_name == 'mujoco':
        w.native_batch.bind('qfrc_applied')[:] = np.asarray(values, float)
    else:
        import torch
        target = w.tensor('qfrc_applied')
        target.copy_(torch.as_tensor(values, dtype=target.dtype, device=target.device))


def _unscrew(physics):
    history = []
    with closing(initialize(_world(physics))) as w:
        lid = JarLid(w, 'jar')
        _load(w, [[.08, 0], [.38, 0], [0, 2.]])
        for _ in range(60):
            for _ in range(20):
                w.step()
            lid.update()
            q = host(w.state()['jar']['joint_pos'])
            history.append(q.copy())
            # A small disturbance does not open it, nor can pulling bypass the thread.
            assert abs(q[0, 0]) < .001 and abs(q[0, 1]) < 1e-5
            assert abs(q[2, 1]) < 2e-5
            np.testing.assert_array_equal(host(lid.lid_removed()), [False, q[1, 0] >= tau * 1.25, False])
            assert q[1, 1] == pytest.approx(.004 * q[1, 0] / tau, abs=5e-6)
            if q[1, 0] >= tau * 1.25:
                break
        assert q[1, 0] >= tau * 1.25
        assert q[1, 1] == pytest.approx(.005, abs=.0001)
        _load(w, [[0, 0], [0, 1.], [0, 0]])
        for _ in range(60):
            w.step()
        history.append(host(w.state()['jar']['joint_pos']).copy())
        assert .10 < history[-1][1, 1] < .15
    return np.stack(history)


def test_torque_release_and_pull(physics):
    path = _unscrew(physics)
    if physics == 'mjwarp':
        np.testing.assert_allclose(path, _unscrew('mujoco'), atol=2e-5, rtol=2e-5)


def test_restore_mid_unscrew_and_after_release(physics):
    with closing(initialize(_world(physics))) as w:
        lid = JarLid(w, 'jar')
        w.write_state({'jar': {'joint_pos': [[pi, .002], [1.25*tau+.01, .005], [0., 0.]]}})
        lid.update()
        saved = w.state()
        record = w.record_state(level='L0')
        native = w.native_state()
        np.testing.assert_array_equal(host(record['physics']['jar']['coupling_active']), [[True], [False], [True]])
        for restore, packet in ((w.write_state, saved), (w.write_record_state, record), (w.write_native_state, native)):
            w.reset()
            assert not host(lid.lid_removed()).any()
            restore(packet)
            np.testing.assert_array_equal(host(lid.lid_removed()), [False, True, False])
            np.testing.assert_array_equal(host(w.state()['jar']['joint_pos']), host(saved['jar']['joint_pos']))
        if physics == 'mjwarp':
            sidecar = w.mujoco_sidecar()
            for i in [0, 1, 2]:
                assert bool(sidecar.sync(i)[1].eq_active[0]) == (i != 1)
        # Reversing the turn alone does not re-engage the thread.
        w.write_state({'jar': {'joint_pos': [[0., .05]]}}, mask=[False, True, False])
        lid.update()
        mask = np.array([True, False, True])
        w.set_coupling_active('jar', 'lid_lift', [False, True], mask=mask)
        flags = w.coupling_active('jar', 'lid_lift', mask=mask)
        np.testing.assert_array_equal(host(flags), [False, True])
        flags[:] = True
        np.testing.assert_array_equal(host(lid.lid_removed()), [True, True, False])
        w.reset(mask=mask)
        np.testing.assert_array_equal(host(lid.lid_removed()), [False, True, False])
        with pytest.raises(ValueError, match='bool'):
            w.set_coupling_active('jar', 'lid_lift', [1, 0, 1])
        with pytest.raises(ValueError, match='bool'):
            w.set_coupling_active('jar', 'lid_lift', [True], mask=mask)
        with pytest.raises(ValueError, match='follower'):
            w.coupling_active('jar', 'lid_turn')


def test_control_step_latches_and_reset_reengages(physics):
    w = _world(physics, n=1)
    lid = JarLid(w, 'jar')
    with closing(make_env(w, [lid])) as env:
        env.reset()
        w.write_state({'jar': {'joint_pos': [[1.25*tau+.02, .005]]}})
        env.step(None)
        assert host(lid.lid_removed()).item()
        env.reset()
        assert not host(lid.lid_removed()).item()


def test_hollow_jar(physics):
    bead = Link('bead', Inertial(.01, inertia=(4e-7, 4e-7, 4e-7, 0., 0., 0.)),
                collisions=(CollisionGeom('bead', Sphere(.01)),))
    obj = ObjectSpec('ball', Asset(AssetIR('ball', 'bead', (bead,))), pose=Pose((0., 0., .06)))
    with closing(initialize(_world(physics, obj, n=1))) as w:
        for _ in range(350):
            w.step()
        assert host(w.state()['ball']['root_pose'])[0, 2] == pytest.approx(.014, abs=.001)


def test_recipes_and_refusal():
    rng = np.random.default_rng(42)
    recipe = sample_jar_recipe(rng)
    assert recipe == sample_jar_recipe(np.random.default_rng(42))
    assert .03 <= recipe['radius'] <= .06 and .08 <= recipe['height'] <= .18
    assert .003 <= recipe['pitch'] <= .005 and 1 <= recipe['turns'] <= 1.5
    with pytest.raises(ValueError):
        screw_top_jar('jar', lid_height=.001)
    scene = SceneSpec(.02, objects=[screw_top_jar('jar', **recipe)])
    with closing(make_world(scene, physics='mjx', render=False, num_envs=1)) as world:
        with pytest.raises(UnsupportedError, match='coupling'):
            JarLid(world, 'jar')
