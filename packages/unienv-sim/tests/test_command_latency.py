"""Control-interval latency, tested on actual physics ticks (no wall clock)."""
from dataclasses import replace
from types import SimpleNamespace

import numpy as np
import pytest

from unienv_sim import HostConfig, PhysicsSpec, UnsupportedError, make_env, make_world
from unienv_sim.conformance.scenes import arm_scene
from unienv_sim.nodes import ActuatorTargetNode, CommandLatency, JointStateNode, LinkPoseNode
from unienv_sim.state import fields as f


def arm(*, rows=2, tick=.002, ticks=10, hosted=False, linear=False):
    pytest.importorskip('mujoco')
    physics = PhysicsSpec(backends={'mujoco': {'adapter': {'timestep': tick}}})
    scene = replace(arm_scene(), control_dt=tick * ticks, physics=physics)
    if linear:
        scene = replace(scene, robots=[replace(scene.robots[0], target_interpolation='linear')])
    return make_world(scene, physics='mujoco', num_envs=rows, seed=12,
                      physics_host=HostConfig() if hosted else None)


def controls(w, *nodes):
    return make_env(w, [ActuatorTargetNode(w, 'drive', 'arm'), JointStateNode(w, 'sense', 'arm'), *nodes])


def target(w):
    return w.state()['arm'][f.ACTUATOR_TARGET_POS].copy()


def action(value, rows=2):
    return np.full((rows, 2), value, np.float32)


def test_per_actuator_exact_tick_and_interval_boundary():
    w = arm()
    with make_env(w, []) as env:
        env.reset()
        old = target(w)
        ticks = np.array([[0, 4], [2, 1]])
        values = action(.25)
        with w.control_interval(4, .008):
            w.stage_targets(('arm', 'position', [0, 1]), values, switch_tick=ticks.copy())
            for k in range(4):
                w.step()
                np.testing.assert_array_equal(target(w), np.where(ticks <= (4 if k == 3 else k), values, old))
        # The last switch changes the cached target but has not yet changed the trajectory.
        q = w.state()['arm'][f.JOINT_POS].copy()
        env.reset()
        for k in range(4):
            w.set_actuator_targets('arm', 'position', np.where(ticks <= k, values, old))
            w.step()
        np.testing.assert_array_equal(q, w.state()['arm'][f.JOINT_POS])


def test_schedule_errors():
    w = arm()
    with make_env(w, []) as env:
        env.reset()
        def stage(k):
            w.stage_targets(('arm', 'position', (0, 1)), action(.3), switch_tick=k)
        with pytest.raises(RuntimeError, match='control_interval'):
            stage(action(0))
        with w.control_interval(4, .008):
            for invalid in (action(0), np.zeros(2, int), np.full((2, 2), 5), np.full((2, 2), -1)):
                with pytest.raises(ValueError, match='switch_tick'):
                    stage(invalid)
            stage(np.zeros((2, 2), int))
            with pytest.raises(ValueError, match='Overlapping'):
                stage(np.zeros((2, 2), int))
            w.step()
            with pytest.raises(RuntimeError, match='before'):
                stage(np.zeros((2, 2), int))


@pytest.mark.parametrize('seconds,tick,k', [(.035, .005, 7), (.070, .010, 7), (.070, .005, 14),
                                           (.140, .005, 28), (.03, .01, 3), (.3, .1, 3)])
def test_exact_tick_multiples_are_not_rounded_up(seconds, tick, k):
    w = arm(tick=tick, ticks=10)
    delay = CommandLatency(w, 'arm', {'bend': seconds, 'raise': 0.})
    with controls(w, delay) as env:
        env.reset()
        assert delay.enabled
        np.testing.assert_array_equal(delay.requested_s[:, 0], seconds)
        np.testing.assert_array_equal(delay.delay_ticks[:, 0], k)
        report = w.build_report()['command_latency']['arm_latency']
        assert report['nominal_ticks'] == [k, 0]
        assert report['requested_delay_s'] == report['realised_delay_s'] == [[seconds, 0.]] * 2
        assert report['max_abs_delay_error_s'] == 0
        np.testing.assert_array_equal(report['error_s'], 0.)


