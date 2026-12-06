"""Small, project-authored conformance assets. No third-party meshes or fixture stubs."""

from functools import lru_cache
from pathlib import Path

from unienv_sim import Asset, ObjectSpec, Pose, RobotSpec, SceneSpec


@lru_cache
def asset(name):
    return Asset.load(Path(__file__).with_name("fixtures") / name)


def arm_scene():
    return SceneSpec(.02, robots=[RobotSpec("arm", asset("arm.xml"), base_pose=Pose((0, 0, .5)))])


def contact_scene():
    return SceneSpec(.02, objects=[ObjectSpec("floor", asset("floor.xml"), fixed=True),
                                   ObjectSpec("box", asset("box.urdf"), pose=Pose((0, 0, .13)))])


def initialize(world, *, seed=None):
    world.reload(seed=seed)
    world.reload_stage2()
    world.after_reload()
    return world
