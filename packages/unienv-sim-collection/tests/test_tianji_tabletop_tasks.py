"""T4 B7: deterministic layouts, scripted success, and negative no-op states."""
from contextlib import closing
from math import cos, pi, sin, sqrt

import numpy as np
import pytest
from unienv_sim import Asset, Pose, SceneSpec, make_env, make_world
from unienv_sim.assets import AssetIR, Box, CollisionGeom, Link, Sphere
from unienv_sim.conformance.scenes import host
from unienv_sim.scene import PhysicsSpec
from unienv_sim.state import fields as f
from unienv_sim.state.kinematics import compose_pose
from unienv_sim_collection.scenes import table
from unienv_sim_collection.tasks import (
    DrillBoardTask,
    HammerOnShelfTask,
    SweepTrashTask,
)


def _world(backend):
    # Known-state predicate controls should not rely on transient settling.
    return make_world(SceneSpec(.002, physics=PhysicsSpec(gravity=(0., 0., 0.))), physics=backend,
                      num_envs=2, device='cpu' if backend == 'mujoco' else 'cuda:0', seed=83)


def _rows(pos, quat=(1., 0., 0., 0.)):
    return np.tile((*pos, *quat), (2, 1))


def _stage_required(asset):
    from unienv_sim_assets import resolve
    from unienv_sim_assets.errors import PackageNotFound

    ref = f'local://objects/ycb/{asset}@0.1.0'
    try:
        resolve(ref)
    except PackageNotFound:
        pytest.skip(f'point UNIENV_SIM_ASSETS_LOCAL at the staged YCB {asset} package')
    return ref


def _layout(world, entities):
    state = world.state()
    return {key: host(state[key][f.ROOT_POSE]).copy() for key in entities}


def _repeat_layout(env, world, entities):
    _, obs, _ = env.reset(seed=316, reload=True)
    states = _layout(world, entities)
    params = {key: host(value).copy() for key, value in obs['params'].items()}
    _, obs, _ = env.reset(seed=316, reload=True)
    for key, value in params.items():
        np.testing.assert_array_equal(host(obs['params'][key]), value)
    for key, value in states.items():
        np.testing.assert_array_equal(host(world.state()[key][f.ROOT_POSE]), value)
    return states, params


def _step(env, success, *, reward=None):
    _, actual, ended, truncated, info = env.step(None)
    np.testing.assert_array_equal(host(info['success']), success)
    np.testing.assert_array_equal(host(ended), success)
    np.testing.assert_array_equal(host(truncated), [False, False])
    np.testing.assert_array_equal(host(actual), success if reward is None else reward)
    return info


@pytest.mark.b7
def test_hammer_on_shelf(collection_backend):
    ref = _stage_required('hammer')
    with closing(_world(collection_backend)) as world:
        support = table(world, 'table', pose=Pose((.6, 0., 0.)))
        task = HammerOnShelfTask(world, support, hammer=ref, success_hold=2)
        with make_env(world, [task], render_mode=None) as env:
            layout, params = _repeat_layout(env, world, (task.hammer, task.shelf))
            np.testing.assert_allclose(layout[task.hammer][:, :2], [[.45, .20]] * 2)
            for _ in range(2):
                _step(env, [False, False])
            goal = params['goal'][0].copy()
            goal[2] += .003
            poses = _rows(goal, (sqrt(.5), 0., 0., sqrt(.5)))
            # Both are within the footprint and height band, but a stationary
            # upside-down hammer must not pass just because it is on the deck.
            poses[1, 3:] = (0., 1., 0., 0.)
            poses[1, 2] += .0362
            world.write_state({task.hammer: {f.ROOT_POSE: poses}})
            _step(env, [False, False], reward=[1., 0.])
            _step(env, [True, False])


@pytest.mark.b7
def test_drill_board(collection_backend):
    ref = _stage_required('power_drill')
    with closing(_world(collection_backend)) as world:
        support = table(world, 'table', pose=Pose((.6, 0., 0.)))
        task = DrillBoardTask(world, support, drill=ref, success_hold=2)
        with make_env(world, [task], render_mode=None) as env:
            layout, params = _repeat_layout(env, world, (task.drill, task.board))
            np.testing.assert_allclose(layout[task.drill][:, :2], [[.55, -.35]] * 2)
            np.testing.assert_allclose(task.hole_positions, [
                (x, .0825, z) for z in (.80, .87, .94) for x in (.64, .55, .46)
            ])
            for _ in range(2):
                _step(env, [False, False])
            hole = params['active_hole_index']
            target = np.asarray(task.hole_positions)[[hole[0], (hole[1] + 1) % 9]]
            q = (.5, .5, -.5, -.5)
            offset = compose_pose(_rows((0., 0., 0.), q), _rows(task.bit_tip))[:, :3]
            # 12 mm short of the board face is a touch, not an insertion.
            poses = np.c_[target - offset - (0., .012, 0.), np.tile(q, (2, 1))]
            world.write_state({task.drill: {f.ROOT_POSE: poses}})
            _step(env, [False, False], reward=[1., 0.])
            _step(env, [True, False])


