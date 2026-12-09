"""Shared recording and B7 replay protocol for the runnable collection examples."""

from argparse import ArgumentParser
from collections.abc import Callable, Mapping
from dataclasses import asdict, dataclass
from functools import partial
from json import dumps
from pathlib import Path

import numpy as np
from unienv_interface.world import WorldEnv
from unienv_sim.nodes import RecordingNode
from unienv_sim.recording import Episode, replay_gate
from unienv_sim_collection.testing import B7


@dataclass(frozen=True)
class Demo:
    env: WorldEnv
    make_driver: Callable
    recorder: RecordingNode | None = None


def recorder(world, directory, name, *, observations=False):
    # All four cameras are static. Preview-only robot cameras need not exist in a replay.
    return None if directory is None else RecordingNode(world, directory=directory, task=name,
                                                         observations=observations, include_render=False)


def _host(env, value):
    return env.backend.to_numpy(value)


def _snapshot(env):
    def leaves(tree, path=()):
        if isinstance(tree, Mapping):
            for name, value in tree.items():
                yield from leaves(value, (*path, name))
        else:
            yield path, _host(env, tree).copy()

    state = env.world.record_state(level='L0', include_render=False)['physics']
    return dict(leaves({'physics': state, 'observation': env.node.get_observation()}))


def _assert_reset_equal(actual, expected, path):
    # Backend FK can normalize reset quaternions in a different order after a
    # masked write. Allow floating-point roundoff only in the reset rows.
    if np.issubdtype(actual.dtype, np.floating):
        np.testing.assert_allclose(actual, expected, atol=1e-6, rtol=1e-6, err_msg='/'.join(path))
    else:
        np.testing.assert_array_equal(actual, expected, err_msg='/'.join(path))


def check_reset(factory):
    """Reseed one changed row without restoring or changing the other row."""
    demo = factory(num_envs=2)
    with demo.env as env:
        env.reset()  # initialize observations; both later resets use the reset stream
        seed = env.world.sampler.seed
        env.reset(seed=seed)
        first = _snapshot(env)
        context, obs, _ = env.reset(seed=seed)
        expected = _snapshot(env)
        assert expected.keys() == first.keys()
        for key, value in expected.items():
            _assert_reset_equal(value, first[key], key)

        driver = demo.make_driver(env)
        driver.reset(context, obs)
        for _ in range(40):
            action = driver.get_action()
            obs, *_ = env.step(action)
            driver.observe_transition(action, obs, env.world.scene.control_dt)
        changed = _snapshot(env)
        physics = [key for key in expected if key[0] == 'physics']
        for row in (0, 1):
            assert any(not np.array_equal(changed[key][row], expected[key][row], equal_nan=True) for key in physics), (
                f'Row {row} did not move before the masked reset')
        env.reset(seed=seed, mask=np.array([True, False]))
        after = _snapshot(env)
        assert after.keys() == changed.keys() == expected.keys()
        for key, value in after.items():
            _assert_reset_equal(value[0], expected[key][0], key)
            np.testing.assert_array_equal(value[1], changed[key][1], err_msg='/'.join(key))


def record_demo(factory, directory, *, steps, snapshot=None):
    """Capture one real action rollout. Reset/pose writes are not part of the policy."""
    if steps < 1:
        raise ValueError('A demonstration needs a positive step limit')
    demo = factory(num_envs=1, directory=directory, preview=snapshot is not None)
    with demo.env as env:
        driver = demo.make_driver(env)
        context, obs, info = env.reset()
        assert not _host(env, info['success']).any(), 'Task already succeeds at reset'
        driver.reset(context, obs)
        for _ in range(steps):
            action = driver.get_action()
            obs, _, done, timeout, info = env.step(action)
            driver.observe_transition(action, obs, env.world.scene.control_dt)
            success = _host(env, info['success']).all()
            status = driver.status() if hasattr(driver, 'status') else None
            if success and (status is None or _host(env, status['success']).all()):
                if snapshot is not None:
                    snapshot(env, driver, obs, action)
                break
            if (_host(env, done).any() or _host(env, timeout).any() or
                    (status is not None and _host(env, status['failure']).any())):
                break
        else:
            raise AssertionError(f'Demonstration exhausted {steps} control ticks (last policy status: {status})')
        assert success, f'Reference demonstration did not solve the task: {status}'
        assert status is None or _host(env, status['success']).all(), status
    path, = demo.recorder.episodes
    return path


def verify_demo(factory, path, *, expected_licenses=()):
    with Episode(path) as episode:
        assert len(episode) and episode.metadata['outcome']['success']
        rows = episode.metadata['build_report']['assets_provenance']

        def licences(row):
            assert row.get('tier') != 'nc', 'Recording includes non-commercial assets'
            return set(row['licenses']).union(*(licences(part) for part in row.get('parts', {}).values()))

        labels = set().union(*(licences(row) for entities in rows.values() for row in entities.values()))
        assert labels, 'No asset licences in the recording'
        assert set(expected_licenses) <= labels, (expected_licenses, labels)
        result = replay_gate(lambda _: factory(num_envs=1).env, [episode], threshold=1., noop_action=passive)
        assert result.passed, result
        return {**asdict(result), 'licenses': sorted(labels), 'frames': len(episode)}


def passive(_):
    # An omitted command holds the existing arm/hand or rail position targets.
    return {}


def run_cli(factory, *, steps, description, snapshot=None, extra=()):
    parser = ArgumentParser(description=description)
    parser.add_argument('directory', type=Path, help='Where to write the local episode')
    parser.add_argument('--backend', choices=B7, default='mujoco')
    parser.add_argument('--seed', type=int, default=83)
    parser.add_argument('--verify', action='store_true', help='Check masked reset and run replay/replay/no-op')
    if snapshot is not None:
        parser.add_argument('--snapshot', type=Path, help='Optional final diagnostic overlay PNG')
    for flag, default, help_text in extra:
        parser.add_argument(flag, default=default, help=help_text)
    args = parser.parse_args()
    options = {flag[2:].replace('-', '_'): getattr(args, flag[2:].replace('-', '_')) for flag, _, _ in extra}
    build = partial(factory, backend=args.backend, seed=args.seed, **options)
    if args.verify:
        check_reset(build)
    image = getattr(args, 'snapshot', None)
    shot = partial(snapshot, image) if image is not None else None
    path = record_demo(build, args.directory, steps=steps, snapshot=shot)
    print(path)
    if args.verify:
        print(dumps(verify_demo(build, path), indent=2))
