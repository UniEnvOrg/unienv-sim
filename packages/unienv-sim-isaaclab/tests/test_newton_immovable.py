"""Filters for Newton's locked free bodies and world-welded robot bases."""
from dataclasses import replace

import pytest

from unienv_sim import ContactPairsSpec, ObjectSpec, Pose
from unienv_sim.conformance.scenes import arm_scene, asset, contact_scene, host, initialize
from unienv_sim_isaaclab import _lab_api as lab

pytestmark = [pytest.mark.gpu, pytest.mark.newton]


def _scene():
    floor, box = contact_scene().objects
    arm, = arm_scene().robots
    # The base intersects the floor by 3 mm and a fixed bracket by 3 mm.
    # The same bracket overlaps the mobile upper arm by 2 mm.
    bracket = ObjectSpec('bracket', asset('box.urdf'), fixed=True, pose=Pose((.117, 0., .114)))
    return replace(arm_scene(), robots=[replace(arm, base_pose=Pose((0., 0., .077)))],
                   objects=[floor, bracket, replace(box, pose=Pose((.6, 0., .0899)))])


def test_fixed_weld_filters(isaac_backend, isaac_world):
    import mujoco as mj

    scene = replace(_scene(), contact_pairs=ContactPairsSpec())
    w = initialize(isaac_world(scene, physics=isaac_backend, render=False, num_envs=2))
    opts = w.build_report()['native_options']['physics']['effective']
    assert opts['newton_immovable_pair_count'] == opts['newton_immovable_shape_pair_count'] == 3
    sc = w.mujoco_sidecar()
    expected = {(('arm', 'upper'), ('bracket', 'box')), (('box', 'box'), ('floor', 'world'))}
    for row in range(w.batch_size):
        m, d = sc.sync(row)
        base, = sc.geom_ids('arm', 'base', 'pedestal')
        bracket, = (i for i in range(m.ngeom) if sc.identity(i)[0] == 'bracket')
        floor, = (i for i in range(m.ngeom) if sc.identity(i)[0] == 'floor')
        ids = sorted(int(m.geom_bodyid[g]) for g in (base, bracket, floor))
        excludes = {(int(value) >> 16, int(value) & 65535) for value in m.exclude_signature}
        assert {(a, b) for a in ids for b in ids if a < b} <= excludes
        assert mj.mj_geomDistance(m, d, base, bracket, .1, None) == pytest.approx(-.003, abs=1e-6)
        raw = {tuple(sorted(sc.identity(i)[:2] for i in c.geom)) for c in d.contact if c.efc_address >= 0}
        assert raw == expected
    w.step()
    reading = w.contact_pairs()
    names = w.contact_pair_names
    assert host(reading.valid).all() and not host(reading.overflow).any()
    for row, count in enumerate(host(reading.count)):
        actual = {tuple(sorted((names[a][:2], names[b][:2]))) for a, b in zip(
            host(reading.a)[row, :count], host(reading.b)[row, :count], strict=True)}
        assert actual == expected


def test_newton_pipeline_honors_filters(isaac_backend, isaac_world):
    # ContactPairsSpec requires MJWarp collision, so inspect Newton's own
    # CollisionPipeline contact buffer when running with injected contacts.
    from unienv_sim_isaaclab._identity import geom_identity

    w = initialize(isaac_world(_scene(), physics=isaac_backend, render=False,
                               options={'newton_contact_pipeline': 'newton'}))
    w.step()
    opts = w.build_report()['native_options']['physics']['effective']
    assert opts['newton_contact_capacity_source'] == 'static'
    assert opts['newton_contact_s0_peak'] is None and not opts['newton_contact_rebuilt']
    assert opts['newton_contact_first_step_peak'] is not None
    contacts = lab.contacts(w)
    count = int(contacts.rigid_contact_count.numpy()[0])
    names = geom_identity(w).shape_identity
    pairs = {tuple(sorted((names[a][:2], names[b][:2]))) for a, b in zip(
        contacts.rigid_contact_shape0.numpy()[:count], contacts.rigid_contact_shape1.numpy()[:count], strict=True)}
    assert pairs == {(('arm', 'upper'), ('bracket', 'box')), (('box', 'box'), ('floor', 'world'))}


