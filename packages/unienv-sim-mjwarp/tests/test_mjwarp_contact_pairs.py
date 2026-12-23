"""Standalone MJWarp pair snapshots and per-physics-substep unions."""
from contextlib import closing
from dataclasses import replace
import importlib.util
import warnings

import numpy as np
import pytest
import torch
from unienv_sim import ContactPairsSpec, ObjectSpec, Pose, make_world
from unienv_sim.conformance.scenes import arm_scene, asset, contact_scene, host, initialize

pytestmark = pytest.mark.skipif(not torch.cuda.is_available() or importlib.util.find_spec('mujoco_warp') is None,
                                reason='requires MJWarp and CUDA')


def _world(backend='mjwarp', *, count=2, capacity=8, union=True, forces=True, height=.0899, debug=False, **options):
    scene = contact_scene()
    boxes = [ObjectSpec(f'box{i}', asset('box.urdf'), pose=Pose((.2 * i, 0, height))) for i in range(count)]
    scene = replace(scene, objects=[scene.objects[0], *boxes], contact_pairs=ContactPairsSpec(capacity, union, forces))
    return initialize(make_world(scene, physics=backend, render=False, num_envs=2, debug=debug,
                                 options={'timestep': .002, **options}))


def _compare(a, b):
    for field in ('count', 'overflow', 'a', 'b', 'points', 'skipped_flex', 'native_overflow'):
        np.testing.assert_equal(host(getattr(a, field)), host(getattr(b, field)))
    for field in ('dist', 'normal', 'normal_force'):
        np.testing.assert_allclose(host(getattr(a, field)), host(getattr(b, field)), rtol=2e-4, atol=2e-6)


@pytest.mark.parametrize('cone', ['pyramidal', 'elliptic'])
@pytest.mark.parametrize('union', [False, True])
def test_cpu_parity_multiple_solves_and_transient(cone, union):
    options = dict(cone=cone, substeps=2, union=union)
    with closing(_world('mujoco', **options)) as cpu, closing(_world(**options)) as gpu:
        assert cpu.contact_pair_names == gpu.contact_pair_names
        for w in (cpu, gpu):
            w.write_state({'box0': {'root_twist': [[0., 0., .5, 0., 0., 0.]]}}, mask=[True, False])
        for _ in range(3):
            cpu.step()
            gpu.step()
            a, b = cpu.contact_pairs(clear_union=False), gpu.contact_pairs(clear_union=False)
            _compare(a, b)
            if union:
                _compare(a.union, b.union)
        assert host(b.count).tolist() == [1, 2]
        if union:
            assert host(b.union.count).tolist() == [2, 2]
            assert host(b.union_steps).tolist() == [6, 6]
        assert host(b.points)[1, 0] == 4 and host(b.normal_force)[1, 0] > 0.


@pytest.mark.parametrize('union,forces', [(True, True), (True, False), (False, True)])
def test_refresh_does_not_affect_solver_or_readings(union, forces):
    def trial(refresh):
        with closing(_world(union=union, forces=forces)) as w:
            _, d = w.native

            def state():
                return [getattr(d, key).numpy().tobytes() for key in ('time', 'qpos', 'qvel', 'ctrl', 'qacc_warmstart')]

            w.step()
            w.write_state({'box0': {'root_pose': [[0., 0., .25, 1., 0., 0., 0.]]}}, mask=[True, False])
            if refresh:
                before = state()
                r = w.contact_pairs(refresh='collision')
                assert state() == before and not r.solved
                assert host(r.count).tolist() == [1, 2] and host(r.valid).all()
                assert np.isnan(host(r.normal_force)[:, 0]).all()
                if union:
                    r.union.dist.fill_(1.)
            saved = w.contact_pairs(clear_union=False)
            assert host(saved.valid).tolist() == [False, True] and host(saved.count).tolist() == [0, 2]
            if union:
                assert host(saved.union_steps).tolist() == [0, 1] and host(saved.union.dist)[1, 0] < 0.
                assert bool(np.isfinite(host(saved.union.normal_force)[1, 0])) == forces
            w.step()
            if refresh:
                w.contact_pairs(refresh='collision')
            w.step()
            assert host(w.contact_pairs().normal_force)[1, 0] > 0.
            return state()

    with torch.cuda.stream(torch.cuda.Stream()):
        assert trial(False) == trial(True)


