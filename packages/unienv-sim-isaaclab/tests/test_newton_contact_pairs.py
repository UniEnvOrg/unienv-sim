"""Small graph-replay checks. Full CPU/adapter matrix: scripts/contact_pairs_parity.py."""
from dataclasses import replace
from itertools import product
import warnings

import numpy as np
import pytest
from unienv_sim import ContactPairsSpec, ObjectSpec, Pose, UnsupportedError
from unienv_sim.conformance.scenes import asset, contact_scene, host, initialize

pytestmark = [pytest.mark.gpu, pytest.mark.newton]


def _build(factory, backend, count=1, *, capacity=512, union=True, union_forces=True, height=.0899,
           sensor=False, debug=False, **options):
    scene = contact_scene()
    boxes = [ObjectSpec(f'box{i}', asset('box.urdf'), pose=Pose((.2 * i, 0, height))) for i in range(count)]
    pairs = ContactPairsSpec(capacity, union, union_forces)
    scene = replace(scene, objects=[scene.objects[0], *boxes], contact_pairs=pairs)
    world = factory(scene, physics=backend, render=False, num_envs=2, debug=debug,
                    options={'timestep': .002, 'solver': {'enable_multiccd': True}, **options})
    if sensor:
        from unienv_sim import NativeElement
        contact = {'type': 'contact_group', 'entity': f'box{count - 1}', 'bodies': ['box']}
        world.scene.add_native_element(NativeElement('touch', 'isaaclab-newton:physics', 'sensor', contact))
    return initialize(world)


def test_snapshot_and_transient(isaac_backend, isaac_world):
    import mujoco as mj

    w = _build(isaac_world, isaac_backend)
    assert not host(w.contact_pairs().valid).any()
    w.step()
    r = w.contact_pairs()
    names = w.contact_pair_names
    assert (host(r.count) == 1).all() and (host(r.points)[:, 0] == 4).all()
    assert names[int(r.a[0, 0])][0] == 'box0' and names[int(r.b[0, 0])][0] == 'floor'
    np.testing.assert_allclose(host(r.normal)[0, 0], [0., 0., -1.], atol=1.e-6)
    # Independent CPU MuJoCo solve from the same initial poses and masses.
    model = mj.MjModel.from_xml_string('''<mujoco><option timestep=".002"/>
      <worldbody><geom type="box" size="5 5 .05" pos="0 0 -.05"/>
        <body pos="0 0 .0899"><freejoint/><geom type="box" size=".04 .07 .09" mass="2"/></body>
      </worldbody></mujoco>''')
    data = mj.MjData(model)
    mj.mj_step(model, data)
    total = 0.
    force = np.zeros(6)
    for i in range(data.ncon):
        mj.mj_contactForce(model, data, i, force)
        total += force[0]
    assert total > 0.
    np.testing.assert_allclose(host(r.normal_force)[:, 0], total, rtol=.05)
    np.testing.assert_allclose(host(r.dist)[:, 0], min(data.contact.dist), atol=1.e-4)
    assert not host(w.contact_pairs().union_steps).any()
    w.reset()
    w.write_state({'box0': {'root_twist': [[0., 0., .5, 0., 0., 0.]]}}, mask=[True, False])
    w.step()
    w.step()
    brief = w.contact_pairs(clear_union=False)
    assert host(brief.count).tolist() == [0, 1]
    assert host(brief.union.count).tolist() == [1, 1]
    assert host(brief.union_steps).tolist() == [2, 2]
    w.reset(mask=[False, True])
    partial = w.contact_pairs()
    assert host(partial.valid).tolist() == [True, False]
    assert host(partial.union_steps).tolist() == [2, 0]
    w.write_state({'box0': {'root_twist': np.zeros((1, 6))}}, mask=[True, False])
    invalid = w.contact_pairs()
    assert not host(invalid.valid).any() and np.isnan(host(invalid.normal)).all()
    assert host(brief.union_steps).tolist() == [2, 2]


