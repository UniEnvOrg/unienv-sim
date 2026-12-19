"""Newton switches arm targets on physics ticks, not control-step boundaries."""
from dataclasses import replace
from types import SimpleNamespace

import numpy as np
import pytest

from unienv_sim import Asset, PhysicsSpec, Pose, RobotSpec, SceneSpec, make_env, make_world
from unienv_sim.assets import Actuator, AssetIR, CollisionGeom, Inertial, Joint, JointLimits, Link, Sphere
from unienv_sim.conformance.scenes import arm_scene, host
from unienv_sim.nodes import ActuatorTargetNode, CommandLatency
from unienv_sim.state import fields as f

pytestmark = [pytest.mark.gpu, pytest.mark.newton]


def _arm(backend, tick=.002, ticks=10, rows=2):
    return make_world(replace(arm_scene(), control_dt=tick * ticks), physics=backend, num_envs=rows,
                      seed=71, options={"timestep": tick})


def _controls(world, latency):
    return make_env(world, [ActuatorTargetNode(world, "drive", "arm"), latency])


def _targets(world):
    return host(world.state()["arm"][f.ACTUATOR_TARGET_POS]).copy()


def _trace(monkeypatch, world):
    """Read the public state after each solve, not the latency event log."""
    targets, velocities = [], []
    step = world.step

    def sample():
        dt = step()
        targets.append(_targets(world))
        velocities.append(host(world.state()["arm"][f.JOINT_VEL]).copy())
        return dt

    monkeypatch.setattr(world, "step", sample)
    return targets, velocities


@pytest.mark.parametrize("tick,ticks,k", [(.00098, 68, 12), (.00202, 33, 6)])
def test_dual_arm_ceil_and_actual_tick(isaac_backend, monkeypatch, tick, ticks, k):
    world = _arm(isaac_backend, tick, ticks)
    profile = SimpleNamespace(arms={"left": SimpleNamespace(joints=("elbow",)),
                                    "right": SimpleNamespace(joints=("shoulder",))})
    latency = CommandLatency(world, "arm", {"arms": .011}, embodiment=profile)
    with _controls(world, latency) as env:
        env.reset()
        old = _targets(world)
        values = np.full_like(old, .4)
        trace, _ = _trace(monkeypatch, world)
        env.step(values)
        assert len(trace) == ticks
        for i, target in enumerate(trace):
            np.testing.assert_array_equal(target, old if i < k else values)
        report = world.build_report()["command_latency"]["arm_latency"]
        assert report["mode"] == "native" and report["nominal_ticks"] == [k, k]
        np.testing.assert_allclose(report["realised_delay_s"], k * tick)
        assert report["max_abs_delay_error_s"] == pytest.approx(k * tick - .011)
        assert report["max_step_quantization_error_s"] == 0


@pytest.mark.parametrize("tick,ticks", [(.00098, 68), (.00202, 33)])
def test_seconds_jitter_before_ceil_and_realised_range(isaac_backend, tick, ticks):
    world = _arm(isaac_backend, tick, ticks, rows=32)
    bus = {"delay_s": .011, "jitter": {"kind": "uniform", "width_s": .002}}
    latency = CommandLatency(world, "arm", {"bend": bus, "raise": 0.})
    with _controls(world, latency) as env:
        env.reset()
        report = world.build_report()["command_latency"]["arm_latency"]
        requested = np.array(report["requested_delay_s"])[:, 0]
        assert np.all(np.abs(requested - .011) <= .002)
        assert np.unique(requested).size == 32
        expected = np.ceil(requested / tick).astype(int)
        np.testing.assert_array_equal(latency.switch_tick[:, 0], expected)
        assert report["min_realised_delay_s"] == 0
        assert report["max_realised_delay_s"] == expected.max() * tick
        assert report["actuator_min_realised_delay_s"] == [expected.min() * tick, 0.]
        assert report["actuator_max_realised_delay_s"] == [expected.max() * tick, 0.]
        assert report["max_abs_delay_error_s"] == pytest.approx(np.max(expected * tick - requested))
        env.step(np.full((32, 2), .2, np.float32))
        np.testing.assert_array_equal(latency.requested_s[:, 0], requested)
        env.reset(mask=np.arange(32) < 16)
        np.testing.assert_array_equal(latency.requested_s[16:, 0], requested[16:])
        assert np.all(latency.requested_s[:16, 0] != requested[:16])
        env.reset(seed=71)
        np.testing.assert_array_equal(latency.requested_s[:, 0], requested)


