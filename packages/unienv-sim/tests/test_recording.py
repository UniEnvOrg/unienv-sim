from dataclasses import replace
import json

import numpy as np
import pytest
from unienv_interface.world import WorldNode

from unienv_sim import Asset, AssetIR, CameraSpec, Intrinsics, NativeNode, NodeVariants, Pose, RobotSpec, SceneSpec, make_env, make_world
from unienv_sim.assets.ir import Actuator, Box, Inertial, Joint, JointLimits, Link, VisualGeom
from unienv_sim.nodes import ActuatorTargetNode, JointStateNode, RecordingNode, TaskNode, TaskSignals
from unienv_sim.recording import Episode, EpisodeRenderer, StateReplay, action_replay, export_lerobot, replay_gate


class Reach(TaskNode):
    def evaluate(self, state):
        success = state["arm"]["joint_pos"][:, 1] > .25
        return TaskSignals(success.astype(float), np.zeros_like(success), success, {"event": "task"})


def scene():
    visual = (VisualGeom("bar", Box((.25, .05, .05))),)
    mass = Inertial(.2, inertia=(.01, .01, .01, 0., 0., 0.))
    ir = AssetIR("arm", "base", (Link("base", mass, visual), Link("upper", mass, visual), Link("tip", mass, visual)),
                 (Joint("shoulder", "revolute", "base", "upper", limits=JointLimits(-1., 1.)),
                  Joint("elbow", "revolute", "upper", "tip", origin=Pose((.25, 0, 0)),
                        default_position=.15, limits=JointLimits(-1., 1.))),
                 actuators=(Actuator("elbow-drive", "elbow", "position", kp=20., kd=1.),
                            Actuator("shoulder-drive", "shoulder", "position", kp=20., kd=1.)))
    return SceneSpec(.02, robots=[RobotSpec("arm", Asset(ir))], cameras=[
        CameraSpec("front", (32, 24), Intrinsics(15, 15, 16, 12), runtime_control=True, outputs={"rgb": None})])


def task_env(spec, *, num_envs=1, physics="reference", record=None, video=()):
    world = make_world(spec, physics=physics, num_envs=num_envs, seed=4)
    nodes = [ActuatorTargetNode(world, "action", "arm"), JointStateNode(world, "joints", "arm"), Reach(world, "reach")]
    if record is not None:
        recorder = RecordingNode(world, directory=record, observations=True, video=video, task="reach")
        nodes.append(recorder)
    return make_env(world, nodes), recorder if record is not None else None


@pytest.fixture
def demo(tmp_path):
    pytest.importorskip("h5py")
    env, recorder = task_env(scene(), record=tmp_path)
    try:
        env.reset()
        env.world.render_pipeline.set_camera_pose("front", Pose((.45, 0, 0)))
        env.step(np.array([[.5, 0.]]))
    finally:
        env.close()
    with Episode(recorder.episodes[0]) as episode:
        yield episode


def test_episode_contract_and_masked_resets(tmp_path):
    pytest.importorskip("h5py")
    spec = scene()
    assert spec.to_dict()["schema_version"] == 1
    with pytest.raises(ValueError, match="Unsupported SceneSpec"):
        SceneSpec.from_dict({**spec.to_dict(), "schema_version": 99})
    env, recorder = task_env(spec, num_envs=2, record=tmp_path)
    try:
        env.reset()
        env.step(np.zeros((2, 2)))
        env.reset(mask=[True, False], seed=17)
        env.step(np.array([[.5, 0.], [.6, 0.]]))
    finally:
        env.close()
    assert len(recorder.episodes) == 3
    rows = []
    for path in recorder.episodes:
        with Episode(path) as episode:
            assert episode.metadata["scene"]["schema_version"] == 1
            assert episode.metadata["assets"]["physics"]["arm"]["content_hash"]
            assert episode.metadata["seed"]["stream_key"] >= 0
            assert episode.metadata["build_report"]["native_elements"] == {}
            assert episode.scene().metadata["native_options"] == episode.metadata["build_report"]["native_options"]
            assert episode.frame(0)["info"]["reach"]["event"] == "task"
            assert "joint_position" in episode.frame(0)["observation"]
            assert "video" not in episode.frame(0)
            rows.append((episode.metadata["env_index"], len(episode), episode.metadata["outcome"]["reason"]))
    assert sorted(rows) == [(0, 1, "reset"), (0, 1, "terminated"), (1, 2, "terminated")]