@pytest.mark.parametrize('tick,ticks,k', [(.00098, 68, 12), (.00202, 33, 6)])
def test_dual_arm_ceil_and_actual_tick(monkeypatch, tick, ticks, k):
    w = arm(tick=tick, ticks=ticks)
    embodiment = SimpleNamespace(arms={'left': SimpleNamespace(joints=('elbow',)),
                                       'right': SimpleNamespace(joints=('shoulder',))}, eefs={})
    latency = CommandLatency(w, 'arm', {'arms': .011}, embodiment=embodiment)
    with controls(w, latency) as env:
        env.reset()
        old = target(w)
        trace = []
        original = w.step
        def step():
            result = original()
            trace.append(target(w))
            return result
        monkeypatch.setattr(w._composed_world, 'step', step)
        env.step(action(.4))
        assert len(trace) == ticks
        for i, row in enumerate(trace):
            np.testing.assert_array_equal(row, old if i < k else action(.4))
        report = w.build_report()['command_latency']['arm_latency']
        assert report['nominal_ticks'] == [k, k]
        np.testing.assert_allclose(report['realised_delay_s'], k * tick)
        assert report['max_abs_delay_error_s'] == pytest.approx(k * tick - .011)
        assert report['max_step_quantization_error_s'] == 0


@pytest.mark.parametrize('tick,ticks', [(.00098, 68), (.00202, 33)])
def test_seconds_jitter_before_ceil_and_realised_range(tick, ticks):
    w = arm(rows=32, tick=tick, ticks=ticks)
    jitter = {'kind': 'uniform', 'width_s': .002}
    delay = CommandLatency(w, 'arm', {'bend': {'delay_s': .011, 'jitter': jitter}, 'raise': 0.})
    with controls(w, delay) as env:
        env.reset(seed=71)
        report = w.build_report()['command_latency']['arm_latency']
        requested = np.array(report['requested_delay_s'])[:, 0]
        assert np.all(np.abs(requested - .011) <= .002)
        assert np.unique(requested).size == 32  # not a draw of whole ticks
        expected = np.ceil(requested / tick).astype(int)
        np.testing.assert_array_equal(delay.switch_tick[:, 0], expected)
        assert report['min_realised_delay_s'] == 0  # undelayed shoulder
        assert report['max_realised_delay_s'] == expected.max() * tick
        assert report['actuator_min_realised_delay_s'] == [expected.min() * tick, 0.]
        assert report['actuator_max_realised_delay_s'] == [expected.max() * tick, 0.]
        assert report['max_abs_delay_error_s'] == pytest.approx(np.max(expected * tick - requested))
        env.step(action(.2, 32))
        np.testing.assert_array_equal(delay.requested_s[:, 0], requested)
        env.reset(mask=np.arange(32) < 16)
        np.testing.assert_array_equal(delay.requested_s[16:, 0], requested[16:])
        assert np.all(delay.requested_s[:16, 0] != requested[:16])
        env.reset(seed=71)
        np.testing.assert_array_equal(delay.requested_s[:, 0], requested)


def test_seconds_jitter_shared_clipped_and_fifo_depth():
    w = arm(rows=32)
    embodiment = SimpleNamespace(arms={'left': SimpleNamespace(joints=('elbow', 'shoulder'))}, eefs={})
    specs = {'arms': {'delay_s': 0., 'jitter': {'kind': 'uniform', 'width_s': .004}}, 'raise': .019}
    delay = CommandLatency(w, 'arm', specs, embodiment=embodiment)
    with controls(w, delay) as env:
        env.reset(seed=71)
        offset = delay.requested_s[:, 1] - .019
        assert offset.min() < 0 < offset.max()
        np.testing.assert_allclose(delay.requested_s[:, 0], np.maximum(0., offset))
        old = target(w)
        carry = delay.delay_ticks[:, 1] >= delay.ticks
        assert carry.any() and not carry.all()
        env.step(action(.3, 32))
        np.testing.assert_array_equal(target(w)[carry, 1], old[carry, 1])
        env.step(action(.5, 32))
        np.testing.assert_array_equal(target(w)[carry, 1], action(.3, 32)[carry, 1])


@pytest.mark.parametrize('jitter', [{'kind': 'uniform', 'width_s': v} for v in (-1., np.nan, np.inf, True, None)] + [
    {'kind': 'uniform', 'width': 2}, {'ticks': 'uniform', 'width_s': .001},
    {'kind': 'uniform', 'width_s': .001, 'ticks': 'uniform', 'width': 2}])
def test_reject_invalid_seconds_jitter(jitter):
    w = arm()
    with pytest.raises(ValueError, match='jitter'):
        controls(w, CommandLatency(w, 'arm', {'bend': {'jitter': jitter}}))