def test_fifo_with_masked_reset_and_distinct_depths(isaac_backend):
    world = _arm(isaac_backend)
    latency = CommandLatency(world, "arm", {"bend": .041, "raise": .02})
    with _controls(world, latency) as env:
        env.reset()
        expected = _targets(world)
        env.step(np.full_like(expected, .25))
        np.testing.assert_array_equal(_targets(world), expected)
        env.reset(mask=np.array([True, False]))
        env.step(np.full_like(expected, .5))
        expected[1, 1] = .25
        np.testing.assert_array_equal(_targets(world), expected)
        env.step(np.full_like(expected, .75))
        expected[1, 0] = .25
        expected[:, 1] = .5
        np.testing.assert_array_equal(_targets(world), expected)
        assert latency.recording()["effective_tick"].tolist() == [[31, 20], [41, 30]]


def test_per_actuator_exact_tick_and_interval_boundary(isaac_backend):
    world = _arm(isaac_backend)
    with make_env(world, []) as env:
        env.reset()
        old = _targets(world)
        ticks = np.array([[0, 4], [2, 1]])
        values = np.full_like(old, .25)
        with world.control_interval(4, .008):
            world.stage_targets(("arm", "position", [0, 1]), values, switch_tick=ticks)
            for k in range(4):
                world.step()
                np.testing.assert_array_equal(_targets(world), np.where(ticks <= (4 if k == 3 else k), values, old))
            with pytest.raises(RuntimeError, match="before the first physics tick"):
                world.stage_targets(("arm", "position", [0, 1]), values, switch_tick=ticks)
        # The boundary write changes the target but must not affect the fourth solve.
        q = host(world.state()["arm"][f.JOINT_POS]).copy()
        env.reset()
        for k in range(4):
            world.set_actuator_targets("arm", "position", np.where(ticks <= k, values, old))
            world.step()
        np.testing.assert_allclose(host(world.state()["arm"][f.JOINT_POS]), q, atol=1e-7)


def _dual_arm_scene():
    # Independent sliders make each axis's first physical response observable.
    arms = {side: SimpleNamespace(joints=tuple(f"{side}_{i}" for i in range(7))) for side in ("left", "right")}
    names = arms["left"].joints + arms["right"].joints + ("finger_l", "finger_r")
    mass = Inertial(1., inertia=(.001, .001, .001, 0., 0., 0.))
    links = (Link("base", mass, collisions=(CollisionGeom("base", Sphere(.02)),)),
             *(Link(n, mass, collisions=(CollisionGeom("pad", Sphere(.02)),)) for n in names))
    joints = tuple(Joint(n, "prismatic", "base", n, Pose((0, .06 * i, .3)), axis=(1., 0., 0.),
                         limits=JointLimits(-1., 1.)) for i, n in enumerate(names))
    drives = tuple(Actuator(n, n, "position", kp=100., kd=10.) for n in names)
    robot = RobotSpec("arm", Asset(AssetIR("bimanual", "base", links, joints, actuators=drives)))
    return SceneSpec(1 / 15, robots=[robot], physics=PhysicsSpec(gravity=(0, 0, 0))), SimpleNamespace(arms=arms)


def test_independent_arm_buses_and_immediate_fingers(isaac_backend, monkeypatch):
    scene, profile = _dual_arm_scene()
    ticks = 67
    tick = scene.control_dt / ticks
    world = make_world(scene, physics=isaac_backend, num_envs=2, seed=7, options={"timestep": tick})
    bus = {"delay_s": .011, "jitter": {"kind": "uniform", "width_s": .002}}
    latency = CommandLatency(world, "arm", {"arms.left": bus, "arms.right": bus}, embodiment=profile)
    with _controls(world, latency) as env:
        env.reset()
        requested = latency.requested_s
        assert requested.shape == (2, 14) and np.all((.009 <= requested) & (requested <= .013))
        for block in (requested[:, :7], requested[:, 7:]):
            assert np.all(block == block[:, :1])
        assert np.unique(requested).size == 4
        # Fingers are unclaimed by the latency node and must switch at tick zero.
        switches = np.zeros((2, 16), dtype=int)
        switches[:, :14] = np.ceil(requested / tick).astype(int)
        values = np.arange(1, 33, dtype=np.float32).reshape(2, 16) / 100
        trace, velocities = _trace(monkeypatch, world)
        env.step(values)
        expected = np.where(np.arange(ticks)[:, None, None] >= switches, values, 0.)
        np.testing.assert_array_equal(trace, expected)
        # Check the same solve received the command, not just the state cache.
        np.testing.assert_array_equal(np.abs(velocities) > 1e-7, expected != 0)


def _linear_arm(backend):
    scene = arm_scene()
    scene = replace(scene, robots=[replace(scene.robots[0], target_interpolation="linear")])
    return make_world(scene, physics=backend, render=False, num_envs=2, options={"timestep": .002})


