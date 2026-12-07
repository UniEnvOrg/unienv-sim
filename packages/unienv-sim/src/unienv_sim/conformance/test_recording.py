"""Task-backed replay and native-node portability fixtures for report consumers."""
from dataclasses import asdict

import numpy as np
import pytest
from unienv_interface.world import WorldNode

from .. import NativeNode, RobotSpec, SceneSpec, make_env, make_world
from ..nodes import ActuatorTargetNode, RecordingNode, TaskNode, TaskSignals
from ..recording import Episode, StateReplay, replay_gate
from .scenes import asset


class _Reach(TaskNode):
    def evaluate(self, state):
        position = state["arm"]["joint_pos"][:, 1]
        success = position > .29
        return TaskSignals(position, success & False, success)


def test_record_and_replay_task(sim_backend, create_world, physics, tmp_path, record_property):
    pytest.importorskip("h5py")
    scene = SceneSpec(.02, robots=[RobotSpec("arm", asset("arm.xml"))])

    def compose(world, extra=()):
        return make_env(world, [ActuatorTargetNode(world, "targets", "arm"), _Reach(world, "reach"), *extra])

    world = create_world(scene, seed=42)
    recorder = RecordingNode(world, directory=tmp_path, task="recording/reach")
    env = compose(world, (recorder,))
    try:
        env.reset()
        action = world.backend.asarray([[.55, 0.]], dtype=env.action_space.dtype, device=world.device)
        for _ in range(45):
            result = env.step(action)
            if bool(world.backend.to_numpy(result[2])[0]):
                break
        assert bool(world.backend.to_numpy(result[-1]["success"])[0])
        record_property("task_portability", {"task": "recording/reach", "portable": True, "nodes": []})
    finally:
        env.close()
    with Episode(recorder.episodes[0]) as episode:
        def create(ep):
            return compose(make_world(ep.scene(), physics=sim_backend, seed=42))

        target = create(episode)
        try:
            StateReplay(target.world, episode).seek(len(episode) - 1)
            np.testing.assert_allclose(target.world.backend.to_numpy(target.world.state()["arm"]["joint_pos"])[0],
                                       episode.frame(len(episode) - 1)["state"]["physics"]["arm"]["joint_pos"], atol=1e-6)
        finally:
            target.close()

        def hold(env):
            # In this fixture the first actuator controls canonical joint 1.
            return env.world.state()["arm"]["joint_pos"][:, [1, 0]]

        result = replay_gate(create, [episode], noop_action=hold, atol=2e-5, rtol=2e-4)
        record_property("replay_gate", asdict(result))
        assert result.passed, result


def test_native_node_task_is_marked_nonportable(sim_backend, create_world, physics, record_property):
    class RequiresNative(WorldNode):
        backends = {sim_backend}

        def __init__(self, world, name):
            self.world, self.name = world, name

    world = create_world(SceneSpec(.02, robots=[RobotSpec("arm", asset("arm.xml"))]))
    env = make_env(world, [NativeNode(RequiresNative, "native-fixture")])
    try:
        status = world.build_report()["native_nodes"]
        assert not status["portable"] and status["nodes"][0]["status"] == "applied"
        record_property("task_portability", {"task": "recording/native-fixture", **status})
    finally:
        env.close()
