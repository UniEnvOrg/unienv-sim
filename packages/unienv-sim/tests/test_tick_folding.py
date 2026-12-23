"""A composed update may fold consecutive ticks, never the hooks around it."""
from types import SimpleNamespace

import numpy as np
import pytest

from unienv_sim import make_env, make_world
from unienv_sim.conformance.scenes import arm_scene, contact_scene, host
from unienv_sim.nodes import ActuatorTargetNode


def _require(backend):
    pytest.importorskip('mujoco')
    if backend == 'mjx':
        pytest.importorskip('mujoco.mjx')
    elif backend == 'mjwarp':
        pytest.importorskip('mujoco_warp')
        if not pytest.importorskip('torch').cuda.is_available():
            pytest.skip('MJWarp requires CUDA')


def _run(backend, contact, fold):
    world = make_world(contact_scene() if contact else arm_scene(), physics=backend, num_envs=2, seed=4)
    nodes = [] if contact else [ActuatorTargetNode(world, 'action', 'arm')]
    with make_env(world, nodes) as env:
        env.reset()
        assert world._can_fold()
        if not fold:
            world._can_fold = lambda: False
        step = world.step
        calls = []

        def measured():
            dt = step()
            calls.append((dt, world._fold_group.folded))
            return dt

        world.step = measured
        trace = []
        for i in range(20):
            calls.clear()
            action = None if contact else np.full((2, 2), .25 if i < 10 else -.125, np.float32)
            elapsed = env.step(action)[-1]['control_step_elapsed_time']
            assert calls == [(world.world_timestep, fold)] * 10
            expected = 0.0
            for dt, _ in calls:  # Python 3.12 sum uses compensated addition.
                expected += dt
            assert elapsed == expected
            trace.append({(entity, key): host(value).copy() for entity, state in world.state().items()
                          for key, value in state.items()})
        return trace


@pytest.mark.parametrize('backend,contact', [('mujoco', False), ('mjx', False), ('mjwarp', False), ('mjwarp', True)])
def test_folded_control_steps_match_individual_ticks(backend, contact):
    _require(backend)
    folded = _run(backend, contact, True)
    reference = _run(backend, contact, False)
    for actual, expected in zip(folded, reference):
        assert actual.keys() == expected.keys()
        for key in actual:
            if contact:
                # MJWarp contact solves lack a cross-run bitwise guarantee (docs/backends/mujoco-warp.md).
                np.testing.assert_allclose(actual[key], expected[key], rtol=1e-5, atol=1e-5)
            else:
                np.testing.assert_array_equal(actual[key], expected[key])


def test_public_intervals_never_fold_and_each_update_rechecks_eligibility():
    _require('mujoco')
    world = make_world(arm_scene(), physics='mujoco')
    with make_env(world, []) as env:
        env.reset()
        with world.control_interval(3, .006, fold=True):
            assert [world._fold_ticks() for _ in range(3)] == [3, 0, 0]
            with world.control_interval(3, .006):
                assert [world._fold_ticks() for _ in range(3)] == [1, 1, 1]
            world._can_fold = lambda: False
            assert [world._fold_ticks() for _ in range(3)] == [1, 1, 1]
            world._can_fold = lambda: True
            assert world._fold_ticks() == 3  # exit before the group's remaining calls
        assert world._fold_ticks() == 1
        with world.control_interval(3, .006):
            assert [world._fold_ticks() for _ in range(3)] == [1, 1, 1]


@pytest.mark.parametrize('backend,reason', [
    ('mujoco', 'schedule'), ('mujoco', 'park'), ('mujoco', 'union'), ('mujoco', 'speed'),
    ('mujoco', 'plugin'), ('mujoco', 'callback'), ('mjx', 'schedule'),
    ('mjwarp', 'schedule'), ('mjwarp', 'park'), ('mjwarp', 'union'),
])
def test_backend_tick_work_disables_folding(backend, reason):
    _require(backend)
    if backend == 'mjx':
        from unienv_sim_mjx.world import MjxWorld as World
    elif backend == 'mjwarp':
        from unienv_sim_mjwarp.world import MjWarpWorld as World
    else:
        from unienv_sim_mujoco.world import MujocoWorld as World, mj
    world = SimpleNamespace(_target_schedule=object() if reason == 'schedule' else None,
                            _parked=[[1]] if reason == 'park' else [], _host=SimpleNamespace(nplugin=reason == 'plugin'),
                            _speed_clamp=object() if reason == 'speed' else None,
                            _pair_reader=SimpleNamespace(spec=SimpleNamespace(union=reason == 'union')))
    if reason == 'callback':
        previous = mj.get_mjcb_control()
        try:
            mj.set_mjcb_control(lambda model, data: None)
            assert not World._can_fold(world)
        finally:
            mj.set_mjcb_control(previous)
    else:
        assert not World._can_fold(world)
