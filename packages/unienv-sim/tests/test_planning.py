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
    from unienv_sim import Asset
    from unienv_sim.assets import Inertial

    robot, = scene.robots
    ir = robot.asset.ir
    # A floating physics fixture needs an inertial on its collidable base.
    base = Inertial(1., inertia=(.01, .01, .01, 0., 0., 0.))
    floating = Asset(replace(ir, links=tuple(replace(link, inertial=base) if link.name == ir.root else link
                                             for link in ir.links)))
    world = initialize(make_world(replace(scene, robots=(replace(robot, asset=floating, fixed_base=False),)),
                                  physics="reference"))
    try:
        with pytest.raises(ValueError, match="fixed-base"):
            PlanningScene(world, "robot", "tcp", tmp_path, .05)
    finally:
        world.close()


def test_planning_velocity_is_metadata_and_bounds_curobo_urdf(tmp_path):
    from xml.etree import ElementTree

    from unienv_sim import Asset, make_world
    from unienv_sim.assets.scaling import scale_ir
    from unienv_sim.conformance.planning_case import planning_case
    from unienv_sim.conformance.scenes import initialize
    from unienv_sim.planning._scene import PlanningScene

    scene = planning_case()
    ir = scene.robots[0].asset.ir
    loaded = Asset.load(Asset(ir).export("ir-json", tmp_path / "ir").path).ir
    assert all(j.limits.velocity is None and j.limits.planning_velocity == 2. for j in loaded.movable_joints)
    assert all(j.limits.planning_velocity == 4. for j in scale_ir(loaded, 2.).movable_joints)
    physical = Asset(loaded).export("urdf+glb", tmp_path / "physics", role="physics").path
    world = initialize(make_world(scene, physics="reference", num_envs=2))
    try:
        planner = PlanningScene(world, "robot", "tcp", tmp_path / "planner", .04)
        assert planner.document["velocity"] == [2., 2.]
        assert all(j.limits.velocity is None for j in world.asset_ir("robot").movable_joints)
        original = ElementTree.parse(physical).findall("./joint/limit")
        assert all(lim.get("velocity") != "2" for lim in original)
    finally:
        world.close()