def _prop(name, *pieces):
    """Original primitive B7 stand-ins only; no legacy prop resources."""
    shapes = tuple(CollisionGeom(str(i), shape, Pose(center)) for i, (shape, center) in enumerate(pieces))
    return Asset(AssetIR(name, 'base', (Link('base', collisions=shapes),)))


@pytest.mark.b7
def test_sweep_trash(collection_backend):
    pan = _prop('pan', (Box((.20, .24, .008)), (.10, 0., .004)),
                (Box((.20, .01, .055)), (.10, .12, .0275)),
                (Box((.20, .01, .055)), (.10, -.12, .0275)),
                (Box((.01, .24, .055)), (.20, 0., .0275)))
    brush = _prop('brush', (Box((.20, .04, .03)), (0., 0., .015)))
    paper = _prop('paper', (Sphere(.009), (0., 0., .009)))
    with closing(_world(collection_backend)) as world:
        support = table(world, 'table', pose=Pose((.6, 0., 0.)))
        task = SweepTrashTask(world, support, brush=brush, dustpan=pan, paper=[paper, paper], success_hold=2)
        with make_env(world, [task], render_mode=None) as env:
            entities = (task.dustpan, task.brush, *task.paper)
            _repeat_layout(env, world, entities)
            for _ in range(2):
                _step(env, [False, False])
            # Success follows a moved and yawed pan. The second environment
            # has both balls inside, but its second ball is still moving.
            q = (cos(pi / 8), 0., 0., sin(pi / 8))
            pan_pose = _rows((.76, -.21, .82), q)
            updates = {task.dustpan: {f.ROOT_POSE: pan_pose}}
            for key, x, y in zip(task.paper, (.06, .12), (-.025, .025)):
                updates[key] = {f.ROOT_POSE: compose_pose(pan_pose, _rows((x, y, .012)))}
            twist = np.zeros((2, 6))
            twist[1, 0] = .10
            updates[task.paper[1]][f.ROOT_TWIST] = twist
            world.write_state(updates)
            _step(env, [False, False], reward=[1., 0.])
            _step(env, [True, False])
            np.testing.assert_array_equal(host(task.get_info()['paper_in_pan']), np.ones((2, 2), dtype=bool))
            np.testing.assert_array_equal(host(task.get_info()['paper_at_rest']), [[True, True], [True, False]])
            env.reset()
            # Same containing pan-local coordinates and zero velocities,
            # but the second pan now faces down. Neither geometry nor the
            # hold alone should authorize success for that row.
            pan_pose[1, 3:] = (0., 1., 0., 0.)
            updates = {task.dustpan: {f.ROOT_POSE: pan_pose}}
            for key, x, y in zip(task.paper, (.06, .12), (-.025, .025)):
                paper_pose = compose_pose(pan_pose, _rows((x, y, .012)))
                updates[key] = {f.ROOT_POSE: paper_pose, f.ROOT_TWIST: np.zeros((2, 6))}
            world.write_state(updates)
            _step(env, [False, False], reward=[1., 0.])
            _step(env, [True, False])
            for label in ('paper_in_pan', 'paper_at_rest'):
                np.testing.assert_array_equal(host(task.get_info()[label]), np.ones((2, 2), dtype=bool))
            # Reset only row zero; layout and task draws for row one stay put.
            states = _layout(world, entities)
            params = {key: host(value).copy() for key, value in task.parameters.items()}
            env.reset(mask=np.array([True, False]))
            for key, value in states.items():
                np.testing.assert_array_equal(host(world.state()[key][f.ROOT_POSE])[1], value[1])
            for key, value in params.items():
                np.testing.assert_array_equal(host(task.parameters[key])[1], value[1])
            assert not np.array_equal(host(world.state()[task.dustpan][f.ROOT_POSE])[0], states[task.dustpan][0])