def test_delay_error_includes_ceil_after_per_env_clipping():
    w = arm(rows=32)
    specs = {'bend': .00175, 'raise': {'delay_s': .00075, 'jitter': {'ticks': 'uniform', 'width': 1}}}
    with controls(w, CommandLatency(w, 'arm', specs)) as env:
        env.reset(seed=24)
        report = w.build_report()['command_latency']['arm_latency']
        errors = np.array(report['error_s'])
        # A negative jitter tick clips the sub-tick request to zero, otherwise
        # rounding up adds 1.25 ms to the second actuator's request.
        assert errors[:, 1].min() == 0
        assert errors[:, 1].max() == pytest.approx(.00125)
        assert report['max_abs_delay_error_s'] == pytest.approx(.00125)
        assert report['max_step_quantization_error_s'] == 0


def test_role_side_actuator_and_shared_jitter():
    w = arm(rows=16)
    embodiment = SimpleNamespace(arms={'left': SimpleNamespace(joints=('elbow',)),
                                       'right': SimpleNamespace(joints=('shoulder',))}, eefs={})
    specs = {0: .012, 'arms.left': .002, 'arms.right': .01,
             'arms': {'delay_s': .008, 'jitter': {'ticks': 'uniform', 'width': 2}}}
    latency = CommandLatency(w, 'arm', specs, embodiment=embodiment)
    with controls(w, latency) as env:
        env.reset(seed=24)
        initial = latency.delay_ticks.copy()
        assert np.all(initial[:, 0] == initial[:, 1] + 1)
        assert np.all((4 <= initial[:, 0]) & (initial[:, 0] <= 8)) and np.ptp(initial[:, 0]) > 0
        env.step(action(.1, 16))
        np.testing.assert_array_equal(latency.delay_ticks, initial)
        env.reset(mask=np.arange(16) < 8)
        np.testing.assert_array_equal(latency.delay_ticks[8:], initial[8:])
        assert np.any(latency.delay_ticks[:8] != initial[:8])
        env.reset(seed=24)
        np.testing.assert_array_equal(latency.delay_ticks, initial)


def test_fifo_with_masked_reset_and_distinct_depths():
    w = arm()
    latency = CommandLatency(w, 'arm', {'bend': .041, 'raise': .02})
    with controls(w, latency) as env:
        env.reset()
        old = target(w)
        env.step(action(.25))
        np.testing.assert_array_equal(target(w), old)
        env.reset(mask=np.array([True, False]))
        env.step(action(.5))
        expected = old.copy()
        expected[1, 1] = .25
        np.testing.assert_array_equal(target(w), expected)
        env.step(action(.75))
        expected[1, 0] = .25
        expected[:, 1] = .5
        np.testing.assert_array_equal(target(w), expected)
        assert latency.recording()['effective_tick'].tolist() == [[31, 20], [41, 30]]


def test_zero_bitwise():
    local, zero = arm(), arm()
    with controls(local) as a, controls(zero, CommandLatency(zero, 'arm', {'bend': 0})) as b:
        a.reset()
        b.reset()
        for value in (.2, -.4, .6):
            a.step(action(value))
            b.step(action(value))
            for field, data in local.state()['arm'].items():
                np.testing.assert_array_equal(data, zero.state()['arm'][field])


def test_unsupported_requires_explicit_quantization():
    w = make_world(arm_scene(), physics='reference')
    with pytest.raises(UnsupportedError, match='schedule'):
        controls(w, CommandLatency(w, 'arm', {'bend': .01}))
    w = make_world(arm_scene(), physics='reference', fallback_policy={'*': {'actuator.command_latency': ['step_quantized']}})
    latency = CommandLatency(w, 'arm', {'bend': .015, 'raise': .007})
    with controls(w, latency) as env:
        env.reset()
        old = target(w)
        env.step(action(.2, 1))
        np.testing.assert_array_equal(target(w), np.array([[old[0, 0], .2]], np.float32))
        report = w.build_report()
        assert report['command_latency']['arm_latency']['max_step_quantization_error_s'] == .01
        assert report['command_latency']['arm_latency']['max_abs_delay_error_s'] == pytest.approx(.007)
        assert any(row['category'] == 'approximated' and row['feature'] == 'actuator.command_latency'
                   for row in report['fallbacks'])


