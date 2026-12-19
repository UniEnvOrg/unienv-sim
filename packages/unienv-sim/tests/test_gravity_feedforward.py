"""Analytic controller loads, measured joint effort and contact pressure."""

from dataclasses import replace

import numpy as np
import pytest

from unienv_sim import Asset, RobotSpec, SceneSpec, make_env, make_world
from unienv_sim.assets.ir import Actuator, AssetIR, Inertial, Joint, Link
from unienv_sim.conformance.helpers import ARM, G, MASS, sensor_case
from unienv_sim.conformance.scenes import host
from unienv_sim.errors import UnsupportedError
from unienv_sim.nodes import ActuatorTargetNode, JointForceNode, JointTorqueNode, TactileNode
from unienv_sim.state import fields as f


@pytest.fixture(params=['mujoco', 'genesis'])
def physics(request, genesis_available):
    if request.param == 'genesis':
        if not genesis_available:
            pytest.skip('requires genesis-world>=1.5.1,<1.8')
    else:
        pytest.importorskip('mujoco', minversion='4.1.0')
    return request.param


def arm(kind='position', limit=50.):
    def link(name, offset=0.):
        return Link(name, Inertial(MASS, (offset, 0., 0.), (.03, .03, .03, 0., 0., 0.)))

    # A horizontal arm with a fixed tool (both masses load the pivot),
    # and an independent vertical carriage.
    joints = (Joint('pivot', 'revolute', 'base', 'load', axis=(0., 1., 0.)),
              Joint('slide', 'prismatic', 'base', 'carriage', axis=(0., 0., 1.)),
              Joint('wrist', 'fixed', 'load', 'tool'))
    drives = tuple(Actuator(j.name + '_drive', j.name, kind, kp=30. if kind == 'position' else 0.,
                            kd=5., effort_limit=limit) for j in joints if j.type != 'fixed')
    links = (link('base'), link('load', ARM), link('carriage'), link('tool', ARM))
    asset = Asset(AssetIR('rig', 'base', links, joints, actuators=drives))
    return SceneSpec(.002, robots=(RobotSpec('rig', asset),))


@pytest.mark.parametrize('compensate', [True, False])
def test_gravity_hold_and_scalar_joint_feedback(physics, compensate):
    world = make_world(arm(), physics=physics, render=False, num_envs=2)
    kwargs = {'gravity_compensation': 1.} if compensate else {}
    target = ActuatorTargetNode(world, 'target', 'rig', **kwargs)
    smooth = JointForceNode(world, 'smooth', entity='rig', quantity='smooth')
    effort = JointTorqueNode(world, 'effort', entity='rig')
    with make_env(world, [target, smooth, effort], render_mode=None) as env:
        env.reset()
        assert target.action_space.metadata.get('gravity_compensation') == (1. if compensate else None)
        for node, key in ((smooth, 'force'), (effort, 'effort')):
            assert list(node.observation_space[key].metadata['units']) == ['N*m', 'N']
        q = np.array([[0., 0.], [np.pi / 3, 0.]], np.float32)
        action = world.backend.asarray(q, dtype=target.action_space.dtype, device=world.device)
        world.write_state({'rig': {f.JOINT_POS: action}})
        env.step(action)
        loads = MASS * G * np.array([[-2 * ARM, 1.], [-ARM, 1.]])
        if compensate:
            np.testing.assert_allclose(host(effort.get_observation()['effort']), loads, atol=.002)
            np.testing.assert_allclose(host(smooth.get_observation()['force']), 0., atol=.002)
        else:
            np.testing.assert_allclose(host(smooth.get_observation()['force']), -loads, atol=.002)
        for _ in range(120):
            env.step(action)
        measured = host(world.state()['rig'][f.JOINT_POS])
        if compensate:
            np.testing.assert_allclose(measured, q, atol=1.e-4)
            np.testing.assert_allclose(host(world.state()['rig'][f.ACTUATOR_TARGET_FIELDS['position']]), q)
            # A change in q must update the load on the next control step.
            world.write_state({'rig': {f.JOINT_POS: action * 0.}})
            env.step(None)
            np.testing.assert_allclose(host(effort.get_observation()['effort']), loads[[0, 0]], atol=.002)
            env.reset(mask=np.array([False, True]))
            env.step(None)
            np.testing.assert_allclose(host(world.state()['rig'][f.JOINT_POS]), 0., atol=1.e-4)
        else:
            assert measured[0, 0] > .05 and measured[0, 1] < -.05


