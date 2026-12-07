"""Probe every declared command kind, including unclipped L1 targets."""

from dataclasses import replace

import numpy as np
import pytest

from unienv_sim import Asset, PhysicsSpec, RobotSpec, SceneSpec
from unienv_sim.assets import Actuator
from unienv_sim.state import fields as f
from unienv_sim.state.compat import select

from .scenes import assert_close, assert_equal, initialize
from .test_overrides import mechanism


def _slide(drives):
    source = Asset(replace(mechanism().ir, actuators=drives))
    return SceneSpec(.004, robots=[RobotSpec("slide", source)], physics=PhysicsSpec(gravity=(0, 0, 0)))


def test_velocity_target_tracks_analytic_response(create_world, physics):
    if "velocity" not in getattr(physics.capabilities, "actuator_kinds", ()):
        pytest.skip("velocity command kind not separately claimed")
    scene = _slide((Actuator("servo", "slide", "velocity", kd=8.),))
    world = initialize(create_world(scene, num_envs=2))
    world.set_actuator_targets("slide", "velocity", [[.8], [-.3]])
    for _ in range(50):
        world.step()
    t = 50 * world.world_timestep
    assert_close(world.state()["slide"][f.JOINT_VEL][:, 0], (1 - np.exp(-8*t))*np.array([.8, -.3]), atol=.009)


def test_l1_replay_multiple_drives_per_joint(create_world, physics):
    if not {"position", "velocity", "effort"} <= set(getattr(physics.capabilities, "actuator_kinds", ())):
        pytest.skip("all three command kinds must be separately claimed")
    scene = _slide((Actuator("hold", "slide", "position", kp=2., ctrl_range=(-.125, .125)),
                    Actuator("go", "slide", "velocity", kd=8., ctrl_range=(-.25, .25)),
                    Actuator("trim", "slide", "velocity", kd=4., gear=-2.),
                    Actuator("push", "slide", "effort", effort_limit=1., gear=2.)))
    world = initialize(create_world(scene, num_envs=3))
    mask = np.array([True, False, True])
    positive = np.array([[.125], [-.125]])
    world.set_actuator_targets("slide", "position", 16 * positive, [0], mask)
    world.set_actuator_targets("slide", "velocity", 16 * positive, [1], mask)
    world.set_actuator_targets("slide", "velocity", -positive, [2], mask)
    world.set_actuator_targets("slide", "effort", 64 * positive, [3], mask)
    fields = select(world.state(mask))
    targets = fields["slide"]
    assert_equal(targets[f.ACTUATOR_TARGET_POS], [[2, 0, 0, 0], [-2, 0, 0, 0]])
    assert_equal(targets[f.ACTUATOR_TARGET_VEL], [[0, 2, -.125, 0], [0, -2, .125, 0]])
    assert_equal(targets[f.ACTUATOR_EFFORT], [[0, 0, 0, 8], [0, 0, 0, -8]])
    world.step()
    first = world.state()["slide"][f.JOINT_VEL]
    # At rest F = 2*.125 + 8*.25 - 4*.125 + 1 = 2.75 N, with native
    # saturation for both servo input and effort, and 1 kg effective mass.
    assert_close(first[:, 0] / world.world_timestep, [2.75, 0, -2.75], atol=.11, rtol=0)
    world.reset(mask=mask)
    world.write_state(fields, mask)
    for key in (f.ACTUATOR_TARGET_POS, f.ACTUATOR_TARGET_VEL, f.ACTUATOR_EFFORT):
        assert_equal(world.state(mask)["slide"][key], targets[key])
    world.step()
    assert_close(world.state()["slide"][f.JOINT_VEL], first, atol=1e-7, rtol=0)
