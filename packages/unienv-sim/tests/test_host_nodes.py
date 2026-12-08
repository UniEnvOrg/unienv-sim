import numpy as np
import pytest

from unienv_sim import HostConfig, HostNode, NodeVariants, make_env, make_world
from unienv_sim.conformance.scenes import arm_scene
from unienv_sim.nodes import ActuatorTargetNode, JointStateNode, LinkPoseNode


@pytest.mark.parametrize('physics', ['reference', 'mujoco'])
@pytest.mark.hosting
def test_hosted_action_observations_and_masked_reload(physics, monkeypatch):
    if physics == 'mujoco':
        pytest.importorskip('mujoco')
    world = make_world(arm_scene(), physics=physics, num_envs=3, physics_host=HostConfig())
    control = make_world(arm_scene(), physics=physics, num_envs=3, physics_host=HostConfig())
    env = other = None
    try:
        env = make_env(world, [HostNode('actuator_target', 'act', {'entity': 'arm', 'mode': 'delta'}),
                               HostNode('joint_state', 'joints', {'entity': 'arm'}),
                               HostNode('link_pose', 'tip', {'entity': 'arm', 'links': ['lower']})], direct_return=False)
        other = make_env(control, [ActuatorTargetNode(control, 'act', 'arm', mode='delta'),
                                   JointStateNode(control, 'joints', 'arm', impl='generic'),
                                   LinkPoseNode(control, 'tip', 'arm', ['lower'], impl='generic')], direct_return=False)
        env.reset(); other.reset()
        original, calls = world._session.call, []

        def spy(op, *args, **kw):
            calls.append(op)
            return original(op, *args, **kw)

        monkeypatch.setattr(world._session, 'call', spy)
        action = {'act': np.array([[.12, 0.], [-.03, 0.], [.09, 0.]])}
        for _ in range(2):
            a, b = env.step(action)[0], other.step(action)[0]
            for node in ('joints', 'tip'):
                for key in a[node]:
                    np.testing.assert_allclose(a[node][key], b[node][key], atol=1e-6)
        assert calls == ['control_interval', 'control_interval']
        mask = np.array([False, True, False])
        a, b = env.reset(mask=mask)[1], other.reset(mask=mask)[1]
        np.testing.assert_array_equal(a['joints']['joint_position'], b['joints']['joint_position'])
        a, b = env.reset(seed=19, reload=True)[1], other.reset(seed=19, reload=True)[1]
        np.testing.assert_array_equal(a['joints']['joint_position'], b['joints']['joint_position'])
    finally:
        (env or world).close()
        (other or control).close()


@pytest.mark.hosting
def test_hosted_native_mujoco_node_reads_local_mjdata():
    pytest.importorskip('mujoco')
    world = make_world(arm_scene(), physics='mujoco', num_envs=2, physics_host=HostConfig())
    env = make_env(world, [NodeVariants(name='solver_clock', mujoco=HostNode('solver_time'))])
    try:
        np.testing.assert_allclose(env.reset()[1], [0., 0.])
        np.testing.assert_allclose(env.step(None)[0], [.02, .02], atol=1e-8)
        assert world.build_report()['native_nodes']['nodes'][0]['placement'] == 'host'
    finally:
        env.close()


@pytest.mark.hosting
def test_host_nodes_accept_only_registered_names_and_json():
    from unienv_interface.remote import RemoteError

    with pytest.raises(ValueError, match='registered ID'):
        HostNode('module:factory', 'invalid')
    with pytest.raises(TypeError, match='plain JSON'):
        HostNode('joint_state', 'not_data', {'entity': lambda: 'arm'})
    world = make_world(arm_scene(), physics='reference', physics_host=HostConfig())
    try:
        with pytest.raises(RemoteError, match='No installed host node provider'):
            make_env(world, [HostNode('uninstalled', 'missing')])
    finally:
        world.close()