def test_compaction_preserves_native_order(isaac_backend):
    import warp as wp
    from unienv_sim.world._mjwarp_pairs import compact_solved

    # Mixed rows across thread blocks, including a heavily populated row,
    # non-solved candidates and trailing storage from the previous solve.
    n, capacity, active = 5, 512, 455
    rows = np.arange(capacity, dtype=np.int32) % n
    rows[::4] = 0
    solved = np.arange(capacity) % 3 != 0
    address = np.where(solved, 0, -1).astype(np.int32)[:, None]
    inputs = [wp.array(x, device='cuda') for x in (np.array([active], np.int32), rows, address)]
    links = wp.zeros(n + capacity, dtype=int, device='cuda')
    for _ in range(3):
        links.zero_()
        wp.launch(compact_solved, dim=capacity, inputs=[*inputs, links], device='cuda')
        host_links = links.numpy()
        for row in range(n):
            slot = row
            for i in np.flatnonzero((rows[:active] == row) & solved[:active]):
                assert host_links[slot] == capacity - i
                slot = n + i
            assert host_links[slot] == 0


def test_overflow(isaac_backend, isaac_world):
    w = _build(isaac_world, isaac_backend, 6, capacity=4, debug=True)
    w.step()
    w.step()
    with pytest.warns(RuntimeWarning, match='capacity') as caught:
        r = w.contact_pairs()
        w.contact_pairs()
    assert len(caught) == 1
    for table in (r, r.union):
        assert host(table.count).tolist() == [4, 4] and host(table.overflow).tolist() == [2, 2]
        assert host(table.a)[0].tolist() == [0, 1, 2, 3]
        assert host(table.b)[0].tolist() == [6] * 4


def test_native_overflow(isaac_backend, isaac_world):
    w = _build(isaac_world, isaac_backend, 6, newton_contact_capacity=2, union=False, height=.2, debug=True)
    w.write_state({f"box{i}": {"root_pose": [[.2 * i, 0, .0899, 1, 0, 0, 0]] * 2} for i in range(6)})
    w.step()
    with pytest.warns(RuntimeWarning, match='newton_contact_capacity from 2 to 4'):
        r = w.contact_pairs()
    assert host(r.native_overflow).all()
    assert r.union is r.union_steps is None
    # MJWarp broadcasts the shared pool flag. No row can be blamed for it.
    with pytest.warns(RuntimeWarning, match=r'substeps per row \{\}, global \(shared\) [1-9]'):
        w.state(mask=[True, False])


def test_refuse_unobservable_overflow(isaac_backend, isaac_world):
    with pytest.raises(UnsupportedError, match='newton_contact_pipeline'):
        _build(isaac_world, isaac_backend, newton_contact_pipeline='newton')


@pytest.mark.parametrize('forces', [True, False])
def test_collision_refresh_and_union_mask(isaac_backend, isaac_world, forces):
    from unienv_sim_isaaclab._identity import mjwarp_solver

    def trial(refresh):
        w = _build(isaac_world, isaac_backend, union_forces=forces)
        data = mjwarp_solver(w).mjw_data

        def state():
            return [getattr(data, name).numpy().tobytes() for name in ('time', 'qpos', 'qvel', 'act', 'ctrl')]

        w.reset()
        if refresh:
            assert host(w.contact_pairs(refresh='collision').count).tolist() == [1, 1]
        w.write_state({'box0': {'root_pose': [[0., 0., .2, 1., 0., 0., 0.]]}}, mask=[True, False])
        if refresh:
            before = state()
            r = w.contact_pairs(refresh='collision')
            assert state() == before
            assert r.solved is False and host(r.valid).all()
            assert host(r.count).tolist() == [0, 1]
            assert host(r.dist)[1, 0] == pytest.approx(-.0001, abs=1.e-7)
            assert np.isnan(host(r.normal_force)[1, 0])
            assert not host(w.contact_pairs().valid).any()
        w.step()
        w.step()
        if refresh:
            r = w.contact_pairs(refresh='collision')
            assert host(r.union_steps).tolist() == [2, 2]
            r.union.dist.fill_(1.)
        r = w.contact_pairs()
        assert r.solved is True and host(r.normal_force)[1, 0] > 0.
        assert host(r.union_steps).tolist() == [2, 2] and host(r.union.dist)[1, 0] < 0.
        assert bool(np.isfinite(host(r.union.normal_force)[1, 0])) == forces
        w.step()
        result = state()
        w.close()
        return result

    assert trial(False) == trial(True)


