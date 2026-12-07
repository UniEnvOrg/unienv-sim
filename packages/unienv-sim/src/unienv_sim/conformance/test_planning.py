"""Execute batched cuRobo commands on the real physics world, not just its model."""
import os

import numpy as np
import pytest

from unienv_sim import HostConfig, make_env
from unienv_sim.planning import CuRoboPlanner
from unienv_sim.plugins import resolve_component

from .planning_case import planning_case
from .scenes import host


@pytest.fixture
def planner_host(pytestconfig):
    if not pytestconfig.getoption("--curobo"):
        pytest.skip("opt in to CUDA planning with --curobo")
    if path := os.getenv("UNIENV_CUROBO_PYTHON"):
        return HostConfig(interpreter=path, startup_timeout=120., call_timeout=300.)
    pytest.importorskip("curobo")
    torch = pytest.importorskip("torch")
    if not torch.cuda.is_available():
        pytest.skip("cuRobo requires CUDA")
    return None


def _world(create_world, sim_backend, physics):
    if physics.capabilities.parallel_envs == "single" or "Contact" not in physics.components:
        pytest.skip("requires batched position actuators and the Contact component")
    world = create_world(planning_case(), num_envs=2)
    contact = resolve_component(sim_backend, "Contact")(world, "contact", "robot", ["tool"])
    env = make_env(world, [contact])
    env.reset()
    return world, env


def _command(world, env, position):
    xp = world.backend
    world.set_actuator_targets("robot", "position", xp.asarray(position, dtype=xp.default_floating_dtype,
                                                              device=world.device), actuator_ids=[0, 1])
    observed = host(env.step(None)[0]["net_force"])
    assert np.isfinite(observed).all()
    assert np.abs(observed).max() < 1e-3
    joints = host(world.state()["robot"]["joint_pos"])
    assert np.abs(joints).max() <= .60001


def test_curobo_plan_executes_without_contacts(planner_host, create_world, sim_backend, physics, record_property):
    world, env = _world(create_world, sim_backend, physics)
    try:
        with CuRoboPlanner(world, "robot", "tcp", host=planner_host) as planner:
            joint_goal = np.array([[.42, .15], [.42, -.15]], np.float32)
            goal = np.concatenate((joint_goal, np.tile([.528, 1., 0., 0., 0.], (2, 1))), axis=1)
            plan = planner.plan(goal)
            assert plan.success.all() and (plan.length > 10).all()
            assert plan.dt == world.scene.control_dt
            assert plan.joint_names == ("slide_x", "slide_y")
            assert plan.metadata["units"] == ("m", "m")
            # At x=0 the straight line would intersect; check actual detour.
            for row, length in enumerate(plan.length):
                samples = plan.position[row, :length]
                assert np.abs(samples).max() <= .6
                middle = np.argmin(np.abs(samples[:, 0]))
                assert abs(samples[middle, 1]) > .13
            for t in range(plan.position.shape[1] + 35):
                _command(world, env, plan.position[np.arange(2), np.minimum(t, plan.length - 1)])
            error = float(np.max(np.abs(host(world.state()["robot"]["joint_pos"]) - joint_goal)))
            record_property("joint_goal_error_m", error)
            assert error < .007
            # This goal is inside the collision envelope in row 0. Move only
            # the other obstacle away, then verify the same goal is reachable there.
            mask = np.array([False, True])
            xp = world.backend
            world.write_state({"block": {"root_pose": xp.asarray([[0., .5, .5, 1., 0., 0., 0.]],
                                                                  dtype=xp.default_floating_dtype, device=world.device)}}, mask)
            blocked = planner.plan([0., 0.], frame="joint")
            assert blocked.success.tolist() == [False, True]
            assert blocked.length[0] == 0 and np.isnan(blocked.position[0]).all()
    finally:
        env.close()


def test_curobo_mpc_receding_horizon(planner_host, create_world, sim_backend, physics, record_property):
    world, env = _world(create_world, sim_backend, physics)
    try:
        with CuRoboPlanner(world, "robot", "tool", host=planner_host) as planner:
            goal = np.array([[-.42, .012], [-.42, -.012]], np.float32)
            # An ordinary position servo has no velocity feed-forward. Hold
            # each short command for the fixture's low-speed tracking mode.
            for _ in range(240):
                command = planner.mpc(goal, frame="joint")
                assert command.success.all() and (command.length == 1).all()
                assert command.dt == world.scene.control_dt
                for _ in range(4):
                    _command(world, env, command.position[:, 0])
                if np.max(np.abs(host(world.state()["robot"]["joint_pos"]) - goal)) < .008:
                    break
            error = float(np.max(np.abs(host(world.state()["robot"]["joint_pos"]) - goal)))
            record_property("mpc_goal_error_m", error)
            assert error < .008
            planner.reset_mpc()
            assert planner.mpc(goal, frame="joint").success.all()
    finally:
        env.close()
