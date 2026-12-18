"""Control-interval write elision and lazy Isaac Lab data updates."""
from dataclasses import replace

import numpy as np
import pytest
from unienv_sim import ObjectSpec, Pose
from unienv_sim.conformance.helpers import check_target_schedule
from unienv_sim.conformance.scenes import arm_scene, asset, host, initialize
from unienv_sim.state import fields as f

pytestmark = [pytest.mark.gpu, pytest.mark.newton]


def test_target_switches(isaac_backend, isaac_world):
    w = initialize(isaac_world(arm_scene(), physics=isaac_backend, render=False, num_envs=2))
    check_target_schedule(w)


def test_deferred_updates(isaac_backend, isaac_world):
    scene = replace(arm_scene(), objects=[ObjectSpec('box', asset('box.urdf'), pose=Pose((1, 0, 1)))])
    w = initialize(isaac_world(scene, physics=isaac_backend, render=False, num_envs=1))
    arm, box = w._rigids['arm'], w._rigids['box']
    ticks = 12

    def trial(raw):
        w.reset()
        w.set_actuator_targets('arm', 'position', np.array([[.2, -.3]], np.float32))
        assert arm.dirty and not box.dirty
        result = []
        with w.control_interval(ticks, ticks * w.world_timestep):
            for i in range(ticks):
                w.step()
                assert not arm.dirty and not box.dirty
                if raw:
                    assert not arm._pending_ticks and not box._pending_ticks
                elif i == 2:
                    assert box._pending_ticks == 3
                if i == 2:
                    result.append(host(w.state()['box'][f.ROOT_TWIST]).copy())
                    assert not box._pending_ticks  # mid-interval read
                if i == 5:
                    w.write_state({'box': {f.ROOT_TWIST: np.ones((1, 6), np.float32)}})
                    assert not box._pending_ticks  # mid-interval write
        assert not arm._pending_ticks and not box._pending_ticks
        result.extend(host(v).copy() for e in w.state().values() for v in e.values())
        for data in (arm.native.data, box.native.data):
            result.append(host(data.body_com_acc_w.torch).copy())
        result.append(host(arm.native.data.joint_acc.torch).copy())
        return result

    deferred = trial(False)
    # A native handle can outlive the call; it must keep receiving updates.
    assert w.native_assets['arm'] is arm.native
    for before, after in zip(trial(True), deferred, strict=True):
        assert before.tobytes() == after.tobytes()


def test_imu_keeps_substep_acceleration(isaac_backend):
    from unienv_sim import make_env, make_world
    from unienv_sim.conformance.helpers import sensor_case
    from unienv_sim.nodes import IMUNode

    scene, params = sensor_case('IMU', isaac_backend)
    w = make_world(scene, physics=isaac_backend, render=False, num_envs=1)
    imu = IMUNode(w, 'sensor', **params)
    with make_env(w, [imu]) as env:
        def trial():
            env.reset()
            w.write_state({'rig': {f.JOINT_VEL: np.array([[.8]], np.float32)}})
            samples = []
            with w.control_interval(8, 8 * w.world_timestep):
                for i in range(8):
                    w.step()
                    assert not w._rigids['rig']._pending_ticks
                    if i:  # first difference after reset may include stale velocity history
                        data = w._rigids['rig'].native.data
                        samples.extend(host(v).copy() for v in (data.joint_acc.torch, data.body_com_acc_w.torch,
                                                               imu.get_observation()['specific_force']))
            return samples

        managed = trial()
        assert 'rig' in w.native_assets
        for before, after in zip(trial(), managed, strict=True):
            assert np.isfinite(after).all()
            assert before.tobytes() == after.tobytes()