@pytest.mark.hosting
@pytest.mark.parametrize('linear', [False, True])
def test_fused_remote_parity_and_no_early_flush(monkeypatch, linear):
    local, remote = arm(linear=linear), arm(hosted=True, linear=linear)
    specs = {'bus': {'actuators': ['raise', 'bend'], 'delay_s': .023,
                     'jitter': {'ticks': 'uniform', 'width': 2, 'scope': 'independent'}}}
    a, b = (CommandLatency(w, 'arm', specs) for w in (local, remote))
    with controls(local, a) as left, controls(remote, b) as right:
        left.reset()
        right.reset()
        original, calls = remote._call, []
        def call(op, *args, **kwargs):
            calls.append((op, args))
            return original(op, *args, **kwargs)
        monkeypatch.setattr(remote._composed_world, '_call', call)
        for v in (.12, .25, -.38):
            calls.clear()
            x = left.step(action(v))[0]
            y = right.step(action(v))[0]
            assert [op for op, _ in calls] == ['control_interval']
            np.testing.assert_array_equal(calls[0][1][-1][0][2], a.switch_tick)
            for field in x:
                np.testing.assert_array_equal(x[field], y[field])
        old = target(remote)
        with remote.control_interval(4, .008, return_state=True):
            remote.stage_targets(('arm', 'position', None), action(.7), switch_tick=np.full((2, 2), 3))
            np.testing.assert_array_equal(target(remote), old)
            for _ in range(4):
                remote.step()
        if linear:
            with local.control_interval(4, .008):
                local.stage_targets(('arm', 'position', None), action(.7), switch_tick=np.full((2, 2), 3))
                for _ in range(4):
                    local.step()
            np.testing.assert_array_equal(target(remote), target(local))
        else:
            np.testing.assert_array_equal(target(remote), action(.7))


@pytest.mark.parametrize('jitter', [{'ticks': 'uniform', 'width': 4}, {'kind': 'uniform', 'width_s': .008}])
@pytest.mark.parametrize('layout', ['single', 'split', 'legacy', 'linear'])
def test_recording_replay_with_different_seed(tmp_path, jitter, layout):
    pytest.importorskip('h5py')
    from unienv_sim.nodes import RecordingNode, TaskNode, TaskSignals
    from unienv_sim.recording import Episode, action_replay

    class PassiveTask(TaskNode):
        def evaluate(self, state):
            done = np.zeros(self.world.batch_size, bool)
            return TaskSignals(done.astype(float), done, done)

    delayed = {'raise': {'delay_s': .03, 'jitter': jitter}}

    def nodes(world, *, playback=False):
        if layout == 'split':
            return [CommandLatency(world, 'arm', delayed, name='shoulder'),
                    CommandLatency(world, 'arm', {'bend': .004}, name='elbow')]
        if layout == 'legacy':
            # The previous writer included even unclaimed zero-delay columns,
            # used the entity as its key and had no entity field in the report.
            if playback:
                return [CommandLatency(world, 'arm', delayed)]
            return [CommandLatency(world, 'arm', {'bend': 0., **delayed}, name='arm')]
        return [CommandLatency(world, 'arm', {'bend': .004, **delayed})]

    w = arm(linear=layout == 'linear')
    original = nodes(w)
    recorder = RecordingNode(w, directory=tmp_path, level='L0')
    with controls(w, *original, PassiveTask(w), recorder) as env:
        env.reset(seed=71)
        for v in (.2, -.1, .4, .3):
            env.step(action(v))
    replay = arm(rows=1, linear=layout == 'linear')
    with controls(replay, *nodes(replay, playback=True), PassiveTask(replay)) as env, Episode(recorder.episodes[1]) as episode:
        robot = episode.metadata['scene']['robots']['_tuple'][0]
        assert ('target_interpolation' in robot) == (layout == 'linear')
        assert episode.scene().robots[0].target_interpolation == ('linear' if layout == 'linear' else None)
        streams = episode.frame(1)['command_latency']
        reports = episode.metadata['build_report']['command_latency']
        assert streams.keys() == reports.keys() == {node.name for node in original}
        for node in original:
            assert reports[node.name]['entity'] == 'arm'
            saved = streams[node.name]
            np.testing.assert_array_equal(saved['target'], action(-.1)[1, list(node.indices.values())])
            np.testing.assert_array_equal(saved['delay_ticks'], node.delay_ticks[1])
            np.testing.assert_array_equal(saved['effective_tick'], 10 + node.delay_ticks[1])
        if layout == 'legacy':
            del reports['arm']['entity']
        result = action_replay(env, episode, seed=94)
        assert result.steps == 4
        for i, state in enumerate(result.state_trace):
            np.testing.assert_array_equal(state['arm'][f.JOINT_POS][0], episode.frame(i)['state']['physics']['arm'][f.JOINT_POS])


@pytest.mark.parametrize('kind', ['position', 'velocity', 'effort'])
def test_single_hinge_step_response(kind):
    pytest.importorskip('mujoco')
    w = make_world(hinge(kind, None), physics='mujoco')
    latency = CommandLatency(w, 'arm', {0: .005})
    with make_env(w, [ActuatorTargetNode(w, 'action', 'arm', kind=kind), latency]) as env:
        env.reset()
        trace = []
        step = w.step
        def sample():
            dt = step()
            trace.append(w.state()['arm'][f.JOINT_VEL][0, 0])
            return dt
        w.step = sample
        env.step(np.array([[.5]], np.float32))
        assert trace[:3] == [0., 0., 0.] and trace[3] > 0


