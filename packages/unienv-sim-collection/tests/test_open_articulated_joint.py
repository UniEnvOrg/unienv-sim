"""T3 B7: opening follows canonical scalar state and reset writes packed rows."""
from contextlib import closing

import numpy as np
import pytest
from unienv_sim import Asset, Pose, RobotSpec, SceneSpec, make_env, make_world
from unienv_sim.assets import (
    AssetIR,
    Box,
    CollisionGeom,
    Frame,
    Inertial,
    Joint,
    JointLimits,
    Link,
)
from unienv_sim.conformance.scenes import arm_scene, host
from unienv_sim.scene import Dist, PhysicsSpec
from unienv_sim.state import fields as f
from unienv_sim_collection.embodiments import Embodiment, EmbodimentHandle
from unienv_sim_collection.tasks import OpenArticulatedJointTask


def _drawer():
    def body(name):
        return Link(name, Inertial(.2, inertia=(.002, .002, .002, 0., 0., 0.)),
                    collisions=(CollisionGeom("box", Box((.03, .03, .03))),))

    return Asset(AssetIR("cabinet", "base", (body("base"), body("slider"), body("spare")), (
        Joint("slide", "prismatic", "base", "slider", Pose((.1, 0., 0.)), axis=(1., 0., 0.),
              limits=JointLimits(-.3, .1)),
        Joint("second_slide", "prismatic", "base", "spare", Pose((.1, .2, 0.)), axis=(1., 0., 0.),
              limits=JointLimits(-.3, .3)),
    ), frames=(Frame("pull", "slider", Pose((.03, 0., .06))),)))


class _Fraction(Dist[float]):
    """A custom C3 stream without declared support, used for both inputs."""

    def __init__(self, start):
        self.start = start

    def sample(self, rng, n):
        return self.start + .08 * rng.random(n)

    def sample_counter(self, uniform01, n):
        return self.start + uniform01() * .08


@pytest.mark.b7
def test_open_articulated_joint(collection_backend, record_property):
    arm = arm_scene().robots[0]
    # Four physics updates per control step, with identical settings on B7.
    timing = {collection_backend: {"adapter": {"timestep": .005}}}
    drawer = RobotSpec("drawer", _drawer(), base_pose=Pose((1., 0., 0.)),
                       initial_joint_positions={"second_slide": .06})
    spec = SceneSpec(.02, robots=[arm, drawer], physics=PhysicsSpec(gravity=(0., 0., 0.), backends=timing))
    device = None if collection_backend == "mujoco" else "cuda:0"
    with closing(make_world(spec, physics=collection_backend, num_envs=2, device=device, seed=391)) as world:
        # The robot is not used to teleport or drive the drawer. This task is
        # driven only by the canonical joint state, regardless of the policy.
        robot = EmbodimentHandle(arm.name, Embodiment(arm.name, arm.asset, {}, {}, {}), world, arm.base_pose)
        initial, target = _Fraction(.12), _Fraction(.70)
        task = OpenArticulatedJointTask(world, robot, "drawer", "slide", "pull", initial=initial, target=target,
                                       open_direction=-1, tol=.04, success_hold=2)
        with make_env(world, [task], render_mode=None) as env:
            _, obs, _ = env.reset()
            slices = world.state_space["drawer"][f.JOINT_POS].metadata["joint_slices"]
            col, other = (slices[name][0] for name in ("slide", "second_slide"))

            def current_q():
                return host(world.state()["drawer"][f.JOINT_POS]).copy()

            def verify_initial(fraction, phase, rows):
                draw = world.sampler.draw(initial, "task.initial", phase=phase)
                np.testing.assert_allclose(fraction, draw[rows], atol=1e-7)
                np.testing.assert_allclose(current_q()[rows, col], .1 - .4 * fraction, atol=5e-7)

            built = host(obs["params"]["initial"]).copy()
            goals = host(obs["params"]["target"]).copy()
            verify_initial(built, "build", slice(None))
            np.testing.assert_allclose(host(obs["open_fraction"]), built, atol=5e-7)
            np.testing.assert_allclose(host(obs["handle_pose"])[:, :3], np.column_stack((
                1.13 + current_q()[:, col], np.zeros(2), np.full(2, .06))), atol=5e-7)

            q = current_q()
            # One row clears its tolerance, the other does not. The drawer
            # opens towards lower q; the second DOF must never follow it.
            requested = goals + np.array([-.03, -.06])
            q[:, col] = .1 - .4 * requested
            q[:, other] = [-.09, .17]
            world.write_state({"drawer": {f.JOINT_POS: q}})
            obs, reward, terminated, _, info = env.step(None)
            np.testing.assert_allclose(host(reward), requested, atol=5e-6)
            np.testing.assert_allclose(host(obs["open_fraction"]), host(reward), atol=5e-7)
            np.testing.assert_array_equal(host(info["success"]), [False, False])
            np.testing.assert_array_equal(host(terminated), [False, False])
            np.testing.assert_array_equal(host(task.get_info()["success"]), [False, False])

            before = current_q()
            _, obs, info = env.reset(mask=np.array([False, True]), seed=912)
            sampled = host(obs["params"]["initial"])
            verify_initial(sampled, "reset", slice(1, 2))
            assert not np.array_equal(sampled, built[1:])
            np.testing.assert_array_equal(current_q()[0], before[0])
            np.testing.assert_allclose(current_q()[1, other], .06, atol=5e-7)
            after = task.get_observation()["params"]
            np.testing.assert_array_equal(host(after["initial"])[:1], built[:1])
            np.testing.assert_array_equal(host(after["target"])[:1], goals[:1])
            expected_goal = world.sampler.draw(target, "task.target", phase="reset")[1:]
            np.testing.assert_allclose(host(after["target"])[1:], expected_goal, atol=1e-7)
            np.testing.assert_array_equal(host(info["success"]), [False, False])

            _, reward, terminated, _, info = env.step(None)
            np.testing.assert_allclose(host(reward), [requested[0], sampled[0]], atol=5e-6)
            np.testing.assert_array_equal(host(info["success"]), [True, False])
            np.testing.assert_array_equal(host(terminated), [True, False])
            record_property("build_fraction", built.tolist())
            record_property("masked_reset_fraction", sampled.tolist())
            record_property("unselected_joint_state", before[0].tolist())
            record_property("final_progress", host(reward).tolist())