@pytest.mark.parametrize('limit,expected', [(2., 2.), (50., MASS * G / 2 + 5.)])
def test_gravity_selected_velocity_servo_and_clamp(physics, limit, expected):
    world = make_world(arm('velocity', limit=limit), physics=physics, render=False)
    target = ActuatorTargetNode(world, 'target', 'rig', joints=['slide'], kind='velocity', gravity_compensation=.5)
    effort = JointTorqueNode(world, 'effort', entity='rig')
    with make_env(world, [target, effort], render_mode=None) as env:
        env.reset()
        env.step(world.backend.asarray([[1.]], dtype=target.action_space.dtype, device=world.device))
        np.testing.assert_allclose(host(effort.get_observation()['effort']), [[0., expected]], atol=.002)


def test_mujoco_rebind_preserves_signed_gear_and_authored_bias():
    pytest.importorskip('mujoco', minversion='4.1.0')
    scene = arm()
    robot, = scene.robots
    ir = robot.asset.ir
    drives = tuple(replace(a, gear=-2., effort_bias=1.) for a in ir.actuators)
    scene.robots = (replace(robot, asset=Asset(replace(ir, actuators=drives))),)
    world = make_world(scene, physics='mujoco', render=False)
    target = ActuatorTargetNode(world, 'target', 'rig', gravity_compensation=1.)
    effort = JointTorqueNode(world, 'effort', entity='rig')
    with make_env(world, [target, effort], render_mode=None) as env:
        env.reset()
        for _ in range(2):
            env.step(None)
            np.testing.assert_allclose(host(effort.get_observation()['effort']),
                                       [[1. - 2 * ARM * MASS * G, 1. + MASS * G]], atol=.002)
            env.reset(mask=np.array([True]), reload=True)


def test_tactile_pressure_conserves_load_and_mask(physics):
    scene, kwargs = sensor_case('Tactile', physics)
    world = make_world(scene, physics=physics, render=False, num_envs=2)
    pad = TactileNode(world, 'pad', **kwargs)
    with make_env(world, [pad], render_mode=None) as env:
        env.reset()
        assert pad.observation_space['pressure'].metadata['units'] == 'Pa'
        for _ in range(100):
            env.step(None)
        env.reset(mask=np.array([False, True]))
        pressure = host(pad.get_observation()['pressure'])
        assert np.isnan(pressure[1]).all()
        np.testing.assert_allclose(pressure[0] * .16, [[0., 0.], [0., MASS * G]], atol=.4)


def test_unsupported_feedforward_and_invalid_scale():
    world = make_world(arm(), physics='reference', render=False)
    try:
        for value in (-1., np.inf, np.nan):
            with pytest.raises(ValueError, match='gravity_compensation'):
                ActuatorTargetNode(world, 'bad', 'rig', gravity_compensation=value)
        with pytest.raises(UnsupportedError, match='gravity_compensation'):
            ActuatorTargetNode(world, 'bad', 'rig', kind='effort', gravity_compensation=1.)
        node = ActuatorTargetNode(world, 'target', 'rig', gravity_compensation=1.)
        with pytest.raises(UnsupportedError, match='gravity_compensation'):
            make_env(world, [node])
    finally:
        world.close()


def test_unsupported_sensor_readings_are_not_zeroed():
    scene, kwargs = sensor_case('Tactile')
    world = make_world(scene, physics='reference', render=False)
    try:
        with pytest.raises(UnsupportedError, match='Tactile'):
            TactileNode(world, 'pad', **kwargs)
        with pytest.raises(UnsupportedError, match='smooth'):
            JointForceNode(world, 'force', entity='box', quantity='smooth')
    finally:
        world.close()
