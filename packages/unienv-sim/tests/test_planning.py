"""Validation and geometry conversion do not require a CUDA installation."""
from dataclasses import replace

import numpy as np
import pytest
from unienv_sim import make_world
from unienv_sim.conformance.planning_case import planning_case
from unienv_sim.conformance.scenes import initialize
from unienv_sim.planning import CuRoboPlanner
from unienv_sim.planning._scene import PlanningScene


def test_planner_snapshot_and_generated_robot(tmp_path):
    world = initialize(make_world(planning_case(), physics="reference", num_envs=2))
    try:
        scene = PlanningScene(world, "robot", "tcp", tmp_path, .05)
        assert 'name="tcp"' in scene.document["urdf"]
        assert scene.document["names"] == ["slide_x", "slide_y"]
        assert scene.document["spheres"]["tool"] == [{"center": [0., 0., 0.], "radius": .055}]
        q, _, root, poses = scene.snapshot()
        np.testing.assert_allclose(q, [[-.42, 0.], [-.42, 0.]])
        np.testing.assert_allclose(root[:, :3], [[0., 0., .5]] * 2)
        assert poses.shape == (2, 1, 7)
        np.testing.assert_allclose(poses[:, 0, :3], 0.)
    finally:
        world.close()


def test_planning_requires_built_scene_and_fixed_base(tmp_path):
    scene = planning_case()
    world = make_world(scene, physics="reference")
    with pytest.raises(ValueError, match="Build the world"):
        CuRoboPlanner(world, "robot", "tcp")
    world = initialize(make_world(replace(scene, robots=(replace(scene.robots[0], fixed_base=False),)), physics="reference"))
    try:
        with pytest.raises(ValueError, match="fixed-base"):
            PlanningScene(world, "robot", "tcp", tmp_path, .05)
    finally:
        world.close()