def test_state_preflight_and_render_only(demo):
    env, _ = task_env(demo.scene(), num_envs=2)
    try:
        replay = StateReplay(env.world, demo, env_index=1)
        replay.seek(0)
        np.testing.assert_allclose(env.world.state()["arm"]["joint_pos"], [[0, .15], [0, .5]])
        assert env.world.render_pipeline.camera_pose("front")[1, 0] == pytest.approx(.45)
        other = make_env(make_world(SceneSpec(.02), physics="reference"), [])
        try:
            with pytest.raises(ValueError, match="Incompatible replay state.*arm"):
                StateReplay(other.world, demo)
        finally:
            other.close()
    finally:
        env.close()
    with EpisodeRenderer(demo, "reference-camera", outputs={"front": {"rgb": None, "seg_link": None}}) as renderer:
        assert renderer.seek(None)["front"]["rgb"].shape == (1, 24, 32, 3)
        assert renderer.seek(0)["front"]["seg_link"].dtype == np.int32
        assert renderer.world.render_pipeline.camera_pose("front")[0, 0] == pytest.approx(.45)
        with pytest.raises(RuntimeError, match="no physics"):
            renderer.world.step()


def test_action_replay_and_noop_negative_control(demo):
    def create(episode):
        return task_env(episode.scene())[0]

    env = create(demo)
    try:
        assert action_replay(env, demo).success
    finally:
        env.close()
    result = replay_gate(create, [demo], noop_action=lambda env: np.zeros(env.action_space.shape))
    assert result.passed and result.success_rate == 1 and result.noop_success_rate == 0 and result.repeated_agreement
    assert not replay_gate(create, [demo], noop_action=lambda env: np.array([[.6, 0.]])).passed


def test_lerobot_and_optional_video(tmp_path, demo):
    pytest.importorskip("pyarrow")
    pytest.importorskip("av")
    writer = export_lerobot([demo], tmp_path / "lr", videos=False)
    assert writer.num_frames == writer.num_episodes == 1
    assert json.loads((tmp_path / "lr/meta/unienv_episodes.json").read_text())[0]["outcome"]["success"]
    env, recorder = task_env(scene(), record=tmp_path / "capture", video=("front",))
    try:
        env.reset()
        env.step(np.array([[.5, 0.]]))
    finally:
        env.close()
    assert list((recorder.episodes[0] / "video").rglob("*.mp4"))
    with Episode(recorder.episodes[0]) as episode:
        assert episode.frame(0)["video"]["front"].shape == (24, 32, 3)


def test_viewer_episode_scrubber(demo):
    pytest.importorskip("viser", minversion="1.1")
    from unienv_sim.viz import Viewer

    with Viewer.from_episode(demo, port=0, cameras=()) as viewer:
        assert viewer._scrubber.value == -1
        viewer.seek_episode(0)
        assert viewer._scrubber.value == 0
        assert viewer._links[0].handles[0][0].visible


class NativeLook(WorldNode):
    backends = {"reference"}

    def __init__(self, world, name):
        self.world, self.name = world, name
        world.scene.add_camera(CameraSpec("native-cam", (16, 16), Intrinsics(8, 8, 8, 8)), owner=self)