def test_native_flags(isaac_backend, isaac_world, caplog):
    import logging
    import warnings
    import mujoco_warp as mjw
    import warp as wp
    from unienv_sim.world._mjwarp_pairs import _overflow_masks, reduce_pairs

    assert _overflow_masks(object())[:2] == (0, -1)
    w = _build(isaac_world, isaac_backend, debug=True)
    r = w._pair_reader
    ls = int(mjw.OverflowType.LS_ITERATIONS)
    it = int(mjw.OverflowType.ITERATIONS)
    narrow = int(mjw.OverflowType.NARROWPHASE)

    def inject(flags, nacon=0, ncollision=0, nefc=(0, 0)):
        # Synthetic kernel inputs; leave live solver data untouched.
        def ints(values):
            return wp.array(values, dtype=int, device=r.device)

        bits = ints(flags)
        empty = [wp.zeros(4, dtype=t, device=r.device) for t in
                 (wp.vec2i, float, wp.mat33, wp.spatial_vector)]
        wp.launch(reduce_pairs, dim=2, block_dim=1, device=r.device,
                  inputs=[ints([nacon]), ints([ncollision]), bits, ints(nefc), 10, r.solver_mask, r.capacity_mask,
                          wp.zeros(6, dtype=int, device=r.device), *empty, r.indices, r.width,
                          r.snapshot, r.history, True, r.steps, r.device_valid, False, None, -1])
        assert bits.numpy().tolist() == flags

    with warnings.catch_warnings(), caplog.at_level(logging.DEBUG, logger='unienv_sim_isaaclab._contact_pairs'):
        warnings.simplefilter('error', RuntimeWarning)
        inject([ls, ls])
        assert host(w.contact_pairs(refresh='collision').solver_warnings).tolist() == [ls, ls]
        first = w.contact_pairs(clear_union=False)
        assert host(first.solver_warnings).tolist() == [ls, ls]
        assert not host(first.native_overflow).any() and not host(first.union.native_overflow).any()
        inject([ls, ls | it])
        second = w.contact_pairs()
        assert host(second.solver_warnings).tolist() == [0, it]
        assert host(second.solver_warnings_cumulative).tolist() == [ls, ls | it]
        w.reset(mask=[True, False])
        assert host(w.contact_pairs().solver_warnings_cumulative).tolist() == [0, ls | it]
        inject([ls, ls | it])
        assert host(w.contact_pairs().solver_warnings).tolist() == [ls, 0]
        assert caplog.text.count('MJWarp solver warning: LS_ITERATIONS') == 1

    flags = [narrow, 1 << 20]
    inject(flags)
    with pytest.warns(RuntimeWarning, match='newton_contact_capacity'):
        assert host(w.contact_pairs().native_overflow).all()
    inject(flags)
    assert host(w.contact_pairs().native_overflow).all()  # flags are fresh on every Newton solve
    flags = [0, 0]
    for _ in range(2):
        inject(flags, nefc=(10, 1))
        assert host(w.contact_pairs().native_overflow).tolist() == [True, False]
        inject(flags, ncollision=4)
        assert host(w.contact_pairs().native_overflow).all()
        inject(flags, nacon=4)
        assert host(w.contact_pairs().native_overflow).all()


@pytest.mark.parametrize('adapter', [True, False])
def test_first_step_capacity(isaac_backend, isaac_world, caplog, adapter):
    options = {'solver': {'njmax': 48, 'cone': 'pyramidal', 'enable_multiccd': True}}
    if adapter:
        options['newton_contact_capacity'] = 12
    else:
        options['solver']['nconmax'] = 12
    w = _build(isaac_world, isaac_backend, **options)

    def report():
        return w.build_report()['native_options']['physics']['effective']

    assert report()['newton_contact_first_step_peak'] is None
    assert report()['newton_collision_first_step_peak'] is None
    assert report()['newton_constraint_first_step_peak'] is None
    w.step()
    first = report()
    assert first['newton_contact_capacity_source'] == 'explicit'
    assert first['newton_contact_s0_peak'] is None and not first['newton_contact_rebuilt']
    assert first['newton_contact_probe_seconds'] == first['newton_contact_rebuild_seconds'] == 0
    assert first['newton_contact_capacity'] == 12
    assert first['newton_contact_first_step_peak'] == 4
    assert first['newton_collision_s0_peak'] is None
    assert first['newton_collision_first_step_peak'] == 1
    assert first['newton_constraint_first_step_peak'] == 16
    w.reset()
    w.step()
    w.write_state({'box0': {'root_pose': [[0, 0, 1, 1, 0, 0, 0]] * 2}})
    w.step()
    assert report() == first
    message, = [m for m in caplog.messages if 'first step used' in m]
    assert '25%' in message
    assert 'newton_contact_capacity=16' in message and 'solver.njmax=64' in message


