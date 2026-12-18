"""Filters for Newton's locked free bodies and world-welded robot bases."""
from dataclasses import replace

import pytest

from unienv_sim import ContactPairsSpec, ObjectSpec, Pose
from unienv_sim.conformance.scenes import arm_scene, asset, contact_scene, host, initialize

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
    contacts = w.native.physics_manager.get_contacts()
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
    expected = set()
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
        expected.update((a, b) for a in static for b in support)
    before = set(builder.shape_collision_filter_pairs)
    assert filter_immovable(builder) == (3, 6)
    assert set(builder.shape_collision_filter_pairs) - before == expected
