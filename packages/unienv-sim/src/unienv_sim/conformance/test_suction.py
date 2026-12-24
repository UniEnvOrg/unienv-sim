"""Seal, soft constraint, overload and state lifetime, in the same public contract."""

from dataclasses import replace

import numpy as np
import pytest

from unienv_sim import (
    Asset,
    ObjectSlot,
    ObjectSpec,
    PhysicsSpec,
    Pose,
    RobotSpec,
    SceneSpec,
)
from unienv_sim.plugins import resolve_component

from .scenes import asset, host, initialize


@pytest.fixture
def suction(sim_backend, physics):
    if 'Suction' not in physics.components:
        pytest.skip('Suction not declared')
    pytest.importorskip('warp')
    return resolve_component(sim_backend, 'Suction')


def _scene(backend):
    ir = asset('box.urdf').ir
    body, = ir.links
    load = replace(body, inertial=replace(body.inertial, mass=1.))
    base = ObjectSpec('tool', Asset(ir), fixed=True, pose=Pose((0., 0., .4)))
    box = ObjectSpec('load', Asset(replace(ir, links=(load,))), pose=Pose((0., 0., .218)))
    return SceneSpec(.02, objects=[base, box], physics=PhysicsSpec(backends={backend: {'adapter': {'timestep': .002}}}))


def _cup(suction, w, name='cup', payloads=('load',), **kwargs):
    params = {'pose': Pose((0., 0., -.09), (0., 1., 0., 0.)), 'radius': .015,
                  'max_pull': 35., 'max_shear': 20., 'max_torque': 2.}
    return suction(w, name, 'tool', 'box', payloads, **(params | kwargs))


def _step(w, count=10, fold=True):
    with w.control_interval(count, count * w.world_timestep, fold=fold):
        for _ in range(count):
            w.step()


@pytest.mark.parametrize('n', [1, 3])
def test_suction_hold(suction, create_world, sim_backend, n):
    w = create_world(_scene(sim_backend), num_envs=n)
    cup = _cup(suction, w)
    initialize(w)
    cup.set(True)
    for _ in range(50):
        _step(w)
    np.testing.assert_array_equal(host(cup.attached), 0)
    np.testing.assert_allclose(host(cup.load)[:, 0], 9.81, rtol=.02)
    np.testing.assert_allclose(host(w.state()['load']['root_pose'])[:, 2], .218, atol=.0012)
    cup.set(False)
    _step(w)
    np.testing.assert_array_equal(host(cup.attached), -1)
    np.testing.assert_array_equal(host(cup.load), 0)
    assert (host(w.state()['load']['root_twist'])[:, 2] < -.15).all()


@pytest.mark.parametrize('geometry', ['primitive', 'mesh', 'scale', 'mjcf'])
def test_suction_lift(suction, create_world, sim_backend, geometry, tmp_path):
    from .helpers import mechanism

    scene = _scene(sim_backend)
    load = scene.objects[1]
    if geometry == 'scale':
        load = replace(load, scale=.8, mass=1., pose=Pose((0., 0., .236)))
    if geometry == 'mjcf':
        if sim_backend not in ('mujoco', 'mjwarp'):
            pytest.skip('verbatim MJCF-specific frame check')
        path = tmp_path / 'offset.xml'
        path.write_text('<mujoco><worldbody><body name="payload" pos="1.2 -.3 .2" quat=".5 .5 .5 .5">'
                        '<geom name="load" type="box" size=".04 .07 .09" mass="1"/>'
                        '</body></worldbody></mujoco>')
        # Scene placement composes with the authored MJCF base transform.
        load = replace(load, asset=str(path), pose=Pose((.3, -.2, -.982), (.5, -.5, -.5, -.5)))
    if geometry == 'mesh':
        import trimesh

        from unienv_sim.assets.ir import TriangleMesh

        ir = load.asset.ir
        link, = ir.links
        geom, = link.collisions
        box = trimesh.creation.box((.08, .14, .18))
        shape = TriangleMesh(tuple(map(tuple, box.vertices)), tuple(map(tuple, box.faces)))
        piece = replace(geom, geometry=shape, mesh_approximation='convex_hull')
        load = replace(load, asset=Asset(replace(ir, links=(replace(link, collisions=(piece,)),))))
    arm = mechanism(kind='position', kp=2500., kd=140.).ir
    vertical = replace(arm, joints=(replace(arm.joints[0], axis=(0., 0., 1.)),))
    tool = RobotSpec('tool', Asset(vertical), base_pose=Pose((0., 0., .375)))
    w = create_world(replace(scene, robots=[tool], objects=[load]), num_envs=1)
    cup = suction(w, 'cup', 'tool', 'carriage', ['load'], pose=Pose((0., 0., -.065), (0., 1., 0., 0.)),
                  radius=.015, max_pull=50., max_shear=20., max_torque=2.)
    initialize(w)
    cup.set(True)
    for j in range(25):
        w.set_actuator_targets('tool', 'position', [[.004 * (j + 1)]])
        _step(w)
    for _ in range(50):
        _step(w)
    assert host(cup.attached)[0] == 0
    assert host(w.state()['load']['root_pose'])[0, 2] > .3
    assert host(cup.load)[0, 0] == pytest.approx(9.81, rel=.02)