@pytest.mark.parametrize('explicit_rows', [False, True])
def test_s0_rebuild_and_push(isaac_backend, isaac_world, explicit_rows):
    from unienv_sim_isaaclab._identity import mjwarp_solver

    # Nine four-point floor manifolds need 36 contact slots and 144 rows.
    # The seeded 128/300 budgets leave less than the requested 4x headroom.
    options = {'enable_multiccd': True, 'cone': 'pyramidal'}
    if explicit_rows:
        options['njmax'] = 400
    w = _build(isaac_world, isaac_backend, 9, solver=options, sensor=True)
    report = w.build_report()['native_options']['physics']['effective']
    assert report['newton_contact_capacity_source'] == 'auto_s0'
    assert report['newton_contact_rebuilt'] and report['newton_contact_rebuild_seconds'] > 0
    assert report['newton_contact_probe_seconds'] > 0
    assert report['newton_contact_s0_peak'] == 36 and report['newton_constraint_s0_peak'] == 144
    data = mjwarp_solver(w).mjw_data
    assert report['newton_contact_capacity'] == report['solver']['nconmax'] == data.naconmax // data.nworld == 256
    assert report['solver']['njmax'] == data.njmax == (400 if explicit_rows else 1024)
    # Push into the adjacent box, replaying the graph against the new buffers.
    w.write_state({'box0': {'root_twist': [[3., 0., 0., 0., 0., 0.]] * 2}})
    for _ in range(40):
        w.step()
    r = w.contact_pairs()
    assert (host(r.union.count) > 9).all()
    assert not host(r.union.native_overflow).any()
    assert not host(r.union.overflow).any()
    sensor = w.native_element('touch')['box']
    assert (host(sensor.data.net_forces_w.torch)[:, 0, 2] > 1.).all()


@pytest.mark.parametrize('explicit', [False, True])
def test_broadphase_capacity(isaac_backend, isaac_world, caplog, explicit):
    from unienv_sim import Asset
    from unienv_sim.assets import AssetIR, CollisionGeom, Inertial, Link, Sphere

    # The sphere bounds overlap the box at each vertical edge, but the
    # surfaces are sqrt(2)*.11 - .12 m apart, beyond the .02 m pair gap.
    positions = product((-.15, .15), (-.18, .18), (-.03, -.01, .01, .03))
    dots = tuple(CollisionGeom(f'dot{i}', Sphere(.12), origin=Pose(pos)) for i, pos in enumerate(positions))
    link = Link('base', Inertial(1., inertia=(.01, .01, .01, 0., 0., 0.)), collisions=dots)
    frame = ObjectSpec('frame', Asset(AssetIR('frame', 'base', (link,))), fixed=True)
    scene = replace(contact_scene(), objects=[frame, ObjectSpec('box', asset('box.urdf'))])
    options = {'newton_contact_capacity': 48} if explicit else {}
    w = initialize(isaac_world(scene, physics=isaac_backend, render=False, num_envs=2, options=options))
    w.step()
    report = w.build_report()['native_options']['physics']['effective']
    assert report['newton_contact_first_step_peak'] == 0
    assert report['newton_collision_first_step_peak'] == 16
    warnings = [m for m in caplog.messages if 'first step used' in m]
    if explicit:
        assert report['newton_contact_capacity'] == 48
        assert len(warnings) == 1 and '16/48 used; consider newton_contact_capacity=64' in warnings[0]
    else:
        assert report['newton_contact_s0_peak'] == 0
        assert report['newton_collision_s0_peak'] == 16
        assert not report['newton_contact_rebuilt'] and report['newton_contact_capacity'] == 128
        assert not warnings


@pytest.mark.parametrize('union', [False, True])
@pytest.mark.parametrize('boundary', ['reset', 'reload', 'close'])
def test_unread_overflow_during_graph_replay(isaac_backend, isaac_world, union, boundary):
    w = _build(isaac_world, isaac_backend, 6, capacity=4, union=union)
    for _ in range(3):
        w.step()
    # Neither invalidation nor an intervening clean solve can erase the warning.
    w.write_state({f'box{i}': {'root_pose': [[.2 * i, 0, .3, 1, 0, 0, 0]] * 2} for i in range(6)})
    w.step()
    with warnings.catch_warnings():
        warnings.simplefilter('error', RuntimeWarning)
        for mask in ([True, False], [False, True]):
            w.reset(mask=mask)
    with pytest.warns(RuntimeWarning, match='contact_pairs.capacity .*since the last report'):
        getattr(w, boundary)()