def test_world_weld_and_kinematic_groups():
    """Multiple fixed descendants, static geometry, and two colliders per support."""
    from newton import ModelBuilder
    from unienv_sim_isaaclab._newton_immovable import filter_immovable

    builder = ModelBuilder()
    ground = builder.add_shape_plane()
    shared = builder.add_shape_box(builder.add_body(is_kinematic=True))
    expected = {(ground, shared)}
    for _ in range(2):
        builder.begin_world()
        base = builder.add_link()
        frame = builder.add_link()
        joints = [builder.add_joint_fixed(-1, base), builder.add_joint_fixed(base, frame)]
        builder.add_articulation(joints)
        locked = builder.add_body(is_kinematic=True)
        movable = builder.add_body()
        static = [builder.add_shape_box(body) for body in (-1, base, frame)]
        support = [builder.add_shape_box(locked) for _ in range(2)]
        builder.add_shape_box(movable)
        builder.end_world()
        expected.update((a, b) for a in [ground, *static] for b in support)
        expected.update((shared, b) for b in [*static, *support])
    start = len(builder.shape_collision_filter_pairs)
    # Local and global static ground share body -1, not a shape index.
    assert filter_immovable(builder) == (7, 14)
    assert sorted(builder.shape_collision_filter_pairs[start:]) == sorted(expected)


def test_global_ground(isaac_backend, isaac_world):
    """A global plane must support only the moving box in each clone."""
    import mujoco as mj
    from isaaclab.physics import PhysicsEvent
    from isaaclab_newton.physics import NewtonBuilderCfg

    boxes = [ObjectSpec(name, asset('box.urdf'), fixed=fixed, pose=Pose((x, 0., .0899)))
             for name, x, fixed in [('locked', 0., True), ('moving', .3, False)]]
    scene = replace(contact_scene(), objects=boxes, contact_pairs=ContactPairsSpec())
    w = isaac_world(scene, physics=isaac_backend, render=False, num_envs=2)
    w.reload()
    w.reload_stage2()

    def ground(_):
        builder = w.native.get_or_create_backend(NewtonBuilderCfg(physics_cfg=w.native.cfg.physics))
        plane = builder.add_shape_plane(label='global_ground')
        assert builder.shape_world[plane] == -1

    handle = lab.manager(w).register_callback(ground, PhysicsEvent.MODEL_INIT, order=-1)
    try:
        w.after_reload()
    finally:
        handle.deregister()
    sc = w.mujoco_sidecar()
    for row in range(w.batch_size):
        m, d = sc.sync(row)
        plane, = (i for i in range(m.ngeom) if m.geom_type[i] == mj.mjtGeom.mjGEOM_PLANE)
        moving, = (i for i in range(m.ngeom) if sc.identity(i)[0] == 'moving')
        locked, = (i for i in range(m.ngeom) if sc.identity(i)[0] == 'locked')
        assert mj.mj_geomDistance(m, d, locked, plane, .1, None) < 0
        assert {frozenset(c.geom) for c in d.contact if c.efc_address >= 0} == {frozenset((moving, plane))}
    w.step()
    reading = w.contact_pairs()
    names = w.contact_pair_names
    assert host(reading.valid).all() and not host(reading.overflow).any()
    assert (host(reading.count) == 1).all()
    for a, b in zip(host(reading.a)[:, 0], host(reading.b)[:, 0], strict=True):
        assert {names[a], names[b]} == {sc.identity(plane), sc.identity(moving)}
    opts = w.build_report()['native_options']['physics']['effective']
    assert opts['newton_immovable_pair_count'] == opts['newton_immovable_shape_pair_count'] == 1