def test_suction_seal(suction, create_world, sim_backend):
    scene = _scene(sim_backend)
    other = replace(scene.objects[1], name='other', pose=Pose((1., 0., .218)))
    w = create_world(replace(scene, objects=[*scene.objects, other]), num_envs=6)
    cup = _cup(suction, w, payloads=['load', 'other'])
    initialize(w)
    # Good, edge, tilt, too far, too deep, rim straddles two boxes.
    poses = host(w.state()['load']['root_pose']).copy()
    poses[1, 0] = .03
    angle = np.deg2rad(25.)
    poses[2, 3:7] = [np.cos(angle / 2), 0., np.sin(angle / 2), 0.]
    poses[2, 2] = .308 - .09 / np.cos(angle)
    poses[3:5, 2] = [.2, .222]
    poses[5, 0] = -.036
    other = host(w.state()['other']['root_pose']).copy()
    other[5, 0] = .044
    w.write_state({'load': {'root_pose': poses}, 'other': {'root_pose': other}})
    cup.set(True)
    w.step()
    np.testing.assert_array_equal(host(cup.attached), [0, -1, -1, -1, -1, -1])


@pytest.mark.parametrize('limit', ['max_pull', 'max_shear', 'max_torque'])
def test_suction_break(suction, create_world, sim_backend, limit):
    w = create_world(_scene(sim_backend), num_envs=1)
    cup = _cup(suction, w, pose=Pose((.01, 0., -.09), (0., 1., 0., 0.)), **{limit: .03})
    initialize(w)
    if limit == 'max_shear':
        w.write_state({'load': {'root_twist': np.array([[.2, 0., 0., 0., 0., 0.]])}})
    cup.set(True)
    _step(w, 1)
    np.testing.assert_array_equal(host(cup.attached), -1)
    np.testing.assert_array_equal(host(cup.load), 0)
    # Command remains on but the seal is now out of reach.
    w.write_state({'load': {'root_pose': np.array([[0., 0., 0., 1., 0., 0., 0.]])}})
    _step(w)
    np.testing.assert_array_equal(host(cup.attached), -1)


@pytest.mark.parametrize('mode', ['park', 'native'])
def test_suction_rows(suction, create_world, sim_backend, physics, mode):
    if mode not in physics.capabilities.slot_modes:
        pytest.skip(f'{mode} slots not declared')
    scene = _scene(sim_backend)
    tool, box = scene.objects
    slot = ObjectSlot('slot', [box, replace(box, name='other')], mode=mode)
    w = create_world(replace(scene, objects=[tool], slots=[slot]), num_envs=3)
    cup = _cup(suction, w, payloads=['slot'])
    initialize(w)
    first, second, third = np.eye(3, dtype=bool)
    cup.set(True, mask=~first)
    _step(w, 1)
    np.testing.assert_array_equal(host(cup.attached), [-1, 0, 0])
    w.reset(mask=second)
    np.testing.assert_array_equal(host(cup.attached), [-1, -1, 0])
    choice = host(w.state()['slot']['choice'])[third]
    w.write_state({'slot': {'choice': 1 - choice}}, mask=third)
    np.testing.assert_array_equal(host(cup.attached), -1)
    _step(w, 1)
    np.testing.assert_array_equal(host(cup.attached), [-1, -1, 0])
    w.write_state({'slot': {'root_pose': host(w.state()['slot']['root_pose'])[third]}}, mask=third)
    np.testing.assert_array_equal(host(cup.attached), -1)