def test_lazy_nodes_and_portability():
    calls = []

    def forbidden(world, name):
        calls.append(name)
        raise AssertionError("an incompatible constructor ran")

    world = make_world(SceneSpec(.02), physics="reference")
    env = make_env(world, [NodeVariants(name="look", reference=NativeLook, blender=forbidden),
                           NativeNode(forbidden, "skipped", backends="blender", required=False)])
    try:
        assert not calls and world.scene.owners["native-cam"] == "look"
        report = world.build_report()["native_nodes"]
        assert not report["portable"]
        assert [row["status"] for row in report["nodes"]] == ["applied", "skipped"]
    finally:
        env.close()


def test_nonmatching_eager_mutation_cannot_leak_into_frozen_scene():
    class Eager(NativeLook):
        backends = {"blender"}
        required = False

    world = make_world(SceneSpec(.02), physics="reference")
    with pytest.raises(ValueError, match="already contributed"):
        make_env(world, [Eager(world, "look")])
    assert not world.scene_frozen


def test_l1_state_replay_on_different_backend(demo):
    pytest.importorskip("mujoco")
    target = make_env(make_world(replace(demo.scene(), cameras=()), physics="mujoco"), [])
    try:
        StateReplay(target.world, demo, restore_render=False).seek(0)
        recorded = demo.frame(0)["state"]["physics"]["arm"]
        for key in ("joint_pos", "joint_vel", "actuator_target_pos"):
            np.testing.assert_allclose(target.world.state()["arm"][key][0], recorded[key], atol=1e-6)
    finally:
        target.close()


def test_invalid_render_packet_does_not_write_physics(demo):
    env, _ = task_env(demo.scene())
    try:
        before = env.world.state()["arm"]["joint_pos"].copy()
        snapshot = {"physics": {"arm": {"joint_pos": np.array([[.1, .4]])}},
                    "render": {"cameras": {"front": np.full((1, 7), np.nan)}}}
        with pytest.raises(ValueError, match="finite"):
            env.world.write_record_state(snapshot)
        np.testing.assert_array_equal(before, env.world.state()["arm"]["joint_pos"])
    finally:
        env.close()


def test_sparse_recording_matches_dense_rows_across_masked_reset(tmp_path, monkeypatch):
    pytest.importorskip("h5py")
    selected = np.array([False, True, True, False])

    def run(name, mask):
        env, recorder = task_env(scene(), num_envs=4, record=tmp_path / name)
        recorder.mask = mask
        observed_masks = []
        w = env.world._composed_world
        original = w.record_state

        def record_state(mask=None, **kwargs):
            observed_masks.append(None if mask is None else np.array(mask))
            return original(mask=mask, **kwargs)

        monkeypatch.setattr(w, "record_state", record_state)
        try:
            env.reset()
            rng = np.random.default_rng(0)
            for i in range(5):
                if i == 3:
                    env.reset(mask=np.array([True, False, True, False]), seed=9)
                observed_masks.clear()
                env.step(rng.uniform(-.1, .1, (4, 2)))
                assert len(observed_masks) == 1
                if mask is None:
                    assert observed_masks[0] is None
                else:
                    np.testing.assert_array_equal(observed_masks[0], mask)
        finally:
            env.close()
        episodes = {}
        for path in recorder.episodes:
            with Episode(path) as episode:
                outcome = episode.metadata["outcome"]
                episodes.setdefault(episode.metadata["env_index"], []).append(
                    (outcome, episode.initial, [episode.frame(i) for i in range(len(episode))]))
        return episodes

    def compare(a, b):
        if isinstance(a, dict):
            assert a.keys() == b.keys()
            for key in a:
                compare(a[key], b[key])
        elif isinstance(a, (tuple, list)):
            for x, y in zip(a, b, strict=True):
                compare(x, y)
        else:
            np.testing.assert_equal(a, b)

    dense, sparse = run("dense", None), run("sparse", selected)
    assert set(sparse) == {1, 2}
    for i in sparse:
        compare(sparse[i], dense[i])