def test_snapshot_survives_other_row_reset_and_checkpoint():
    with closing(_world(union=False)) as w:
        state = w.native_state(mask=[True, False])
        for reset in (True, False):
            w.step()
            if reset:
                w.reset(mask=[True, False])
            else:
                w.write_native_state(state, mask=[True, False])
            r = w.contact_pairs()
            assert host(r.valid).tolist() == [False, True] and host(r.count).tolist() == [0, 2]
            assert host(r.normal_force)[1, 0] > 0.
            _compare(r, w.contact_pairs())


def test_scheduled_step_graph_collects_every_substep():
    scene = replace(arm_scene(), contact_pairs=ContactPairsSpec())
    with closing(initialize(make_world(scene, physics='mjwarp', num_envs=2, render=False,
                                       options={'substeps': 2}))) as w:
        for ticks in (3, 4):
            with w.control_interval(ticks, ticks * w.world_timestep):
                w.stage_targets(('arm', 'position', (0, 1)), np.zeros((2, 2)), switch_tick=np.array([[0, 1], [2, 0]]))
                for _ in range(ticks):
                    w.step()
            assert host(w.contact_pairs().union_steps).tolist() == [2 * ticks] * 2


def test_deferred_overflow_does_not_sync_on_read():
    with closing(_world(count=6, capacity=3)) as w:
        w.step()
        with warnings.catch_warnings():
            warnings.simplefilter('error', RuntimeWarning)
            mode = torch.cuda.get_sync_debug_mode()
            torch.cuda.set_sync_debug_mode('error')
            try:
                reading = w.contact_pairs()
                w.contact_pairs()
            finally:
                torch.cuda.set_sync_debug_mode(mode)
        assert host(reading.overflow).tolist() == [3, 3]
        with warnings.catch_warnings():
            warnings.simplefilter('error', RuntimeWarning)
            w.reset(mask=[True, False])
            w.reset(mask=[False, True])
        with pytest.warns(RuntimeWarning, match='Contact pairs overflow: increase contact_pairs.capacity') as caught:
            w.reset()
        assert len(caught) == 1
        with warnings.catch_warnings():
            warnings.simplefilter('error', RuntimeWarning)
            w.contact_pairs()
            w.reset()


def test_ordered_overflow_warns_once():
    with closing(_world(count=6, capacity=3, debug=True)) as w:
        w.step()
        w.step()
        with pytest.warns(RuntimeWarning, match='contact_pairs.capacity') as caught:
            r = w.contact_pairs()
            w.contact_pairs()
        assert len(caught) == 1
        for group in (r, r.union):
            assert host(group.overflow).tolist() == [3, 3]
            assert host(group.a)[0].tolist() == [0, 1, 2]
            assert host(group.b)[0].tolist() == [6, 6, 6]


@pytest.mark.parametrize('union', [False, True])
def test_native_overflow(union):
    with closing(_world(count=6, height=.2, nconmax=2, njmax=128, union=union, debug=True)) as w:
        w.write_state({f'box{i}': {'root_pose': [[.2 * i, 0., .0899, 1., 0., 0., 0.]] * 2} for i in range(6)})
        w.step()
        with pytest.warns(RuntimeWarning, match='nconmax from 2 to 4'):
            assert host(w.contact_pairs().native_overflow).all()