def test_suction_replay(suction, create_world, sim_backend):
    w = create_world(_scene(sim_backend), num_envs=2)
    cups = [_cup(suction, w, name=f'cup{i}', pose=Pose((0., y, -.09), (0., 1., 0., 0.)))
            for i, y in enumerate([-.02, .02])]
    initialize(w)
    for cup in cups:
        cup.set(True)
    _step(w)
    for cup in cups:
        np.testing.assert_array_equal(host(cup.attached), 0)
    snapshot = w.native_state()
    _step(w, fold=False)
    reference = host(w.state()['load']['root_pose']).copy()
    loads = [host(cup.load).copy() for cup in cups]
    w.write_state(w.state())
    for cup in cups:
        np.testing.assert_array_equal(host(cup.attached), -1)
        cup.set(False)
    w.reset()
    w.write_native_state(snapshot)
    for cup in cups:
        np.testing.assert_array_equal(host(cup.attached), 0)
    _step(w)
    np.testing.assert_array_equal(host(w.state()['load']['root_pose']), reference)
    for cup, expected in zip(cups, loads, strict=True):
        np.testing.assert_array_equal(host(cup.load), expected)


@pytest.mark.parametrize('case', ['fixed', 'reload', 'articulated'])
def test_suction_refused(suction, create_world, sim_backend, case):
    from unienv_sim.errors import UnsupportedError

    from .helpers import mechanism

    scene = _scene(sim_backend)
    tool, box = scene.objects
    if case == 'reload':
        scene = replace(scene, objects=[tool], slots=[ObjectSlot('load', [replace(box, name='a')], mode='reload')])
    else:
        box = replace(box, fixed=True) if case == 'fixed' else replace(box, asset=mechanism())
        scene = replace(scene, objects=[tool, box])
    w = create_world(scene, num_envs=1)
    with pytest.raises(ValueError, match='finite and positive'):
        _cup(suction, w, max_pull=np.inf)
    with pytest.raises(UnsupportedError, match='Suction'):
        _cup(suction, w)
        initialize(w)


def test_suction_single_tick_and_unrelated_write(suction, create_world, sim_backend):
    # K=16 also exercises MJWarp's sparse Jacobian with a nonzero weld ID.
    scene = _scene(sim_backend)
    tool, box = scene.objects
    extra = [replace(box, name=f'other{i}', pose=Pose((.2 * (i + 1), 0., .218))) for i in range(15)]
    w = create_world(replace(scene, objects=[tool, *extra, box]), num_envs=3)
    cup = _cup(suction, w, payloads=[o.name for o in [*extra, box]])
    initialize(w)
    cup.set(True)
    for _ in range(100):
        w.step()
    obs = cup.get_observation()
    np.testing.assert_array_equal(host(obs['attached']), 15)
    np.testing.assert_allclose(host(obs['load'])[:, 0], 9.81, rtol=.02)
    w.write_state({'other0': {'root_pose': w.state()['other0']['root_pose']}})
    np.testing.assert_array_equal(host(cup.attached), host(obs['attached']))
    np.testing.assert_array_equal(host(cup.load), host(obs['load']))
    cup.set(False)
    w.step()
    np.testing.assert_array_equal(host(cup.attached), -1)
    np.testing.assert_array_equal(host(cup.load), 0)
    np.testing.assert_allclose(host(obs['load'])[:, 0], 9.81, rtol=.02)


def test_suction_newton_pipeline(suction, create_world, sim_backend):
    from unienv_sim.errors import UnsupportedError

    if sim_backend != 'isaaclab-newton':
        pytest.skip('Newton-specific contact pipeline selection')
    w = create_world(_scene(sim_backend), num_envs=1, options={'newton_contact_pipeline': 'newton'})
    _cup(suction, w)
    with pytest.raises(UnsupportedError, match='MuJoCo contacts'):
        initialize(w)


def test_suction_partial_restore(suction, create_world, sim_backend):
    w = create_world(_scene(sim_backend), num_envs=4)
    cup = _cup(suction, w)
    initialize(w)
    selected = np.array([True, True, False, False])
    cup.set([True, False, False, True])
    _step(w, 2)
    saved = w.native_state(mask=selected)
    expected = host(cup.load).copy()
    w.reset()
    cup.set([False, True, True, False])
    _step(w)
    expected[~selected] = host(cup.load)[~selected]
    w.write_native_state(saved, mask=selected)
    np.testing.assert_array_equal(host(cup.attached), [0, -1, 0, -1])
    np.testing.assert_array_equal(host(cup.load), expected)
    # Both the restored weld and the live one must still hold.
    for _ in range(20):
        _step(w)
    np.testing.assert_array_equal(host(cup.attached), [0, -1, 0, -1])
    np.testing.assert_allclose(host(cup.load)[:, 0], [9.81, 0., 9.81, 0.], rtol=.02)


def test_suction_unsupported(sim_backend, physics):
    if 'Suction' in physics.components:
        pytest.skip('Suction supported')
    with pytest.raises(ValueError, match='does not provide'):
        resolve_component(sim_backend, 'Suction')