def test_interpolation_on_release(isaac_backend, monkeypatch):
    """Delayed elbow and immediate shoulder, including a cross-interval preemption."""
    p = np.array([[-.137, .17], [.32, -.2]], np.float32)
    a = np.array([[.333, -.24], [-.19, .45]], np.float32)
    b = np.array([[.1, .13], [.42, -.31]], np.float32)

    world = _linear_arm(isaac_backend)
    latency = CommandLatency(world, "arm", {"bend": .006})
    with _controls(world, latency) as env:
        env.reset()
        world.set_actuator_targets("arm", "position", p)
        trace, velocities = _trace(monkeypatch, world)
        env.step(a)
        env.step(b)
        env.reset(mask=np.array([True, False]))
        reset = _targets(world)[0]
        latency.delay_ticks[1] = 1  # earlier release with two ticks left
        env.step(p)
        got = np.array(trace)
        # Check the actual solves against stepping each effective target
        # directly, not merely the state cache.
        env.reset()
        for k, value in enumerate(got[:20]):
            world.set_actuator_targets("arm", "position", value)
            world.step()
            np.testing.assert_allclose(velocities[-1], velocities[k], rtol=0, atol=1e-6)

    def ramp(start, end):
        return start + (end - start) * (np.arange(1, 11)[:, None] / 10)

    np.testing.assert_allclose(got[:10, :, 1], ramp(p[:, 1], a[:, 1]), rtol=0, atol=1e-6)
    np.testing.assert_array_equal(got[9, :, 1], a[:, 1])
    expected = np.vstack([np.tile(p[:, 0], (3, 1)), ramp(p[:, 0], a[:, 0]), ramp(a[:, 0], b[:, 0])[:7]])
    np.testing.assert_allclose(got[:20, :, 0], expected, rtol=0, atol=1e-6)
    np.testing.assert_array_equal(got[12, :, 0], a[:, 0])
    np.testing.assert_array_equal(got[20:23, 0, 0], np.full(3, reset[0]))
    np.testing.assert_allclose(got[23:, 0, 0], ramp(reset[0], p[0, 0])[:7, 0], rtol=0, atol=1e-6)
    mid = ramp(a[1, 0], b[1, 0])[7, 0]
    np.testing.assert_allclose(got[20:, 1, 0], np.r_[mid, ramp(mid, p[1, 0])[:9, 0]], rtol=0, atol=1e-6)


def test_restore_cancels_only_restored_ramp(isaac_backend):
    from unienv_sim_isaaclab._speed import _verified_runtime

    if not _verified_runtime():
        pytest.skip("Newton solver checkpoints require the verified MJWarp runtime")
    world = _linear_arm(isaac_backend)
    with make_env(world, []) as env:
        env.reset()
        start = _targets(world)
        dest = start + .25
        mask = np.array([True, False])
        with world.control_interval(4, .008):
            world.stage_targets(("arm", "position", None), dest, switch_tick=np.full((2, 2), 2))
            world.step()
            world.step()
            world.step()
            saved = world.native_state(mask)
            restored = _targets(world)[0]
            world.step()
        world.write_native_state(saved, mask)
        with world.control_interval(4, .008):
            for _ in range(4):
                world.step()
                np.testing.assert_array_equal(_targets(world)[0], restored)
        np.testing.assert_array_equal(_targets(world)[1], dest[1])


def test_static_position_batch_matches_per_drive_and_goes_idle(isaac_backend, monkeypatch):
    scene, _ = _dual_arm_scene()
    robot, = scene.robots
    ir = robot.asset.ir
    # Vary bounds across columns. Commands cross both limits during the ramp.
    drives = tuple(replace(a, ctrl_range=(-.1 - i * .01, .2 + i * .01)) for i, a in enumerate(ir.actuators))
    robot = replace(robot, asset=Asset(replace(ir, actuators=drives)), target_interpolation="linear")
    scene = replace(scene, robots=[robot], control_dt=.02)

    def run(batched):
        world = make_world(scene, physics=isaac_backend, render=False, num_envs=2, options={"timestep": .002})
        with make_env(world, []) as env:
            env.reset()
            binding = world._rigids["arm"]
            if not batched:
                monkeypatch.setattr(binding, "static_position_bounds", lambda cache: None)
            calls = []
            publish = binding.update_position_ramp

            def record(cache, bounds):
                calls.append(bounds is not None)
                publish(cache, bounds)

            monkeypatch.setattr(binding, "update_position_ramp", record)
            trace, velocities = _trace(monkeypatch, world)
            switches = np.zeros((2, 16), int)
            switches[1, :7] = 3
            for command in (.7, -.65, None, None):
                with world.control_interval(10, .02):
                    if command is not None:
                        world.stage_targets(("arm", "position", None), np.full((2, 16), command), switch_tick=switches)
                    for _ in range(10):
                        world.step()
            # Delayed columns finish in the third interval. No more GPU
            # target writes, even though the fourth interval is scheduled.
            assert calls == [batched] * 23
            return np.array(trace), np.array(velocities)

    for fast, reference in zip(run(True), run(False), strict=True):
        assert fast.tobytes() == reference.tobytes()