def test_ik_is_resolved_before_queueing():
    from unienv_sim.controllers import EEFPoseController

    class Solver:
        def setup(self, ir, links, joints):
            pass

        def solve(self, target_poses, q_init, mask=None, **kwargs):
            return np.full_like(q_init, .3)

    w = arm()
    control = EEFPoseController(w, 'ik', 'arm', 'lower', solver=Solver())
    latency = CommandLatency(w, 'arm', {'raise': .02})
    with make_env(w, [control, latency]) as env:
        env.reset()
        env.step(np.zeros((2, 6), np.float32))
        np.testing.assert_array_equal(latency.command, action(.3)[:, 1:])
        np.testing.assert_allclose(target(w), [[.3, 0.], [.3, 0.]])


def test_refuse_duplicate_writer_and_extra_updates():
    w = arm()
    fast = ActuatorTargetNode(w, 'fast', 'arm')
    fast.update_timestep = .01
    with pytest.raises(ValueError, match='one update'):
        make_env(w, [fast, CommandLatency(w, 'arm', {'bend': .01})])
    w = arm()
    with controls(w, ActuatorTargetNode(w, 'other', 'arm'), CommandLatency(w, 'arm', {'bend': .01})) as env:
        env.reset()
        with pytest.raises(ValueError, match='Overlapping'):
            env.step({'drive': action(.2), 'other': action(.1)})


@pytest.mark.hosting
def test_refuse_host_action_provider():
    from unienv_sim.nodes import HostNode
    w = arm(hosted=True)
    with pytest.raises(ValueError, match='client-side'):
        make_env(w, [HostNode('actuator_target', 'drive', {'entity': 'arm'}), CommandLatency(w, 'arm', {'bend': .01})])


def test_named_drive_reordering_and_independent_offsets():
    w = arm(rows=16)
    specs = {'bus': {'actuators': ['raise', 'bend'], 'delay_s': .012,
                     'jitter': {'ticks': 'uniform', 'width': 2}, 'scope': 'independent'}}
    delay = CommandLatency(w, 'arm', specs)
    drive = ActuatorTargetNode(w, 'drive', 'arm', actuators=['raise', 'bend'])
    with make_env(w, [drive, delay]) as env:
        env.reset()
        assert np.any(delay.delay_ticks[:, 0] != delay.delay_ticks[:, 1])
        values = np.tile(np.array([[.1, .2]], np.float32), (16, 1))
        env.step(values)
        np.testing.assert_array_equal(target(w), values[:, ::-1])


@pytest.mark.parametrize('hosted', [False, pytest.param(True, marks=pytest.mark.hosting)])
def test_ordinary_env_never_allocates_a_schedule(monkeypatch, hosted):
    from unienv_sim.world import sim_world

    def unexpected(*args):
        pytest.fail('Allocated a target schedule without any staged writes')

    monkeypatch.setattr(sim_world, 'TargetSchedule', unexpected)
    w = arm(hosted=hosted)
    with controls(w) as env:
        env.reset()
        for v in (.1, .2, .3):
            env.step(action(v))
            np.testing.assert_array_equal(target(w), action(v))
        with w.control_interval(10, .02):
            w.step()
            with pytest.raises(RuntimeError, match='before'):
                w.stage_targets(('arm', 'position', None), action(.1), switch_tick=np.zeros((2, 2), int))


@pytest.mark.hosting
def test_mjwarp_multiple_nodes_one_hosted_interval(monkeypatch):
    pytest.importorskip('mujoco_warp')
    if not pytest.importorskip('torch').cuda.is_available():
        pytest.skip('MJWarp requires CUDA')
    w = make_world(arm_scene(), physics='mjwarp', num_envs=2, physics_host=HostConfig(call_timeout=240.))
    a = CommandLatency(w, 'arm', {'bend': .023}, name='a')
    b = CommandLatency(w, 'arm', {'raise': .011}, name='b')
    with controls(w, LinkPoseNode(w, 'pose', 'arm', 'tcp'), b, a) as env:
        env.reset()
        original, calls = w._call, []

        def call(op, *args, **kwargs):
            calls.append((op, args))
            return original(op, *args, **kwargs)

        monkeypatch.setattr(w._composed_world, '_call', call)
        old = target(w)
        for v in (.1, .2, -.3):
            calls.clear()
            env.step(action(v))
            assert [op for op, _ in calls] == ['control_interval']
            schedule, = calls[0][1][-1]
            np.testing.assert_array_equal(schedule[2], np.column_stack((a.switch_tick, b.switch_tick)))
            np.testing.assert_array_equal(target(w), np.column_stack((old[:, 0], action(v)[:, 1])))
            old = action(v)


