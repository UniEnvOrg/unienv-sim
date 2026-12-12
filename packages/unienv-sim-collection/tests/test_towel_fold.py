"""Regression tests for the unpinned half fold and its geometric metrics."""
from pathlib import Path

import numpy as np
import pytest

from unienv_sim import SceneSpec, make_env, make_world
from unienv_sim_collection.tasks.towel_fold import ENDS, RADIUS, TowelFoldTask, drive, folded_reference, towel_scene


def test_towel_fold_metric_and_task(monkeypatch):
    pytest.importorskip('mujoco')
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / 'examples'))
    from benchmark_towel_fold import layer_gap

    scene = SceneSpec.from_dict(towel_scene().to_dict())
    assert not scene.deformables[0].attachments
    world = make_world(scene, physics='mujoco', num_envs=2)
    task = TowelFoldTask(world)
    with make_env(world, [task]) as env:
        env.reset()
        rest = world.rest_geometry('towel')
        assert layer_gap(rest, rest.vertices) is None
        folded = folded_reference(rest.vertices)
        assert layer_gap(rest, folded) == pytest.approx(2*RADIUS)
        crossed = folded.copy()
        crossed[rest.vertices[:, 0] < 0., 2] -= .01
        assert layer_gap(rest, crossed) == pytest.approx(-.002)
        points = np.stack((folded, crossed))
        velocity = np.zeros_like(points)
        signals = task.evaluate(dict(points=points, velocity=velocity))
        np.testing.assert_array_equal(signals.success, [True, False])
        velocity[0, :, 2] = .1
        assert not task.evaluate(dict(points=points, velocity=velocity)).success.any()


def test_mujoco_script_lifts_and_folds_without_pins():
    pytest.importorskip('mujoco')
    world = make_world(towel_scene(), physics='mujoco')
    task = TowelFoldTask(world)
    try:
        world.reload()
        world.reload_stage2()
        world.after_reload()
        task.after_reload()
        dt = world.world_timestep
        edge = world.rest_geometry('towel').vertices[:, 0] == -.1
        start = world.state()['towel']['vertex_pos'][0, edge, 2].copy()
        for i in range(round(ENDS[-1]/dt)):
            drive(world, i*dt)
            world.step()
            if i+1 == round(ENDS[1]/dt):
                assert (world.state()['towel']['vertex_pos'][0, edge, 2] > start+.06).all()
        result = world.state()['towel']
        assert task.evaluate(dict(points=result['vertex_pos'], velocity=result['vertex_vel'])).success.all()
    finally:
        world.close()