@pytest.mark.hosting
def test_docker_mujoco_host():
    import os

    image = os.getenv('MUJOCO_DOCKER_IMAGE')
    if not image:
        pytest.skip('set MUJOCO_DOCKER_IMAGE to a local image')
    world = make_world(arm_scene(), physics='mujoco', num_envs=2,
                       physics_host=HostConfig(docker=image, docker_args=('--pull=never',)))
    env = make_env(world, [HostNode('joint_state', 'joints', {'entity': 'arm'}),
                           NodeVariants(name='clock', mujoco=HostNode('solver_time'))], direct_return=False)
    try:
        observations = env.step(None)[0]
        assert observations['joints']['joint_position'].shape == (2, 2)
        np.testing.assert_allclose(observations['clock'], [.02, .02], atol=1e-8)
    finally:
        env.close()


@pytest.mark.hosting
def test_checkpoint_restart_rebinds_hosted_nodes():
    world = make_world(arm_scene(), physics='reference', num_envs=2, physics_host=HostConfig())
    env = make_env(world, [HostNode('joint_state', 'q', {'entity': 'arm'}),
                           HostNode('actuator_target', 'act', {'entity': 'arm'})])
    try:
        before = world.record_state(level='L1')
        env.step(np.full((2, 2), .2))
        world.restart_from_checkpoint(before)
        np.testing.assert_array_equal(world._host_node_readings()['q']['joint_position'],
                                      before['physics']['arm']['joint_pos'])
        np.testing.assert_allclose(env.step(np.full((2, 2), .3))[0]['joint_position'][:, 1], .3)
    finally:
        env.close()


def test_host_observers_share_state_only_within_one_pure_read_group():
    from types import SimpleNamespace
    from unienv_sim.remote.nodes import HostNodes

    calls = []

    def snapshot():
        epoch = len(calls)
        calls.append('state')
        return epoch

    def pure():
        return SimpleNamespace(observation_space=True, _observation_from_state=lambda state: state)

    def custom():
        calls.append('custom')
        return 'own reading'

    nodes = HostNodes.__new__(HostNodes)
    nodes.world = SimpleNamespace(state=snapshot)
    nodes.nodes = dict(q=pure(), poses=pure(), custom=SimpleNamespace(observation_space=True, get_observation=custom),
                       root=pure())
    nodes._state_readers = {'q', 'poses', 'root'}
    nodes._outbound_joint_readers = set()
    assert nodes.observations() == {'q': 0, 'poses': 0, 'custom': 'own reading', 'root': 2}
    assert calls == ['state', 'custom', 'state']
    assert nodes.observations()['q'] == 3


def test_full_joint_host_read_uses_owned_state_array_without_a_gather():
    pytest.importorskip('mujoco', reason='arm_scene uses an MJCF fixture')
    from unienv_sim.conformance.scenes import initialize
    from unienv_sim.plugins import get_backend
    from unienv_sim.remote.nodes import HostNodes

    world = make_world(arm_scene(), physics='reference', num_envs=3)
    try:
        initialize(world)
        native = world._composed_world
        nodes = HostNodes(get_backend('reference'), native, [
            HostNode('joint_state', 'all', {'entity': 'arm'}).document(),
            HostNode('joint_state', 'one', {'entity': 'arm', 'joints': [world.index['arm'].joint_names[0]]}).document(),
        ], {'physics'})
        nodes.phase('after_reload')
        state = native.state()
        joint = nodes.nodes['all']
        direct = joint._observation_from_state(state)
        outbound = joint._observation_from_state(state, outbound=True)
        assert outbound['joint_position'] is state['arm']['joint_pos']
        assert not np.shares_memory(direct['joint_position'], outbound['joint_position'])
        np.testing.assert_equal(direct, outbound)
        writable = state['arm']['joint_pos'].copy()
        override = {'arm': {**state['arm'], 'joint_pos': writable}}
        assert not np.shares_memory(joint._observation_from_state(override, outbound=True)['joint_position'], writable)
        subset = nodes.nodes['one']._observation_from_state(state, outbound=True)
        assert subset['joint_position'].shape == (3, 1)
    finally:
        world.close()