def test_disjoint_roles_stage_once_and_match_one_node(monkeypatch):
    # Use the conformance MJCF's two drives as an arm and its gripper.
    profile = SimpleNamespace(arms={'left': SimpleNamespace(joints=('shoulder',))},
                              eefs={'left': SimpleNamespace(gripper=SimpleNamespace(joints=('elbow',)))})
    bus = {'delay_s': .041, 'jitter': {'kind': 'uniform', 'width_s': .002}}

    def run(split):
        w = arm()
        if split:
            nodes = [CommandLatency(w, 'arm', {'arms': bus}, embodiment=profile, name='arm_bus'),
                     CommandLatency(w, 'arm', {'hands': .006}, embodiment=profile, name='hand_bus')]
        else:
            nodes = [CommandLatency(w, 'arm', {'arms': bus, 'hands': .006}, embodiment=profile)]
        staged, state = [], []
        with controls(w, *nodes) as env:
            env.reset(seed=13)
            stage = w.stage_targets

            def capture(selection, values, *, switch_tick):
                assert selection == ('arm', 'position', [0, 1])
                staged.append((values.copy(), switch_tick.copy()))
                stage(selection, values, switch_tick=switch_tick)

            monkeypatch.setattr(w, 'stage_targets', capture)
            if split:
                assert [n.depth for n in nodes] == [2, 0]
                assert [n.mode for n in nodes] == ['native', 'native']
            for i, v in enumerate((.2, -.1, .5, .4, -.3), 1):
                if i == 3:
                    env.reset(mask=np.array([True, False]))
                env.step(np.array([[v, -v], [-v, v]], np.float32))
                assert len(staged) == i
                state.append(w.state()['arm'][f.JOINT_POS].copy())
        return staged, state

    split, combined = run(True), run(False)
    for a, b in zip(split, combined):
        np.testing.assert_array_equal(a, b)


def test_scope_overlap_includes_zero_claims_and_requires_distinct_names():
    w = arm()
    with pytest.raises(ValueError, match='arm_latency.*name='):
        controls(w, CommandLatency(w, 'arm', {'bend': .01}), CommandLatency(w, 'arm', {'raise': .01}))
    w.close()
    w = arm()
    a = CommandLatency(w, 'arm', {'bend': 0., 1: .01}, name='first')
    b = CommandLatency(w, 'arm', {'all': {'actuators': ['raise', 'bend']}}, name='second')
    with pytest.raises(ValueError, match='first.*second.*bend.*raise'):
        controls(w, a, b)


def test_unclaimed_column_switches_immediately(monkeypatch):
    w = arm()
    node = CommandLatency(w, 'arm', {'raise': .023})
    with controls(w, node) as env:
        env.reset()
        old = target(w)
        original, trace = w.step, []

        def step():
            dt = original()
            trace.append(target(w))
            return dt

        monkeypatch.setattr(w, 'step', step)
        env.step(action(.4))
        expected = old.copy()
        expected[:, 0] = .4
        np.testing.assert_array_equal(trace, [expected] * 10)
        report = w.build_report()['command_latency']['arm_latency']
        assert [a['name'] for a in report['actuators']] == ['raise']


def test_split_jitter_is_reproducible_and_order_independent():
    def sample(names, *, collision):
        w = arm(rows=16)
        nodes = []
        for name in names:
            spec = {'actuators': [name], 'delay_s': .01, 'jitter': {'kind': 'uniform', 'width_s': .003}}
            nodes.append(CommandLatency(w, 'arm', {'bus' if collision else name: spec}, name=name))
        with controls(w, *nodes) as env:
            def draw():
                env.reset(seed=13)
                first = {n.name: n.requested_s.copy() for n in nodes}
                env.reset()
                return {n.name: np.stack((first[n.name], n.requested_s)) for n in nodes}

            first, repeat = draw(), draw()
            for name in names:
                np.testing.assert_array_equal(first[name], repeat[name])
                assert np.all(first[name][0] != first[name][1])
            return first

    names = ('bend', 'raise')
    a = sample(names, collision=True)
    b = sample(names[::-1], collision=True)
    assert np.all(a['bend'] != a['raise'])
    for name in names:
        np.testing.assert_array_equal(a[name], b[name])
    pair = sample(names, collision=False)
    np.testing.assert_array_equal(pair['bend'], sample(names[:1], collision=False)['bend'])