@pytest.mark.parametrize('debug', [False, True])
def test_solver_overflow_masked_flush(isaac_backend, isaac_world, debug):
    w = _build(isaac_world, isaac_backend, 6, debug=debug, solver={'njmax': 4}, height=.2)
    w.write_state({f'box{i}': {'root_pose': [[.2 * i, 0, .0899, 1, 0, 0, 0]] * 2} for i in range(6)})
    for _ in range(2):
        w.step()
    if debug:
        with pytest.warns(RuntimeWarning, match=r'substeps per row \{0: [0-9]+\}'):
            w.state(mask=[True, False])
        with pytest.warns(RuntimeWarning, match=r'substeps per row \{1: [0-9]+\}'):
            w.reset(mask=[False, True])
    else:
        with warnings.catch_warnings():
            warnings.simplefilter('error', RuntimeWarning)
            w.reset(mask=[True, False])
            w.reset(mask=[False, True])
        with pytest.warns(RuntimeWarning, match=r'substeps per row \{0: [0-9]+, 1: [0-9]+\}.*since the last report'):
            w.close()


@pytest.mark.parametrize('nativeccd', [False, True])
def test_resting_box_nativeccd(isaac_backend, isaac_world, nativeccd):
    """Near-aligned boxes that lost support with generic CCD, including at the origin."""
    import mujoco as mj
    from unienv_sim_isaaclab._identity import mjwarp_solver

    scene = replace(contact_scene(), contact_pairs=ContactPairsSpec(8))
    options = {'env_spacing': 16., 'timestep': .002}
    if nativeccd:
        options['newton_nativeccd'] = True
    world = initialize(isaac_world(scene, physics=isaac_backend, render=False, num_envs=4, options=options))
    solver = mjwarp_solver(world)
    bit = mj.mjtDisableBit.mjDSBL_NATIVECCD
    assert bool(solver.mjw_model.opt.disableflags & bit) is not nativeccd
    recorded = world.recorded_scene()
    assert recorded.metadata['native_options']['physics']['effective']['newton_nativeccd'] is nativeccd
    if nativeccd:
        assert recorded.physics.backends['isaaclab-newton:physics']['adapter']['newton_nativeccd'] is True
    # Preintegration pose from a standalone 4.1 box-box CCD failure (0.596 mm penetration).
    pose = [0., 0., .089403607, 1., 3.0019994e-8, -1.5974178e-8, -3.5016718e-8]
    world.write_state({'box': {'root_pose': np.tile(pose, (4, 1))}})
    sidecar = world.mujoco_sidecar()
    models = [sidecar.sync(i) for i in range(4)]
    assert all(bool(m.opt.disableflags & bit) is not nativeccd for m, _ in models)
    if not nativeccd:
        assert set(solver.mjw_data.mocap_pos.numpy()[:, 0, 0]) == {0., 16.}
        assert all(d.ncon == 4 for _, d in models)
        world.step()
        np.testing.assert_array_equal(host(world.contact_pairs().points)[:, 0], 4)


def test_park_s0_sizes_active_assignments_only(isaac_backend, isaac_world):
    from unienv_sim import ObjectSlot

    # Two choices overlap exactly, but are never active together. One other
    # choice misses the floor. The peak is one floor manifold, not three.
    scene = contact_scene()
    choices = [ObjectSpec(f'item{i}', asset('box.urdf'), pose=Pose((0, 0, z)))
               for i, z in enumerate((.0899, .0899, 1.))]
    slot = ObjectSlot('slot', choices, mode='park', p=[.25, .25, .5])
    scene = replace(scene, objects=scene.objects[:1], slots=[slot])
    w = initialize(isaac_world(scene, physics=isaac_backend, render=False, num_envs=16), seed=123)
    ids = host(w.state()['slot']['choice'])
    assert set(ids) == {0, 1, 2}
    report = w.build_report()['native_options']['physics']['effective']
    assert report['newton_contact_s0_peak'] == 4
    assert report['newton_constraint_s0_peak'] == 16
    assert report['newton_moving_colliders'] == 1  # not all three choices
    assert report['newton_contact_floor'] == 128
    assert report['park_assignments_sampled'] == report['park_assignments_total'] == 3


