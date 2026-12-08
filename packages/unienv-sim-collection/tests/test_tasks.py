"""B7 contract: narrow state, reset-local parameters and a consecutive success hold."""
from contextlib import closing

import numpy as np
import pytest

from unienv_sim import Pose, make_env, make_world
from unienv_sim.conformance.scenes import arm_scene, host
from unienv_sim.scene import Choice, PhysicsSpec, Uniform
from unienv_sim.state import fields as f
from unienv_sim_collection.state import Leaf, PrivilegedStateNode, merge_leaves
from unienv_sim_collection.tasks import Task, TaskSignals
from unienv_sim_collection.tasks.predicates import dist, within


class HoldTask(Task):
    params = {"goal": Uniform(Pose((-.1, 0., .5)), Pose((.1, 0., .5))), "hole": Choice(tuple(range(128)))}

    def leaves(self):
        return {"root": Leaf("arm", f.ROOT_POSE)}

    def evaluate(self, state):
        position = state["root"][:, :3]
        distance = dist(self.backend, position, self.parameters["goal"][:, :3])
        return TaskSignals(-distance, self.backend.zeros_like(distance, dtype=self.backend.bool),
                           within(self.backend, position, self.parameters["goal"][:, :3], .2))


@pytest.mark.b7
def test_task_and_narrow_observation(collection_backend, record_property):
    spec = arm_scene()
    spec.physics = PhysicsSpec(gravity=(0., 0., 0.))
    device = None if collection_backend == "mujoco" else "cuda:0"
    world = make_world(spec, physics=collection_backend, num_envs=2, device=device, seed=553)
    with closing(world):
        task = HoldTask(world, success_hold=2, max_episode_steps=3)
        leaves = merge_leaves(task.leaves(), {"last_joint": Leaf("arm", f.JOINT_POS, ("elbow",)),
                                            "bodies": Leaf("arm", f.BODY_POSE, ("lower", "base")),
                                            "drives": Leaf("arm", f.ACTUATOR_TARGET_POS, ("raise",))}, task.leaves())
        with pytest.raises(ValueError, match="Conflicting privileged leaf 'root'"):
            merge_leaves(leaves, {"root": Leaf("arm", f.ROOT_TWIST)})
        priv = PrivilegedStateNode(world, leaves=leaves)
        env = make_env(world, [priv, task], render_mode=None, direct_return=False)
        with env:
            _, observation, info = env.reset()
            before = {key: host(value).copy() for key, value in observation["task"]["params"].items()}
            assert np.array_equal(host(info["success"]), [False, False])
            np.testing.assert_array_equal(host(observation["task"]["goal"]), before["goal"])
            np.testing.assert_array_equal(before["goal"][:, 3:], [[1., 0., 0., 0.]] * 2)
            state = world.state()
            narrow = observation["priv"]
            np.testing.assert_array_equal(host(narrow["root"]), host(state["arm"][f.ROOT_POSE]))
            md = world.state_space["arm"][f.JOINT_POS].metadata
            q, n, _, _ = md["joint_slices"]["elbow"]
            np.testing.assert_array_equal(host(narrow["last_joint"]), host(state["arm"][f.JOINT_POS])[:, q:q+n])
            body_ids = [world.index["arm"].body_names.index(name) for name in ("lower", "base")]
            np.testing.assert_array_equal(host(narrow["bodies"]), host(world.body_poses("arm", state))[:, body_ids])
            md = world.state_space["arm"][f.ACTUATOR_TARGET_POS].metadata
            index = md["actuator_names"].index("raise")
            np.testing.assert_array_equal(host(narrow["drives"]), host(state["arm"][f.ACTUATOR_TARGET_POS])[:, index:index+1])

            _, _, ended, _, info = env.step(None)
            np.testing.assert_array_equal(host(ended), [False, False])
            # Multiple signal reads are not steps.
            for _ in range(3):
                np.testing.assert_array_equal(host(task.get_info()["success"]), [False, False])
            mask = env.backend.asarray([True, False], dtype=env.backend.bool, device=env.device)
            _, obs, info = env.reset(mask=mask)
            np.testing.assert_array_equal(host(info["success"]), [False, False])
            for key in before:
                after = host(task.get_observation()["params"][key])
                np.testing.assert_array_equal(after[1:], before[key][1:])
                np.testing.assert_array_equal(host(obs["task"]["params"][key]), after[:1])
                assert not np.array_equal(after[0], before[key][0])
            _, _, ended, truncated, info = env.step(None)
            np.testing.assert_array_equal(host(info["success"]), [False, True])
            np.testing.assert_array_equal(host(ended), [False, True])
            np.testing.assert_array_equal(host(truncated), [False, False])
            _, _, ended, truncated, info = env.step(None)
            np.testing.assert_array_equal(host(info["success"]), [True, True])
            np.testing.assert_array_equal(host(ended), [True, True])
            np.testing.assert_array_equal(host(truncated), [False, True])
            record_property("masked_hold_success", host(info["success"]).tolist())
