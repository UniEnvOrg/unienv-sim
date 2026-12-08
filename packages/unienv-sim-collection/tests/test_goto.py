"""Offline tracking on the portable arm, with a local FR3 checkout as an optional fixture."""

from contextlib import closing

import numpy as np
import pytest

from unienv_sim import Asset, RobotSpec, SceneSpec, make_env, make_world
from unienv_sim.assets import get_exporter
from unienv_sim.conformance.controllers import contract_arm
from unienv_sim.controllers import EEFPoseController, NumpyDampedLeastSquaresIK
from unienv_sim.nodes import LinkPoseNode
from unienv_sim.plugins import resolve_override
from unienv_sim.scene import PhysicsSpec
from unienv_sim_collection.policies import Fn, ObsMap, RefPolicy, goto
from unienv_sim_collection.policies.motion import pose_error


@pytest.mark.b7
def test_goto_reaches(collection_backend, pytestconfig, tmp_path, record_property):
    fr3 = pytestconfig.getoption("--fr3")
    if fr3:
        asset = Asset.load(fr3)
        robot = RobotSpec("arm", asset, initial_joint_positions=dict(zip(
            (f"fr3_joint{i}" for i in range(1, 8)), (0, -.785, 0, -2.356, 0, 1.571, .785))))
        link, travel = "attachment_site", .035
        physics = PhysicsSpec()
    else:
        asset = Asset.load(get_exporter("ir-json").export(contract_arm(), tmp_path).path)
        robot = RobotSpec("arm", asset)
        link, travel = "tcp", .06
        physics = PhysicsSpec(gravity=(0., 0., 0.))
    dt = .02
    world = make_world(SceneSpec(dt, robots=[robot], physics=physics), physics=collection_backend, num_envs=2)
    with closing(world):
        # Check the native controller when supplied; choose the deterministic portable solver otherwise.
        solver = "native" if resolve_override(collection_backend, "EEFPoseController") else NumpyDampedLeastSquaresIK()
        ctrl = EEFPoseController(world, "eef", "arm", link, mode="delta", frame="world", rotation="axis_angle",
                                 solver=solver)
        env = make_env(world, [ctrl, LinkPoseNode(world, "tcp", "arm", link)], render_mode=None)
        with env:
            ctx, obs, _ = env.reset()
            xp = env.backend
            start = xp.concat((obs["position"][:, 0], obs["orientation"][:, 0]), axis=-1)
            offset = xp.asarray([[travel, 0, 0, 0, 0, 0, 0], [-travel, 0, 0, 0, 0, 0, 0]],
                                dtype=start.dtype, device=env.device)
            target = start + offset
            goal = Fn(lambda xp, obs, state: state["entry"][:, 0] + offset)
            policy = RefPolicy.from_env(env, goto(goal, max_lin=.15, pos_tol=.004, rot_tol=.04, settle=.04),
                                        ObsMap(tcp={"arm": ()}))
            policy.reset(ctx, obs)
            for _ in range(120):
                action = policy.get_action()
                obs, *_ = env.step(action)
                policy.observe_transition(action, obs, dt)
            end = xp.concat((obs["position"][:, 0], obs["orientation"][:, 0]), axis=-1)
            error, angle = (xp.to_numpy(v) for v in pose_error(xp, end, target))
            record_property("tracking_m", error.tolist())
            record_property("tracking_rad", angle.tolist())
            record_property("controller", env.action_space.metadata.get("solver"))
            record_property("fixture", "Menagerie FR3" if fr3 else "synthetic contract arm")
            assert xp.to_numpy(policy.status()["success"]).all(), (policy.status(), error)
            assert np.max(error) < .005 and np.max(angle) < .04, (error, angle)
