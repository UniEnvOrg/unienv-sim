"""Pose-controller conformance for every physics backend selected by the kit."""
from dataclasses import asdict

import numpy as np
import pytest

from unienv_sim import Asset, make_env, make_world
from unienv_sim.assets import get_exporter
from unienv_sim.controllers import EEFPoseController, NumpyDampedLeastSquaresIK
from unienv_sim.plugins import resolve_override
from unienv_sim.scene import PhysicsSpec, RobotSpec, SceneSpec
from unienv_sim.state import fields as f

from .controllers import check_controller_contract, contract_arm, track_reference_trajectories


@pytest.fixture
def controller_asset(tmp_path):
    fixture = get_exporter("ir-json").export(contract_arm(), tmp_path)
    return Asset.load(fixture.path)


def _solver_factory(backend):
    # Check a registered override, or explicitly use the portable implementation that does
    # not require extra dependencies or spend most of the small contract test compiling.
    return None if resolve_override(backend, "EEFPoseController") else NumpyDampedLeastSquaresIK


def test_eef_action_contract(sim_backend, physics, controller_asset, record_property):
    result = check_controller_contract(lambda scene: make_world(scene, physics=sim_backend),
                                      lambda ir: controller_asset, solver_factory=_solver_factory(sim_backend))
    record_property("controller", {"action_contract": [
        dict(mode=mode, frame=frame, rotation=rotation, max_position_m=pos, max_rotation_rad=rot)
        for (mode, frame, rotation), (pos, rot) in result.items()]})


def test_eef_tracks_reference_paths(sim_backend, physics, controller_asset, record_property):
    # Isolate pose tracking from gravity compensation; the opt-in FR3 corpus uses gravity.
    scene = SceneSpec(.02, robots=[RobotSpec("arm", controller_asset)], physics=PhysicsSpec(gravity=(0., 0., 0.)))
    factory = _solver_factory(sim_backend)
    result = track_reference_trajectories(make_world(scene, physics=sim_backend), "arm", "tcp",
                                           solver=None if factory is None else factory(), samples=9,
                                           radius=.01, sweep_rad=.10, settle_steps=20,
                                           position_tol=None, rotation_tol=None)
    record_property("controller", {"tracks_reference_paths": {name: asdict(row) for name, row in result.items()}})
    for name, row in result.items():
        assert row.max_position_m <= .003, (name, row)
        assert row.max_rotation_rad <= .01, (name, row)


def test_eef_optional_l1_replay(sim_backend, physics, controller_asset):
    scene = SceneSpec(.02, robots=[RobotSpec("arm", controller_asset)])
    world = make_world(scene, physics=sim_backend)
    node = EEFPoseController(world, "eef", "arm", "tcp", solver=NumpyDampedLeastSquaresIK())
    env = make_env(world, [node], render_mode=None)
    try:
        env.reset()
        if f.CONTROLLER not in world.state_space["arm"].keys():
            pytest.skip("backend does not publish optional controller L1 state")
        assert f.CONTROLLER in world.state()["arm"]
        initial = world.state()["arm"][f.CONTROLLER]["eef"]
        recorded = initial + .05
        world.write_state({"arm": {f.CONTROLLER: {"eef": recorded}}})
        np.testing.assert_array_equal(world.backend.to_numpy(world.state()["arm"][f.CONTROLLER]["eef"]),
                                      world.backend.to_numpy(recorded))
        env.reset()
        np.testing.assert_array_equal(world.backend.to_numpy(world.state()["arm"][f.CONTROLLER]["eef"]),
                                      world.backend.to_numpy(initial))
    finally:
        env.close()