def test_mixed_kinds_and_zero_delay_member(monkeypatch):
    pytest.importorskip('mujoco')
    from unienv_sim import Asset, RobotSpec, SceneSpec
    from unienv_sim.assets import Actuator
    from unienv_sim.conformance.scenes import asset

    ir = asset('arm.xml').ir
    drives = (ir.actuators[0], Actuator('speed', 'shoulder', 'velocity', kd=2.))
    scene = SceneSpec(.02, robots=[RobotSpec('arm', Asset(replace(ir, actuators=drives)))])
    w = make_world(scene, physics='mujoco')
    pos = ActuatorTargetNode(w, 'p', 'arm')
    vel = ActuatorTargetNode(w, 'v', 'arm', kind='velocity')
    a = CommandLatency(w, 'arm', {'speed': .025}, name='slow')
    b = CommandLatency(w, 'arm', {'bend': 0.}, name='fast')
    with make_env(w, [pos, vel, a, b]) as env:
        env.reset()
        assert a.mode == b.mode == 'native'
        stage, calls = w.stage_targets, []

        def capture(selection, values, *, switch_tick):
            calls.append((selection[1], selection[2], switch_tick.item()))
            stage(selection, values, switch_tick=switch_tick)

        monkeypatch.setattr(w, 'stage_targets', capture)
        for value in (.2, .4):
            calls.clear()
            env.step({'p': np.array([[value]], np.float32), 'v': np.array([[-value]], np.float32)})
            assert sorted(calls) == [('position', [0], 0), ('velocity', [1], 3)]


def hinge(kind, interpolation):
    from unienv_sim import Asset, RobotSpec, SceneSpec
    from unienv_sim.assets import Actuator, AssetIR, Inertial, Joint, JointLimits, Link

    mass = Inertial(.2, inertia=(.01, .01, .01, 0., 0., 0.))
    gains = {'position': {'kp': 5.}, 'velocity': {'kd': 1.}, 'effort': {}}
    ir = AssetIR('test', 'base', (Link('base', mass), Link('tip', mass)),
                 (Joint('hinge', 'revolute', 'base', 'tip', limits=JointLimits(-1., 1.)),),
                 actuators=(Actuator('drive', 'hinge', kind, **gains[kind]),))
    return SceneSpec(.02, robots=[RobotSpec('arm', Asset(ir), target_interpolation=interpolation)])


def test_target_interpolation_policy():
    scene = hinge('position', 'linear')
    with pytest.raises(ValueError, match='target_interpolation'):
        replace(scene.robots[0], target_interpolation='cubic')
    with pytest.raises(UnsupportedError, match='interpolate'):
        with make_env(make_world(scene, physics='reference'), []) as env:
            env.reset()
    fallback = {'*': {'actuator.target_interpolation': ['step_hold']}}
    w = make_world(scene, physics='reference', fallback_policy=fallback)
    with make_env(w, [ActuatorTargetNode(w, 'action', 'arm')]) as env:
        env.reset()
        env.step(np.array([[.25]], np.float32))
        np.testing.assert_array_equal(target(w), [[.25]])
        assert any(row['category'] == 'approximated' and row['feature'] == 'actuator.target_interpolation'
                   for row in w.build_report()['fallbacks'])