def test_solver_warning_edges_and_unknown_capacity_bits():
    import mujoco_warp as mjw
    import warp as wp
    from unienv_sim.world._mjwarp_pairs import track_status

    with closing(_world(union=False, debug=True)) as w:
        r = w._pair_reader
        _, d = w.native
        ls = int(mjw.OverflowType.LS_ITERATIONS)
        it = int(mjw.OverflowType.ITERATIONS)

        def inject(flags):
            bits = wp.array(flags, dtype=int, device=r.device)
            wp.launch(track_status, dim=2, device=r.device,
                      inputs=[d.nacon, d.ncollision, bits, d.nefc, d.njmax, d.naconmax,
                              r.solver_mask, r.capacity_mask, r.snapshot, r.device_valid])
            assert bits.numpy().tolist() == flags

        with warnings.catch_warnings():
            warnings.simplefilter('error', RuntimeWarning)
            inject([ls, it])
            assert host(w.contact_pairs(refresh='collision').solver_warnings).tolist() == [ls, it]
            assert host(w.contact_pairs().solver_warnings).tolist() == [ls, it]
            inject([ls, ls | it])
            x = w.contact_pairs()
            assert host(x.solver_warnings).tolist() == [0, ls]
            assert host(x.solver_warnings_cumulative).tolist() == [ls, ls | it]
            w.reset(mask=[True, False])
            assert host(w.contact_pairs().solver_warnings_cumulative).tolist() == [0, ls | it]
        inject([int(mjw.OverflowType.NARROWPHASE), 1 << 20])
        with pytest.warns(RuntimeWarning, match='native_overflow'):
            assert host(w.contact_pairs().native_overflow).all()


@pytest.mark.parametrize('union', [False, True])
def test_settled_cloth_force_matches_native_and_cpu(union):
    import mujoco_warp as mjw
    import warp as wp
    from unienv_sim import ClothGrid, DeformableSpec, SceneSpec

    towel = DeformableSpec('towel', 'cloth', ClothGrid((.06, .09), (4, 4)), pose=Pose((0., 0., .0949)))
    scene = SceneSpec(.001, objects=[ObjectSpec('table', asset('box.urdf'), fixed=True)],
                      deformables=[towel], contact_pairs=ContactPairsSpec(8, union))
    options = {'option': {'solver': 'cg', 'tolerance': 1e-6}}
    forces = []
    for backend in ('mujoco', 'mjwarp'):
        with closing(initialize(make_world(scene, physics=backend, render=False, options=options))) as w:
            for _ in range(120):
                w.step()
            r = w.contact_pairs()
            assert host(r.count)[0] == 1 and not host(r.skipped_flex)[0]
            assert w.contact_pair_names[host(r.a)[0, 0]][:2] == ('table', 'box')
            assert w.contact_pair_names[host(r.b)[0, 0]] == ('towel', 'surface', 'surface')
            forces.append(host(r.normal_force)[0, 0])
            if backend == 'mjwarp':
                m, d = w.native
                indices = np.flatnonzero(d.contact.efc_address.numpy()[:d.nacon.numpy()[0], 0] >= 0)
                assert host(r.points)[0, 0] == len(indices) > 0
                ids = wp.array(indices, dtype=int, device=d.qpos.device)
                native = wp.zeros(len(indices), dtype=wp.spatial_vector, device=d.qpos.device)
                mjw.contact_force(m, d, ids, False, native)
                np.testing.assert_allclose(forces[-1], np.abs(native.numpy()[:, 0]).sum(), rtol=2e-6)
    # CPU emits multiple points per triangle; Warp reduces contacts per vertex.
    # The equilibrium load, not the number of contact points, should agree.
    assert forces[0] > 0
    np.testing.assert_allclose(*forces, rtol=.005)