def test_park_drops_wrenches_and_warmstart_on_thaw(isaac_backend, isaac_world):
    import torch
    from unienv_sim import ObjectSlot, SceneSpec

    box = asset('box.urdf')
    slot = ObjectSlot('slot', [ObjectSpec(key, box, pose=Pose((0., 0., 1.))) for key in ('a', 'b')],
                      mode='park', p=[1., 0.], allow_empty=True)
    w = initialize(isaac_world(SceneSpec(.002, slots=[slot]), physics=isaac_backend, render=False, num_envs=2))
    w.write_state({'slot': {'choice': [-1, 1]}})
    assert host(w.state()['slot']['root_pose'])[1, 2] == 1.
    b = w.native_assets['slot/b']
    force = torch.zeros((2, 1, 3), device=w.device)
    force[:, 0, 0] = 10.
    b.permanent_wrench_composer.add_forces_and_torques_index(forces=force)
    for _ in range(5):
        w.step()
    assert b.data.root_link_vel_w.torch[1, 0] > 0.
    assert not b.data.root_link_vel_w.torch[0].any()
    d = w.native.backend_manager.backend.solver.mjw_data
    assert not d.qacc_warmstart.numpy()[0].any()
    w.write_state({'slot': {'choice': [1]}}, mask=[True, False])
    w.step()
    # Row one still receives the permanent wrench; row zero sees only gravity.
    vx = b.data.root_link_vel_w.torch[:, 0]
    assert vx[0] == 0. and vx[1] > 0.
    assert b.data.root_link_vel_w.torch[0, 2] < 0.


def test_park_close_then_rebuild(isaac_backend, isaac_world):
    from unienv_sim import ObjectSlot, SceneSpec

    for n in (2, 3):
        slot = ObjectSlot('slot', [ObjectSpec(k, asset('box.urdf')) for k in ('a', 'b')], mode='park', p=[1., 0.])
        w = initialize(isaac_world(SceneSpec(.002, slots=[slot]), physics=isaac_backend, render=False, num_envs=n))
        w.step()
        backend = w.native.backend_manager.backend
        callbacks = backend.post_solver_substep_callbacks
        park = w._park_callback
        assert park in callbacks
        w.close()
        assert park not in callbacks


@pytest.mark.parametrize('touch', [False, True])
def test_s0_probes_sampled_joints_and_reference_not_builder_zero(isaac_backend, isaac_world, touch):
    from unienv_sim import Asset, Choice, RobotSpec, SceneSpec
    from unienv_sim.assets.ir import AssetIR, Box, CollisionGeom, Inertial, Joint, JointLimits, Link, Sphere

    # q=0 (Newton's builder state) would put the tip into the floor. Both
    # reference and first-reset positions clear it unless we sample .001.
    mass = Inertial(1., inertia=(.001, .001, .001, 0., 0., 0.))
    links = (Link('base', mass, collisions=(CollisionGeom('base', Sphere(.01)),)),
             Link('tip', mass, collisions=(CollisionGeom('tip', Sphere(.02)),)))
    slide = Joint('slide', 'prismatic', 'base', 'tip', Pose((.15, 0, .118)), axis=(0., 0., 1.),
                  limits=JointLimits(-.5, .5), default_position=.1)
    robot = RobotSpec('arm', Asset(AssetIR('slider', 'base', links, (slide,))),
                      initial_joint_positions={'slide': Choice([.2, .001 if touch else .3])})
    floor = Link('pad', mass, collisions=(CollisionGeom('pad', Box((.1, .1, .05))),))
    pad = ObjectSpec('table', Asset(AssetIR('table', 'pad', (floor,))), fixed=True, pose=Pose((.15, 0., -.025)))
    scene = SceneSpec(.02, robots=[robot], objects=[pad])
    w = initialize(isaac_world(scene, physics=isaac_backend, render=False, num_envs=16), seed=123)
    report = w.build_report()['native_options']['physics']['effective']
    assert len(np.unique(host(w.state()['arm']['joint_pos']))) == 2
    assert report['initial_assignments_total'] == report['initial_assignments_sampled'] == 3
    assert report['newton_contact_s0_peak'] == int(touch)