@pytest.mark.parametrize('backend', ['mujoco', 'mjwarp'])
@pytest.mark.parametrize('case', ['linear', 'latency', 'fast', 'velocity', 'effort'])
def test_per_tick_interpolation(backend, case):
    from unienv_sim.state.arrays import to_numpy

    pytest.importorskip('mujoco')
    if backend == 'mjwarp':
        pytest.importorskip('mujoco_warp')
        if not pytest.importorskip('torch').cuda.is_available():
            pytest.skip('MJWarp requires CUDA')
    kind = case if case in ('velocity', 'effort') else 'position'
    w = make_world(hinge(kind, 'linear'), physics=backend, num_envs=2, options={'timestep': .002})
    node = ActuatorTargetNode(w, 'action', 'arm', kind=kind)
    if case == 'fast':
        node.update_timestep = .01
    latency = CommandLatency(w, 'arm', {0: .006}) if case == 'latency' else None
    with make_env(w, [node, latency] if latency else [node]) as env:
        env.reset()
        trace = []
        step = w.step

        measured = []

        def sample():
            dt = step()
            if case == 'fast' and len(trace) == 4:
                measured.append(to_numpy(w.state()['arm'][f.JOINT_POS])[:, 0].copy())
            if backend == 'mjwarp':
                trace.append(to_numpy(w.tensor('ctrl'))[:, 0].copy())
            else:
                trace.append([w.native_snapshot(i)[1].ctrl[0] for i in range(w.batch_size)])
            return dt

        w.step = sample
        p = np.array([-.137, .32], np.float32)
        a = np.array([.333, -.19], np.float32)
        b = np.array([.1, .42], np.float32)
        w.set_actuator_targets('arm', kind, p[:, None])
        field = f.ACTUATOR_TARGET_FIELDS[kind]
        np.testing.assert_array_equal(to_numpy(w.state()['arm'][field])[:, 0], p)
        env.step(a[:, None])
        if case in ('velocity', 'effort'):
            np.testing.assert_array_equal(trace, np.tile(a, (10, 1)))
            return

        def ramp(start, end, n=10):
            return start + (end - start) * (np.arange(1, n + 1)[:, None] / n)

        if not latency:
            n = 5 if case == 'fast' else 10
            np.testing.assert_allclose(trace[:n], ramp(p, a, n), atol=1e-6, rtol=0)
            np.testing.assert_array_equal(trace[n-1], a)
            last = a
            if case == 'fast':
                # The second update has no new action: stock position hold
                # uses the measured joint angle at the update boundary.
                last, = measured
                np.testing.assert_allclose(trace[n:], ramp(a, last, n), atol=1e-6, rtol=0)
            np.testing.assert_array_equal(to_numpy(w.state()['arm'][field])[:, 0], last)
            return
        # First command spills into the next interval, completing just before release.
        graph = w._scheduled_step.graph if backend == 'mjwarp' else None
        env.step(b[:, None])
        np.testing.assert_allclose(trace, np.vstack([np.tile(p, (3, 1)), ramp(p, a), ramp(a, b)[:7]]),
                                   atol=1e-6, rtol=0)
        np.testing.assert_array_equal(trace[12], a)
        # Reset only lane zero. Simulate an earlier release in lane one so
        # its second command is preempted with two ticks still to run.
        env.reset(mask=np.array([True, False]))
        latency.delay_ticks[1] = 1
        env.step(p[:, None])
        got = np.asarray(trace)[20:]
        np.testing.assert_allclose(got[:, 0], np.r_[np.zeros(3), ramp(0., p[0])[:7, 0]], atol=1e-6, rtol=0)
        mid = ramp(a, b)[7, 1]
        np.testing.assert_allclose(got[:, 1], np.r_[mid, ramp(mid, p[1])[:9, 0]], atol=1e-6, rtol=0)
        if backend == 'mjwarp':
            assert w._scheduled_step.graph is graph


@pytest.mark.hosting
def test_host_node_interpolation():
    from unienv_sim import HostNode
    local, remote = arm(linear=True), arm(hosted=True, linear=True)
    with controls(local) as left, make_env(remote, [HostNode('actuator_target', 'drive', {'entity': 'arm'})]) as right:
        left.reset()
        right.reset()
        for value in (.27, -.53):
            left.step(action(value))
            right.step(action(value))
            np.testing.assert_array_equal(local.state()['arm'][f.JOINT_POS], remote.state()['arm'][f.JOINT_POS])


@pytest.mark.parametrize('backend', ['mujoco', 'mjwarp'])
def test_native_restore_mid_ramp(backend):
    from unienv_sim.state.arrays import to_numpy

    pytest.importorskip('mujoco')
    if backend == 'mjwarp':
        pytest.importorskip('mujoco_warp')
        if not pytest.importorskip('torch').cuda.is_available():
            pytest.skip('MJWarp requires CUDA')
    w = make_world(hinge('position', 'linear'), physics=backend, num_envs=2, options={'timestep': .002})
    mask = np.array([True, False])
    with make_env(w, []) as env:
        env.reset()
        with w.control_interval(4, .008):
            w.stage_targets(('arm', 'position', [0]), np.full((2, 1), .5), switch_tick=np.zeros((2, 1), int))
            w.step()
            saved = w.native_state(mask)  # .125, with three ticks still to go
            w.step()
            w.write_native_state(saved, mask)
            for other in (.375, .5):
                w.step()
                actual = to_numpy(w.state()['arm'][f.ACTUATOR_TARGET_POS])[:, 0]
                ctrl = (to_numpy(w.tensor('ctrl'))[:, 0] if backend == 'mjwarp' else
                        [w.native_snapshot(i)[1].ctrl[0] for i in range(w.batch_size)])
                np.testing.assert_array_equal(actual, [.125, other])
                np.testing.assert_array_equal(ctrl, [.125, other])