def test_thin_box_uses_top_face():
    """One washer segment tilted on a 40 mm slab. Convex CCD can hit its underside."""
    import mujoco as mj
    from unienv_sim import Asset, SceneSpec
    from unienv_sim.assets.ir import AssetIR, Box, CollisionGeom, Inertial, Link

    top = CollisionGeom('top', Box((1.2, .8, .04)), Pose((0., 0., -.02)))
    yaw = 2.748893572
    band = CollisionGeom('segment', Box((.003646282244, .003121445152, .0016)),
                         Pose((-.005564656804, .002304956318, .0008),
                              (np.cos(yaw / 2), 0., 0., np.sin(yaw / 2))))
    mass = Inertial(.0018093376394, (0., 0., .0007996994933),
                    (3.722226994e-8, 3.722226994e-8, 7.368497758e-8, 0., 0., 0.))
    slab = Asset(AssetIR('slab', 'base', (Link('base', collisions=(top,)),)))
    washer = Asset(AssetIR('washer', 'base', (Link('base', mass, collisions=(band,)),)))
    # Float32 pose captured immediately before a -41.608 mm, downward contact in MJWarp 4.1.0.
    pose = Pose((.00593621889, -6.547908e-8, .0000209516984),
                (.999998271, 5.816105e-7, -.00187965797, -2.302841e-6))
    scene = SceneSpec(.002, objects=[ObjectSpec('support', slab, fixed=True), ObjectSpec('ring', washer, pose=pose)])
    with closing(initialize(make_world(scene, physics='mjwarp', render=False))) as world:
        model, data = world.native
        assert model.opt.disableflags & int(mj.mjtDisableBit.mjDSBL_NATIVECCD)
        world.step()
        n = data.nacon.numpy()[0]
        assert n == 2
        assert np.all(data.contact.frame.numpy()[:n, 0, 2] > .999)
        np.testing.assert_allclose(sorted(data.contact.dist.numpy()[:n]), [-8.54e-6, -4.05e-6], atol=1e-7)


def test_explicit_disableflags_replace_box_default(caplog):
    import mujoco as mj
    from unienv_sim_mjwarp.world import _log_nativeccd_opt_out

    _log_nativeccd_opt_out.cache_clear()
    caplog.set_level('INFO', logger='unienv_sim_mjwarp.world')
    for flags in (['nativeccd', 'warmstart'], ['warmstart'], []):
        with closing(_world(option={'disableflags': flags})) as world:
            model, _ = world.native
            assert bool(model.opt.disableflags & int(mj.mjtDisableBit.mjDSBL_NATIVECCD)) == ('nativeccd' in flags)
            assert bool(model.opt.disableflags & int(mj.mjtDisableBit.mjDSBL_WARMSTART)) == ('warmstart' in flags)
    assert caplog.text.count('explicit option.disableflags replaces the default') == 1


def test_tactile_batch_retains_unreset_row_and_held_reading():
    from unienv_sim import make_env
    from unienv_sim.conformance.helpers import MASS, G, sensor_case
    from unienv_sim.nodes import TactileNode

    scene, params = sensor_case('Tactile')
    w = make_world(scene, physics='mjwarp', render=False, num_envs=2, options={'timestep': .002})
    pad = TactileNode(w, 'pad', **params)
    with make_env(w, [pad]) as env:
        env.reset()
        for _ in range(100):
            w.step()
        held = pad.get_observation()['pressure']
        expected = host(held).copy()
        late = w.bind_tactile_reader(*pad.mount, pad.pose, pad.size, (1, 1), pad.depth)
        np.testing.assert_allclose(host(late())[:, 0, 0] * .64, MASS * G, atol=.4)
        second = np.array([False, True])
        state = w.native_state(second)
        w.step()  # unread; a partial reset may clear the solver's whole contact array
        env.reset(mask=second)
        assert np.isnan(host(late())[1]).all()
        np.testing.assert_allclose(host(late())[0] * .64, MASS * G, atol=.4)
        w.write_native_state(state, second)
        np.testing.assert_allclose(host(late())[1] * .64, MASS * G, atol=.4)
        w.write_state({'box': {'root_pose': [[.18, .18, .4, 1., 0., 0., 0.]]}}, mask=second)
        w.step()
        assert not host(late())[1].any()
        np.testing.assert_array_equal(host(held), expected)
