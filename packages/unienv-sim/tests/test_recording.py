import json
from dataclasses import replace
from types import SimpleNamespace

import numpy as np
import pytest
from unienv_interface.world import WorldNode
from unienv_sim import (
    Asset,
    AssetIR,
    CameraSpec,
    DomeLight,
    Intrinsics,
    Lighting,
    NativeNode,
    NodeVariants,
    ObjectSlot,
    ObjectSpec,
    Pose,
    RobotSpec,
    SceneSpec,
    Uniform,
    UnsupportedError,
    make_env,
    make_world,
)
from unienv_sim.assets.ir import (
    Actuator,
    Box,
    Inertial,
    Joint,
    JointLimits,
    Link,
    VisualGeom,
)
from unienv_sim.nodes import (
    ActuatorTargetNode,
    JointStateNode,
    RecordingNode,
    TaskNode,
    TaskSignals,
)
from unienv_sim.recording import (
    Episode,
    EpisodeRef,
    EpisodeRenderer,
    StateReplay,
    action_replay,
    export_episode,
    export_lerobot,
    replay_gate,
)


def test_observation_schema_filters_device_leaves_before_host_conversion(tmp_path):
    torch = pytest.importorskip("torch")
    from unienv_interface.backends.numpy import NumpyComputeBackend
    from unienv_interface.backends.pytorch import PyTorchComputeBackend as PT
    from unienv_interface.space import BoxSpace, DictSpace

    device = torch.device("cpu")
    points = BoxSpace(PT, -10, 10, dtype=PT.float32, device=device, shape=(2, 12, 3))
    pixels = BoxSpace(PT, 0, 255, dtype=PT.uint8, device=device, shape=(2, 16, 16, 3), metadata={"kind": "image"})
    tracking = DictSpace(PT, {"points": points, "pixels": pixels}, device=device)
    env = SimpleNamespace(observation_space=DictSpace(PT, {"tracker": tracking, "spare": points}, device=device))
    node = RecordingNode(None, directory=tmp_path, observations=("tracker",))
    schema = node._observation_schema(env)
    assert schema.backend is NumpyComputeBackend and set(schema.keys()) == {"tracker"}
    assert set(schema["tracker"].keys()) == {"points"}
    assert schema["tracker"]["points"].shape == (12, 3)
    assert schema["tracker"]["points"].dtype == NumpyComputeBackend.float32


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
    from unienv_sim.world.light_texture import generated_texture

    spec = scene()
    texture = generated_texture(np.ones((4, 8, 3), dtype=np.float32), exr=False)
    spec.lighting = Lighting(dome=DomeLight(texture=texture), lights=())
    env, recorder = task_env(spec, record=tmp_path)
    try:
        env.reset()
        env.world.render_pipeline.set_camera_pose("front", Pose((.45, 0, 0)))
        env.step(np.array([[.5, 0.]]))
    finally:
        env.close()
    with Episode(recorder.episodes[0]) as episode:
        yield episode


def test_episode_camera_optics(tmp_path, monkeypatch):
    pytest.importorskip("h5py")
    from unienv_sim import CameraOptics
    from unienv_sim._reference import spec

    # Exercise the ordinary on-disk recording and playback paths on CPU.
    for name in ("BACKEND", "CAMERA"):
        backend = getattr(spec, name)
        caps = replace(backend.render.capabilities, camera_optics={"exposure", "focus"})
        monkeypatch.setattr(spec, name, replace(backend, render=replace(backend.render, capabilities=caps)))
    authored, edited = CameraOptics(0.), CameraOptics(-1., 2.8, .3)
    source = scene()
    source.cameras[0].optics = authored
    env, recorder = task_env(source, record=tmp_path)
    try:
        env.reset()
        env.world.render_pipeline.set_camera_optics("front", exposure_ev100=-1., f_stop=2.8, focus_distance=.3)
        env.step(np.array([[.5, 0.]]))
    finally:
        env.close()
    with Episode(recorder.episodes[0]) as episode:
        with EpisodeRenderer(episode, "reference-camera", batch=[episode, episode]) as renderer:
            renderer.seek(0)
            assert renderer.world.render_pipeline.camera_optics("front") == edited
            renderer.seek(None)
            assert renderer.world.render_pipeline.camera_optics("front") == authored
        with EpisodeRenderer(episode, "reference-camera", outputs={"front": {"depth": None}}) as renderer:
            renderer.seek(0)  # Unrequested RGB controls don't gate unrelated outputs.


def test_historical_episode_preserves_retired_physics_selectors(demo):
    policy = {"isaaclab": {"joint.velocity_limit": ["reject"]}}
    demo.metadata["scene"]["fallback_policy"] = policy
    assert demo.scene().to_dict()["fallback_policy"] == policy


def test_recorded_step_info_matches_per_lane_encoder(tmp_path):
    pytest.importorskip("h5py")
    from unienv_sim.recording.episode import json_text, row_info

    mask = np.array([True, False, True, True])
    success = np.array([True, True, False, True])
    infos = [
        {"control_step_elapsed_time": .02, "success": success},
        {"success": ~success, "control_step_elapsed_time": np.inf},
        {"control_step_elapsed_time": .02, "success": np.zeros(4, bool)},
        {"control_step_elapsed_time": .02, "success": success, "task": {"cost": np.arange(4), "x": np.nan}},
        {"control_step_elapsed_time": .02, "success": success.astype(int)},
        {"control_step_elapsed_time": .02},
    ]
    world = make_world(scene(), physics="reference", num_envs=4, seed=4)
    recorder = RecordingNode(world, directory=tmp_path, mask=mask)
    with make_env(world, [ActuatorTargetNode(world, "action", "arm"), recorder]) as env:
        env.reset()
        done = np.zeros(4, bool)
        for info in infos:
            recorder.after_step(np.zeros((4, 2)), ({}, np.zeros(4), done, done, info))

    assert len(recorder.episodes) == mask.sum()
    for i, ref in zip(np.flatnonzero(mask), recorder.episodes):
        with Episode(ref) as episode:
            for j, info in enumerate(infos):
                event = row_info(info, i, len(mask))
                frame = episode.buffer[j]
                assert frame["info"] == json_text(event)
                assert frame["success"] == bool(event.get("success", False))


def test_episode_contract_and_masked_resets(tmp_path):
    pytest.importorskip("h5py")
    spec = scene()
    assert spec.to_dict()["schema_version"] == 2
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
            assert episode.metadata["scene"]["schema_version"] == 2
            assert episode.metadata["assets"]["physics"]["arm"]["content_hash"]
            assert episode.metadata["seed"]["stream_key"] >= 0
            assert episode.metadata["build_report"]["native_elements"] == {}
            assert episode.scene().metadata["native_options"] == episode.metadata["build_report"]["native_options"]
            assert episode.frame(0)["info"]["reach"]["event"] == "task"
            assert "joint_position" in episode.frame(0)["observation"]
            assert "video" not in episode.frame(0)
            rows.append((episode.metadata["env_index"], len(episode), episode.metadata["outcome"]["reason"]))
    assert sorted(rows) == [(0, 1, "reset"), (0, 1, "terminated"), (1, 2, "terminated")]


def test_episode_ref_and_legacy_export(tmp_path):
    pytest.importorskip("h5py")
    env, recorder = task_env(scene(), num_envs=2, record=tmp_path)
    try:
        env.reset()
        env.step(np.zeros((2, 2)))
    finally:
        env.close()
    ref = recorder.episodes[1]
    assert isinstance(ref, EpisodeRef) and ref.id == 1
    with pytest.raises(IndexError, match="not published"):
        Episode(ref.dataset, 2)
    legacy = tmp_path / "legacy"
    export_episode(ref, legacy)
    with Episode(ref.dataset, ref.id) as source, Episode(legacy) as copy:
        assert source.metadata == copy.metadata and len(source) == len(copy) == 1
        np.testing.assert_equal(source.frame(0), copy.frame(0))
        np.testing.assert_equal(source.initial, copy.initial)
    target, _ = task_env(scene())
    try:
        with StateReplay(target.world, ref) as replay:
            replay.seek(None)
            replay.seek(0)
    finally:
        target.close()


def test_recorded_asset_licences_and_lerobot_card(tmp_path, monkeypatch):
    pytest.importorskip("h5py")
    pytest.importorskip("pyarrow")
    pytest.importorskip("av")
    library = pytest.importorskip("unienv_sim_assets")
    from importlib import metadata

    from unienv_sim_assets.resolver import resolve_source

    # Discover the worktree plugin without requiring an editable install.
    entry = metadata.EntryPoint("local", f"{resolve_source.__module__}:resolve_source", "unienv_sim.asset_resolvers")
    installed = metadata.entry_points
    monkeypatch.setattr(metadata, "entry_points", lambda *, group: (entry,) if group == entry.group else installed(group=group))
    monkeypatch.setenv("UNIENV_SIM_ASSETS_LOCAL", str(tmp_path / "library"))

    spec = scene()
    arm = spec.robots[0].asset
    credits = {"text": "Model by the fixture authors", "notices": ["NOTICE"]}
    part_id = "robots/parts/arms/test_arm"
    assembled_id = "robots/assembled/test_assembly"
    prop_id = "objects/fixtures/test_prop"
    path_id = "objects/fixtures/path_only"

    def package(id_, manifest, licenses, attribution=None):
        path = tmp_path / "library" / id_
        path.mkdir(parents=True)
        if "sources" in manifest:
            (path / "model.json").write_text(json.dumps(arm.ir.to_dict()), encoding="utf-8")
        (path / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
        raw = {"id": id_, "version": "1.2.3", "licenses": licenses}
        if attribution:
            raw["attribution"] = attribution
        (path / "package.json").write_text(json.dumps(raw), encoding="utf-8")
        return path

    refs = {id_: f"local://{id_}@1.2.3" for id_ in (part_id, assembled_id, prop_id, path_id)}
    part = package(part_id, {"sources": {"*": "model.json"}, "interface": {
        "role": "arm", "frames": {"flange": {"link": "tip", "pose": [0, 0, 0, 1, 0, 0, 0]}}}},
        {"model.json": "LicenseRef-Tianji-Marvin", "manifest.json": "Unspecified"}, credits)
    assembled = package(assembled_id, {"composition": "recipe.json"}, {"recipe.json": "Apache-2.0"}, credits)
    (assembled / "recipe.json").write_text(json.dumps({"root": "arm", "parts": {"arm": refs[part_id]}, "mounts": []}),
                                         encoding="utf-8")
    package(prop_id, {"sources": {"*": "model.json"}, "package": {
        "licenses": {"model.json": "MIT"}}}, {"model.json": "MIT"})
    path = package(path_id, {"sources": {"*": "model.json"}}, {"model.json": "CC-BY-NC-4.0"}, credits)
    # Authored local metadata is supported before stage (and thus
    # without any staged JSON).
    (path / "package.json").rename(path / "old-package.json")
    (path / "package.toml").write_text(f'''id = "{path_id}"
version = "1.2.3"
kind = "fixture"
[licenses]
"model.json" = "CC-BY-NC-4.0"
[attribution]
text = "{credits["text"]}"
notices = ["NOTICE"]
''', encoding="utf-8")
    assert library.resolve(refs[path_id]).tier == "nc"
    robot = Asset.load(refs[assembled_id])
    prop = Asset.load(refs[prop_id])
    assert "digest" not in robot.to_dict()["package"]
    spec = replace(spec, robots=[replace(spec.robots[0], asset=robot)], objects=[
        ObjectSpec("prop", prop, fixed=True), ObjectSpec("path", path, fixed=True)])
    env, recorder = task_env(spec, record=tmp_path / "recording")
    try:
        env.reset()
        env.step(np.array([[.5, 0.]]))
    finally:
        env.close()

    with Episode(recorder.episodes[0]) as episode:
        rows = episode.metadata["build_report"]["assets_provenance"]
        row = rows["reference:physics"]["arm"]
        assert rows["reference:physics"]["prop"]["licenses"] == ["MIT"]
        path_row = rows["reference:physics"]["path"]
        assert path_row == {"ref": None, "id": None, "version": None, "digest": None,
                            "tier": "nc", "licenses": ["CC-BY-NC-4.0"], "attribution": credits}
        assert row["licenses"] == ["Apache-2.0"] and row["ref"] == refs[assembled_id]
        part_row = row["parts"]["arm"]
        assert part_row == {"ref": refs[part_id], "id": part_id, "version": "1.2.3", "tier": "local",
                            "digest": library.resolve(refs[part_id]).digest,
                            "licenses": ["LicenseRef-Tianji-Marvin", "Unspecified"], "attribution": credits}
        assert "digest" not in episode.metadata["scene"]["robots"]["_tuple"][0]["asset"]["package"]
        # An edited local source changes the reported digest, not the replay identity.
        (part / "extra.txt").write_text("edited", encoding="utf-8")
        assert library.resolve(refs[part_id]).digest != part_row["digest"]
        assert episode.scene().robots[0].asset.ir.content_hash() == robot.ir.content_hash()
        output = tmp_path / "lerobot"
        export_lerobot([episode], output, videos=False)

        # The pre-v5 episode has only the saved scene declarations. Exercise
        # traversal of a slot choice and a composition part without live I/O.
        report = episode.metadata["build_report"]
        report.pop("assets_provenance")
        document = episode.metadata["scene"]
        arm_doc = document["robots"]["_tuple"].pop()
        arm_doc["asset"]["composition"]["parts"]["arm"]["package"]["licenses"] = ["LicenseRef-Tianji-Marvin"]
        document["slots"] = [{"name": "legacy", "choices": {"_tuple": [arm_doc]}}]

        def no_resolve(*args, **kwargs):
            pytest.fail("LeRobot export must not reload recorded assets")

        monkeypatch.setattr(Asset, "load", no_resolve)
        legacy = tmp_path / "legacy-lerobot"
        export_lerobot([episode], legacy, videos=False)
    legacy_info = json.loads((legacy / "meta" / "info.json").read_text())
    assert legacy_info["non_commercial"] is True
    assert legacy_info["licenses"] == ["LicenseRef-Tianji-Marvin", "MIT"] and legacy_info["attribution"] == [credits]
    assert "non_commercial: true" in (legacy / "README.md").read_text()
    info = json.loads((output / "meta" / "info.json").read_text())
    assert info["non_commercial"] is True  # The NC part was classified local-only overall.
    assert info["licenses"] == ["Apache-2.0", "CC-BY-NC-4.0", "LicenseRef-Tianji-Marvin", "MIT", "Unspecified"]
    assert info["attribution"] == [credits]
    card = (output / "README.md").read_text()
    assert all(f"{key}: {json.dumps(info[key])}" in card for key in ("licenses", "attribution", "non_commercial"))


@pytest.mark.parametrize("policy, expected", [
    ("discontinuous", [0, 2, 3]), ("always", [0, 1, 2, 3, 4]), ("never", []),
])
def test_episode_render_history(demo, monkeypatch, policy, expected):
    with EpisodeRenderer(demo, "reference-camera", outputs={"front": {"rgb": None}},
                         reset_history=policy, local=True) as replay:
        calls = []
        renderer = replay.world.render_pipeline.renderers["reference-camera"]
        monkeypatch.setattr(renderer, "reset_render_history", lambda: calls.append(step))
        for step, index in enumerate((None, 0, 0, None, 0)):
            replay.seek(index)
        assert calls == expected


def test_episode_render_history_invalid(demo):
    with pytest.raises(ValueError, match="reset_history"):
        EpisodeRenderer(demo, "reference-camera", reset_history="invalid")


def test_state_preflight_and_render_only(demo, monkeypatch):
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
    with EpisodeRenderer(demo.ref, "reference-camera", outputs={"front": {"rgb": None, "seg_link": None}}) as renderer:
        assert renderer.seek(None)["front"]["rgb"].shape == (1, 24, 32, 3)
        assert renderer.seek(0)["front"]["seg_link"].dtype == np.int32
        assert renderer.world.render_pipeline.camera_pose("front")[0, 0] == pytest.approx(.45)
        with pytest.raises(RuntimeError, match="no physics"):
            renderer.world.step()

    pytest.importorskip("mujoco")
    from unienv_sim.world.graphics import GraphicsUnavailable

    try:
        gl = EpisodeRenderer(demo, "mujoco.gl")
    except GraphicsUnavailable as exc:
        pytest.skip(str(exc))
    with gl:
        assert gl.seek(None)["front"]["rgb"].shape == (1, 24, 32, 3)
        assert gl.seek(0)["front"]["rgb"].dtype == np.uint8
        np.testing.assert_allclose(gl.world.render_pipeline.camera_pose("front")[0, 0], .45)
        with pytest.raises(UnsupportedError, match="runtime_control=True"):
            gl.world.render_pipeline.set_dome(rotation=0.)  # snapshot no-op does not enable manual writes

    def mismatched(source, index):
        packet = source.initial if index is None else source.frame(index)["state"]
        if index == 0:
            packet["render"]["options"]["0"]["dome"]["rotation"] = .5
        return packet

    with pytest.raises(UnsupportedError, match="dome rotation") as changed:
        EpisodeRenderer(demo, "mujoco.gl", frame_packet=mismatched)
    assert changed.value.items[0].rule_id == "world.runtime_write.lighting"

    varied = demo.scene()
    varied.lighting.dome.rotation = Uniform(0., 1.)
    monkeypatch.setattr(demo, "scene", lambda: varied)
    with pytest.warns(UserWarning, match="masked reload"):
        with pytest.raises(UnsupportedError, match="dome rotation"):
            EpisodeRenderer(demo, "mujoco.gl")


def test_action_replay_and_noop_negative_control(demo):
    def create(episode):
        return task_env(episode.scene())[0]

    env = create(demo)
    try:
        assert action_replay(env, demo.ref).success
    finally:
        env.close()
    result = replay_gate(create, [demo.ref], noop_action=lambda env: np.zeros(env.action_space.shape))
    assert result.passed and result.success_rate == 1 and result.noop_success_rate == 0 and result.repeated_agreement
    assert not replay_gate(create, [demo], noop_action=lambda env: np.array([[.6, 0.]])).passed


@pytest.mark.parametrize("cross_backend", [False, True])
def test_lerobot_and_optional_video(tmp_path, demo, cross_backend, monkeypatch):
    pytest.importorskip("pyarrow")
    pytest.importorskip("av")
    torch = pytest.importorskip("torch") if cross_backend else None
    writer = export_lerobot([demo], tmp_path / "lr", videos=False)
    assert writer.num_frames == writer.num_episodes == 1
    assert json.loads((tmp_path / "lr/meta/unienv_episodes.json").read_text())[0]["outcome"]["success"]
    env, recorder = task_env(scene(), record=tmp_path / "capture", video=("front",))
    try:
        env.reset()
        if cross_backend:
            pipe = env.world.render_pipeline
            render = pipe._render

            def tensor_frames(*args, **kwargs):
                frames, selected = render(*args, **kwargs)
                frames["front"]["rgb"] = torch.from_numpy(frames["front"]["rgb"].copy())
                return frames, selected

            monkeypatch.setattr(pipe, "_render", tensor_frames)
        env.step(np.array([[.5, 0.]]))
    finally:
        env.close()
    assert list((recorder.episodes[0].dataset / "video").rglob("*.mp4"))
    with Episode(recorder.episodes[0]) as episode:
        assert episode.frame(0)["video"]["front"].shape == (24, 32, 3)


def test_viewer_episode_scrubber(demo):
    pytest.importorskip("viser", minversion="1.1")
    from unienv_sim.viz import Viewer

    with Viewer.from_episode(demo.ref, port=0, cameras=()) as viewer:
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


@pytest.mark.parametrize("source", ["mujoco", "reference"])
def test_coupling_transfer_and_legacy_recording(tmp_path, source):
    """The fixed-coupling reference backend records the legacy gripper schema."""
    pytest.importorskip("h5py")
    pytest.importorskip("mujoco")
    from contextlib import closing
    from unienv_sim.conformance.scenes import asset, initialize
    from unienv_sim.state import check_compatible, select

    fixed = source == "reference"
    hand = Asset(replace(asset("finger.xml").ir, tendons=()))  # reference has no tendon support
    scene = SceneSpec(.02, objects=[ObjectSpec("hand", hand, fixed=True)], cameras=[
        CameraSpec("cam", (32, 24), Intrinsics(15, 15, 16, 12), outputs={})])
    w = make_world(scene, physics=source, render=False)
    recorder = RecordingNode(w, directory=tmp_path, level="L0", include_render=False)
    other = make_world(scene, physics="mujoco" if fixed else "reference", render=False)
    with closing(initialize(other)):
        with closing(make_env(w, [recorder])) as env:
            env.reset()
            assert check_compatible(w.state_space, other.state_space).ok
            w.set_actuator_targets("hand", "position", [[.03]])
            env.step(None)
            engaged = select(w.state(), "L0")
            other.write_state(engaged)
            np.testing.assert_allclose(other.state()["hand"]["joint_pos"], engaged["hand"]["joint_pos"])
            if not fixed:
                w.set_coupling_active("hand", "follower", [False])
                env.step(None)
                with pytest.raises(UnsupportedError, match="disabled joint coupling"):
                    other.write_state(select(w.state(), "L0"))
                np.testing.assert_allclose(other.state()["hand"]["joint_pos"], engaged["hand"]["joint_pos"])
        with Episode(recorder.episodes[0]) as ep, StateReplay(other, ep) as replay:
            assert ("coupling_active" in ep.state_space["hand"].keys()) == (not fixed)
            if fixed:
                other.set_coupling_active("hand", "follower", [False])
            replay.seek(0)
            if fixed:
                assert other.coupling_active("hand", "follower").all()
                with EpisodeRenderer(ep, "reference-camera", outputs={"cam": {"rgb": None}}) as renderer:
                    assert renderer.seek(0)["cam"]["rgb"].shape == (1, 24, 32, 3)
            else:
                with pytest.raises(UnsupportedError, match="disabled joint coupling"):
                    replay.seek(1)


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
    import hashlib
    from contextlib import closing

    from unienv_data.replay_buffer import ReplayBuffer
    from unienv_sim.recording.episode import NP, plain

    # Captured with the one-directory-per-episode recorder (86a103638), seed 4.
    # Exclude host/version provenance, normalize IDs to each legacy buffer's zero.
    legacy = {"dense": "52ca8815f36cf76683463913041a25cb28fd1ddab0da5cae7a626e29fe3cc0ef",
              "sparse": "ae9918edcc3dc92259aa4104bf547ad61ae4828e09dcc41a505a45ce19249d93"}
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
        decoded = []
        with closing(ReplayBuffer.load_from(recorder.episodes[0].dataset, backend=NP)) as reader:
            for start, stop, index in reader.get_episode_segments():
                record = reader.get_episode_data(index)
                meta = json.loads(record["manifest"])
                fields = {k: meta[k] for k in ("env_index", "source_batch_size", "seed", "sampled_scene",
                                               "level", "task", "video", "outcome")}
                ids = reader.get_episode_ids(slice(start, stop)) - index
                decoded.append([fields, record["initial"], reader[start:stop], ids])
        decoded.sort(key=lambda item: (item[0]["env_index"], item[0]["outcome"]["reason"]))
        assert hashlib.sha256(json.dumps(plain(decoded), sort_keys=True).encode()).hexdigest() == legacy[name]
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


def test_batched_recording_saves_only_ended_episodes_and_keeps_snapshots(tmp_path):
    pytest.importorskip("h5py")
    from unienv_data.replay_buffer import ReplayBuffer
    from unienv_interface.backends import NumpyComputeBackend as NP

    env, recorder = task_env(scene(), num_envs=3, record=tmp_path)
    recorder.mask = [True, False, True]
    recorder.save_steps, recorder.save_seconds = 71, None
    values = np.zeros((3, 2))
    try:
        env.reset()
        for i in range(70):
            values[2, 1] = .1 * i / 70
            env.step(values)
        values.fill(-.3)
        env.reset(mask=[False, False, True])
        ref, = recorder.episodes
        assert ref.id == 0 and ref.dataset.parent == tmp_path and ref.dataset.name.startswith("run-")
        assert not (ref.dataset / "metadata.json").exists()
        env.step(values)
        buffer = ReplayBuffer.load_from(ref.dataset, backend=NP)
        try:
            assert buffer.get_episode_segments() == [(0, 70, 0)]
            np.testing.assert_array_equal(buffer.get_episode_ids(slice(None)), np.zeros(70, dtype=np.int64))
            np.testing.assert_allclose(buffer[:]["action"][:, 1], .1 * np.arange(70) / 70, atol=1e-8)
            assert buffer.get_episode_data(0)["episode_index"] == 2
        finally:
            buffer.close()
    finally:
        env.close()
    assert len(recorder.episodes) == 3
    assert {ref.dataset for ref in recorder.episodes} == {ref.dataset}
    assert list(tmp_path.iterdir()) == [ref.dataset]


def test_recording_schema_uses_no_physics_snapshot(monkeypatch):
    env, _ = task_env(scene(), num_envs=3)
    try:
        env.reset()
        w = env.world
        packet = w.record_state(level="L0", include_render=True)

        def must_not_read(*args, **kwargs):
            raise AssertionError("record_state_space should not read native state")

        monkeypatch.setattr(w, "state", must_not_read)
        space = w.record_state_space(level="L0", include_render=True)
        assert set(space["physics"]["arm"].keys()) == packet["physics"]["arm"].keys()
        for key, value in packet["physics"]["arm"].items():
            assert space["physics"]["arm"][key].shape == value.shape
        assert set(space["render"].keys()) == packet["render"].keys()
    finally:
        env.close()


def test_published_recording_opens_as_one_standalone_unienv_segment(tmp_path):
    pytest.importorskip("h5py")
    from unienv_data.replay_buffer import ReplayBuffer
    from unienv_interface.backends import NumpyComputeBackend

    env, recorder = task_env(scene(), record=tmp_path)
    try:
        env.reset()
        for _ in range(65):
            env.step(np.zeros((1, 2)))
    finally:
        env.close()
    assert not (tmp_path / ".unienv-recording.lock").exists()
    # Pin the public disk contract, independently of our Episode adapter.
    buffer = ReplayBuffer.load_from(recorder.episodes[0].dataset, backend=NumpyComputeBackend, read_only=True)
    try:
        assert len(buffer) == 65 and buffer.get_episode_segments() == [(0, 65, 0)]
        np.testing.assert_array_equal(buffer.get_episode_ids(slice(None)), np.zeros(65, dtype=np.int64))
        record = buffer.get_episode_data(0)
        assert record["episode_index"] == 0
        assert record["initial"]["physics"]["arm"]["joint_pos"].shape == (2,)
    finally:
        buffer.close()


def test_recording_preserves_joint_speed_action_metadata(tmp_path):
    from unienv_data.replay_buffer import ReplayBuffer
    from unienv_interface.backends import NumpyComputeBackend

    pytest.importorskip("h5py")
    world = make_world(scene(), physics="reference")
    nodes = [ActuatorTargetNode(world, "command", "arm", max_joint_speed=.4),
             RecordingNode(world, directory=tmp_path)]
    with make_env(world, nodes) as env:
        env.reset()
        env.step(np.array([[.1, .2]], dtype=np.float32))
    packet = ReplayBuffer.load_from(nodes[1].episodes[0].dataset, backend=NumpyComputeBackend, read_only=True)
    try:
        assert packet.single_space["action"].metadata["max_joint_speed"] == .4
    finally:
        packet.close()


def test_recording_packs_only_selected_rows(tmp_path, monkeypatch):
    pytest.importorskip('h5py')
    world = make_world(scene(), physics='reference', num_envs=4)
    recorder = RecordingNode(world, directory=tmp_path, mask=np.array([False, True, False, True]))
    env = make_env(world, [ActuatorTargetNode(world, 'action', 'arm'), recorder])
    try:
        native = world._composed_world
        read, masks = native.record_state, []

        def record(mask=None, **kwargs):
            masks.append(mask)
            return read(mask, **kwargs)

        monkeypatch.setattr(native, 'record_state', record)
        env.reset()
        masks.clear()
        action = np.array([[0., 0.], [.2, 0.], [0., 0.], [.4, 0.]])
        env.step(action)
        assert len(masks) == 1
        np.testing.assert_array_equal(masks[0], [False, True, False, True])
        final = world.state()['arm']['joint_pos'].copy()
    finally:
        env.close()
    assert len(recorder.episodes) == 2
    for path in recorder.episodes:
        with Episode(path) as episode:
            i = episode.metadata['env_index']
            assert i in (1, 3)
            np.testing.assert_array_equal(episode.frame(0)['state']['physics']['arm']['joint_pos'], final[i])


@pytest.mark.parametrize("scale,expected", [(None, None), ([2., 3., 2.], None), ([2., 2., 2.], 2.)])
def test_restore_effective_asset_irs_uses_uniform_recorded_scale_only(scale, expected):
    from unienv_sim import ObjectSpec
    from unienv_sim.conformance.scenes import asset
    from unienv_sim.recording.render import restore_effective_asset_irs
    from unienv_sim.scene.sample import SceneSample

    world = make_world(SceneSpec(.02, objects=[ObjectSpec("box", asset("box.urdf"))]), physics="reference")
    try:
        world.freeze_scene()
        original = world.asset_ir("box")
        sample = {} if scale is None else {"scale": np.asarray([scale])}
        world.adopt_scene_sample(SceneSample("build", np.array([0]), {"box": sample}))
        restore_effective_asset_irs(world)
        if expected is None:
            assert not world.has_built_asset_override("box")
        else:
            assert world.has_built_asset_override("box")
            assert world.asset_ir("box").links[0].inertial.mass == original.links[0].inertial.mass * expected**3
    finally:
        world.close()


def test_native_only_episode_replays_without_portable_recording(tmp_path):
    pytest.importorskip("h5py")
    pytest.importorskip("mujoco")
    pytest.importorskip("unienv_data")
    from unienv_sim.conformance.scenes import initialize
    from unienv_sim.recording import NativeReplay

    from unienv_sim.conformance.scenes import asset

    spec = replace(scene(), slots=[ObjectSlot("slot", [ObjectSpec("a", asset("box.urdf")),
        ObjectSpec("b", asset("box.urdf"), pose=Pose((0, 0, 1.)))], p=[1, 0], mode="park")])
    world = make_world(spec, physics="mujoco", render="reference-camera", num_envs=2)
    recorder = RecordingNode(world, directory=tmp_path, level="L2", canonical=False)
    env = make_env(world, [recorder])
    try:
        env.reset()
        world.write_state({"slot": {"choice": [1]}}, mask=[True, False])
        saved = []
        for _ in range(35):
            env.step(None)
            saved.append(world.state()["arm"]["joint_pos"].copy())
    finally:
        env.close()
    target = initialize(make_world(spec, physics="mujoco", render="reference-camera", num_envs=3))
    try:
        with Episode(recorder.episodes[0]) as episode:
            assert len(episode.buffer) == len(saved)
            assert "physics" not in episode.buffer.single_space["state"].keys()
            metadata = episode.metadata["native_state"]
            assert metadata["backend"] == "mujoco"
            assert "fingerprint" not in metadata and "mujoco" in metadata["engine_versions"]
            assert "content_hash" not in episode.metadata["assets"]["physics"]["arm"]
            assert "portable_hash" not in episode.metadata["assets"]["physics"]["arm"]
            # Neither version provenance nor legacy asset hashes gate native playback.
            metadata["engine_versions"] = {"mujoco": "0.0.0"}
            episode.metadata["assets"]["physics"]["arm"]["content_hash"] = "not-the-same-asset"
            with pytest.raises(ValueError, match="NativeReplay"):
                StateReplay(target, episode)
            replay = NativeReplay(target, episode, env_index=2, restore_render=False)
            replay.seek(None)
            np.testing.assert_array_equal(replay.state()["slot"]["choice"], [0])
            for i, expected in enumerate(saved):
                replay.seek(i)
                live = replay.state()
                np.testing.assert_array_equal(live["arm"]["joint_pos"], expected[:1])
                np.testing.assert_array_equal(live["slot"]["choice"], [1])
            with EpisodeRenderer(episode, "reference-camera", native_replay=replay) as renderer:
                assert renderer.seek(1)["front"]["rgb"].shape == (1, 24, 32, 3)

            # Native replay still needs every declared core-controller leaf.
            template = target.state_space["arm"]["actuator_target_pos"]
            target._controller_state.register("arm", "extra", template, np.zeros(template.shape, dtype=template.dtype))
            from unienv_sim import NativeStateMismatch

            with pytest.raises(NativeStateMismatch, match=r"native replay schema at _native\.mujoco\.controllers") as mismatch:
                replay.seek(0)
            assert mismatch.value.reason == "schema"
            initialize(target)
            replay.seek(0)  # full rebuild creates a valid schema again
            episode.metadata.pop("native_state")
            NativeReplay(target, episode, env_index=2, restore_render=False).seek(0)
    finally:
        target.close()


@pytest.mark.parametrize("version", [2, 3])
def test_replay_fingerprint_quantization(version):
    from unienv_sim.assets._resources import fingerprint, portable_fingerprint
    from unienv_sim.recording._asset_fingerprint import matches_recorded_asset, replay_fingerprint

    def model(delta):
        visual = VisualGeom('box', Box((1. + delta, 1., 1.)), origin=Pose((-delta, 0., 0.)))
        return AssetIR('asset', 'base', (Link('base', visuals=(visual,)),))

    original, noise, changed = model(0.), model(1e-15), model(1e-8)
    legacy = dict(content_hash=fingerprint(original), portable_hash=portable_fingerprint(original))
    assert matches_recorded_asset(original, legacy)
    assert not matches_recorded_asset(noise, legacy)
    record = dict(legacy, replay_hash_version=version, replay_hash=replay_fingerprint(original, version=version))
    assert matches_recorded_asset(noise, record)
    assert not matches_recorded_asset(changed, record)
    assert not matches_recorded_asset(original, dict(record, replay_hash='0' * 64))
    assert not matches_recorded_asset(original, dict(record, replay_hash_version=99))


@pytest.mark.parametrize("quat, opposite", [
    ((-.5, .5, -.5, -.5), (.5, -.5, .5, .5)),
    ((1e-16, 0., -1., 0.), (1e-16, 0., 1., 0.)),
])
def test_replay_fingerprint_pose_sign(quat, opposite):
    from unienv_sim.assets.ir import CollisionGeom
    from unienv_sim.recording._asset_fingerprint import matches_recorded_asset, replay_fingerprint

    def model(q):
        geom = CollisionGeom('box', Box((1., 1., 1.)), origin=Pose(quat=q))
        return AssetIR('asset', 'base', (Link('base', collisions=(geom,)),))

    a, b = model(quat), model(opposite)
    v2 = dict(replay_hash_version=2, replay_hash=replay_fingerprint(a, version=2))
    assert matches_recorded_asset(a, v2) and not matches_recorded_asset(b, v2)
    v3 = dict(replay_hash_version=3, replay_hash=replay_fingerprint(a))
    assert matches_recorded_asset(b, v3)
    assert not matches_recorded_asset(model((1., 0., 0., 0.)), v3)
    # Arbitrary four-vectors are not rotations, even under the same field name.
    assert replay_fingerprint(replace(a, controllers={'ctrl': {'quat': quat}})) != replay_fingerprint(
        replace(a, controllers={'ctrl': {'quat': opposite}}))


def test_visual_layer_materials_are_per_entity_and_content_addressed(tmp_path):
    from unienv_sim import MeshBackdrop
    from unienv_sim.assets import PBRMaterial
    from unienv_sim.recording import VisualLayer

    box = Box((1., 1., .04))
    link = Link('base', visuals=(VisualGeom('top', box), VisualGeom('leg', box)))
    asset = Asset(AssetIR('table', 'base', (link,)))
    texture = tmp_path / 'finish.png'
    texture.write_bytes(b'first')
    top = PBRMaterial('top', base_color_texture=str(texture))
    frame = PBRMaterial('frame')
    layer = VisualLayer(MeshBackdrop(asset), Lighting(), {}, {}, {'left': {'top': top, '*': frame}})
    assets = dict.fromkeys(['left', 'right'], asset)
    result = layer._render_assets(assets)
    assert assets['left'] is result['right'] is asset
    assert result['left'].ir.links[0].visuals == (
        replace(link.visuals[0], material=top), replace(link.visuals[1], material=frame))
    assert all(v.material is None for v in asset.ir.links[0].visuals)
    digest = layer._materials_digest()
    assert replace(layer, visual_materials={'left': {'*': frame, 'top': top}})._materials_digest() == digest
    texture.write_bytes(b'second')
    assert layer._materials_digest() != digest
    for entity, selector in [('unknown', 'top'), ('left', 'typo')]:
        with pytest.raises(ValueError, match='visual'):
            replace(layer, visual_materials={entity: {selector: top}})._render_assets(assets)


def test_portable_fingerprint_canonicalizes_only_files(tmp_path):
    from unienv_sim.assets._resources import fingerprint, portable_fingerprint
    from unienv_sim.assets.ir import SourceLocation, file_hash

    def model(path):
        visual = VisualGeom('mesh', Box((1., 1., 1.)), source=SourceLocation(path))
        return AssetIR('asset', 'base', (Link('base', visuals=(visual,)),))

    source = tmp_path / 'shape #1.xml'
    source.write_text('source')
    digest = 'sha256:' + file_hash(source)
    expected = portable_fingerprint(model(digest))
    assert expected != fingerprint(model(digest))
    assert portable_fingerprint(model(str(source))) == portable_fingerprint(model(source.as_uri())) == expected
    assert portable_fingerprint(model(source.as_uri() + '#link')) == portable_fingerprint(model(digest + '#link'))
    assert portable_fingerprint(model(source.as_uri() + '#other')) != portable_fingerprint(model(digest + '#link'))
    source.write_text('Source')
    assert portable_fingerprint(model(str(source))) != expected
    for path in (str(tmp_path), str(tmp_path / 'missing'), 'ordinary text', 'file://elsewhere/x'):
        assert portable_fingerprint(model(path)) != portable_fingerprint(model(path + '/.'))


def test_legacy_rebase_requires_an_export_root_and_whole_path_prefix(tmp_path, monkeypatch):
    from unienv_sim.assets._resources import fingerprint
    from unienv_sim.assets.ir import Provenance
    from unienv_sim.recording._asset_fingerprint import matches_recorded_physics, recorded_cache_roots

    old, new = tmp_path / 'old cache', tmp_path / 'new cache'
    monkeypatch.setenv('UNIENV_SIM_CACHE', str(new))
    assets = {'physics': {'box': {'source_path': str(old / 'model.xml')}}, 'render': {}}
    assert not recorded_cache_roots(assets)
    export = old / 'exports' / ('a' * 64) / 'file.xml'
    assets['render']['ref'] = {'other': {'artifacts': [{'files': [{'path': str(export)}]}]}}
    roots = recorded_cache_roots(assets)
    assert roots == [str(old)]

    def model(path):
        source = Provenance(path, 'mjcf', 'unchanged', 'mjcf+test', 'old')
        return AssetIR('asset', 'base', (Link('base'),), provenance=source)

    handle = SimpleNamespace(canonical_ir=model(new.as_uri() + '/file#frag'))
    record = {'hash_basis': 'canonical', 'content_hash': fingerprint(model(old.as_uri() + '/file#frag'))}
    assert matches_recorded_physics(handle, record, 'mujoco', roots=roots)

    for template, accepted in [('file:{}/a#b', True), ('file://{}/a', True), ('{}-other/a', False),
                               ('text {}/a', False), ('/unrelated{}/a', False)]:
        # Exercise the legacy selected-physics-IR branch as well as the canonical one.
        selected = model(template.format(new))
        handle = SimpleNamespace(canonical_ir=model('different'), physics_ir_for=lambda backend: selected)
        record = {'content_hash': fingerprint(model(template.format(old)))}
        assert not matches_recorded_physics(handle, record, 'mujoco')
        assert matches_recorded_physics(handle, record, 'mujoco', roots=roots) is accepted
        record['portable_hash'] = '0' * 64  # no legacy rebase for a failed portable comparison
        assert not matches_recorded_physics(handle, record, 'mujoco', roots=roots)


def test_portable_l0_recording_replays_from_a_copied_cache(tmp_path, monkeypatch, caplog):
    pytest.importorskip('h5py')
    pytest.importorskip('mujoco')
    import importlib.metadata as metadata
    import shutil
    from unienv_sim.assets._resources import fingerprint, portable_fingerprint
    from unienv_sim.assets.cache_store import cache_home
    from unienv_sim.conformance.scenes import initialize
    from unienv_sim.recording._asset_fingerprint import recorded_cache_roots

    old, new = tmp_path / 'record cache', tmp_path / 'replay cache'
    monkeypatch.setenv('UNIENV_SIM_CACHE', str(old))
    package = old / 'packages/box'
    package.mkdir(parents=True)
    (package / 'manifest.json').write_text(json.dumps({
        'sources': {'*': 'model.xml'}, 'package': {'ref': 'test-box:box@1.0.0'}}))
    (package / 'model.xml').write_text('''<mujoco model="box"><asset><mesh name="mesh" file="mesh.obj"/></asset>
      <worldbody><body name="box"><freejoint/><inertial mass="1" diaginertia=".01 .01 .01" pos="0 0 0"/>
      <geom name="body" type="mesh" mesh="mesh"/></body></worldbody></mujoco>''')
    (package / 'mesh.obj').write_text('v 0 0 0\nv 0 .1 0\nv 0 0 .1\nv .1 0 0\nf 1 3 2\nf 1 2 4\nf 1 4 3\nf 2 3 4\n')

    def resolve(uri, package):
        return cache_home() / 'packages/box'

    resolver = SimpleNamespace(name='test-box', load=lambda: resolve)
    original = metadata.entry_points
    monkeypatch.setattr(metadata, 'entry_points', lambda *, group: [resolver] if group == 'unienv_sim.asset_resolvers'
                        else original(group=group))
    # The exported support anchors the old cache; the verbatim package need not have any artifacts itself.
    support = Asset(AssetIR('table', 'root', (Link('root', visuals=(VisualGeom('top', Box((1., 1., .1))),)),)))
    spec = SceneSpec(.02, objects=[ObjectSpec('box', Asset.load(package)), ObjectSpec('table', support, fixed=True)],
                     cameras=[CameraSpec('front', (32, 24), Intrinsics(15, 15, 16, 12), outputs={'rgb': None})])
    world = make_world(spec, physics='mujoco', render='reference-camera')
    recorder = RecordingNode(world, directory=tmp_path / 'episodes', level='L0')
    env = make_env(world, [recorder])
    try:
        env.reset()
        env.step(None)
    finally:
        env.close()

    shutil.copytree(old, new)
    monkeypatch.setenv('UNIENV_SIM_CACHE', str(new))
    with Episode(recorder.episodes[0]) as episode:
        assets = episode.metadata['assets']
        record = assets['physics']['box']
        current = episode.scene().objects[0].asset.ir
        assert record['content_hash'] != fingerprint(current)
        assert record['portable_hash'] == portable_fingerprint(current)
        assert recorded_cache_roots(assets) == [str(old)]
        assert record['replay_hash_version'] == 3
        for basis in ('replay_hash', 'portable_hash', 'rebased content_hash'):
            if basis == 'portable_hash':
                del record['replay_hash_version'], record['replay_hash']
            if basis == 'rebased content_hash':
                del record['portable_hash']
            with EpisodeRenderer(episode, 'reference-camera') as renderer:
                assert renderer.seek(0)['front']['rgb'].shape == (1, 24, 32, 3)
            target = initialize(make_world(episode.scene(), physics='mujoco', render='reference-camera'))
            try:
                StateReplay(target, episode).seek(0)
                assert 'differs from the recording (canonical content hash)' not in caplog.text
            finally:
                target.close()

    mesh = new / 'packages/box/mesh.obj'
    mesh.write_bytes(mesh.read_bytes().replace(b'v .1', b'v .2'))
    with Episode(recorder.episodes[0]) as episode:
        record = episode.metadata['assets']['physics']['box']
        for basis in ('replay_hash', 'portable_hash', 'rebased content_hash'):
            if basis == 'portable_hash':
                del record['replay_hash_version'], record['replay_hash']
            if basis == 'rebased content_hash':
                del record['portable_hash']
            with pytest.raises(ValueError, match='no longer matches its recorded content hash') as problem:
                EpisodeRenderer(episode, 'reference-camera')
            key = 'content_hash' if basis.startswith('rebased') else basis
            assert record[key] in str(problem.value) and basis in str(problem.value)


def test_real_mjcf_episode_renders_after_importer_version_change(tmp_path, monkeypatch, caplog):
    pytest.importorskip('h5py')
    pytest.importorskip('mujoco')
    from unienv_sim.assets._resources import fingerprint
    from unienv_sim.assets.importers.mjcf import MJCFImporter
    from unienv_sim.conformance.scenes import initialize

    model = tmp_path / 'box.xml'
    model.write_text('''<mujoco model="recorded_box"><worldbody><body name="box">
      <freejoint/><inertial mass="1" diaginertia=".01 .01 .01" pos="0 0 0"/>
      <geom name="box_geom" type="box" size=".05 .05 .05"/>
    </body></worldbody></mujoco>''')
    version = MJCFImporter.version
    with monkeypatch.context() as old:
        old.setattr(MJCFImporter, 'version', 'old-recorded-version')
        spec = SceneSpec(.02, objects=[ObjectSpec('box', Asset.load(model))], cameras=[
            CameraSpec('front', (32, 24), Intrinsics(15, 15, 16, 12), outputs={'rgb': None})])
        world = make_world(spec, physics='mujoco', render='reference-camera')
        recorder = RecordingNode(world, directory=tmp_path / 'episodes')
        env = make_env(world, [recorder])
        try:
            env.reset()
            env.step(None)
        finally:
            env.close()
    with Episode(recorder.episodes[0]) as episode:
        record = episode.metadata['assets']['physics']['box']
        current = Asset.load(model).ir
        assert record['source']['importer_version'] == 'old-recorded-version'
        assert current.provenance.importer_version == version
        assert record['content_hash'] != fingerprint(current)
        with EpisodeRenderer(episode, 'reference-camera') as renderer:
            assert renderer.seek(0)['front']['rgb'].shape == (1, 24, 32, 3)
        target = initialize(make_world(episode.scene(), physics='mujoco', render='reference-camera'))
        try:
            StateReplay(target, episode).seek(0)
            assert 'differs from the recording (canonical content hash)' not in caplog.text
        finally:
            target.close()
        model.write_text(model.read_text().replace('.05 .05 .05', '.05 .05 .06'))
        with pytest.raises(ValueError, match='no longer matches its recorded content hash'):
            EpisodeRenderer(episode, 'reference-camera')


def test_replay_importer_version_compatibility_keeps_resource_and_provenance_checks(tmp_path):
    from unienv_sim.assets._resources import bind, fingerprint, replace_ir
    from unienv_sim.assets.ir import Mesh, Provenance
    from unienv_sim.recording._asset_fingerprint import matches_recorded_asset

    mesh = tmp_path / 'bundled.obj'
    mesh.write_bytes(b'v 1 0 0\n')
    ir = AssetIR('mesh', 'root', (Link('root', visuals=(VisualGeom('mesh', Mesh('original.obj')),)),),
                 provenance=Provenance('absent.xml', 'mjcf', 'original-content', 'mjcf+test', 'old'))
    bind(ir, {'original.obj': mesh})
    recorded = {'content_hash': fingerprint(ir), 'source': {'importer_version': 'old'}}
    updated = replace_ir(ir, provenance=replace(ir.provenance, importer_version='new'))
    assert matches_recorded_asset(updated, recorded)
    for bad_source in (None, {'importer_version': True}, {'importer_version': 'another'}):
        assert not matches_recorded_asset(updated, dict(recorded, source=bad_source))
    assert not matches_recorded_asset(replace_ir(updated, provenance=replace(updated.provenance, importer='other')), recorded)
    mesh.write_bytes(b'v 2 0 0\n')
    assert not matches_recorded_asset(updated, recorded)


def extras_env(tmp_path, *, manual=True, strict=False, **kwargs):
    pytest.importorskip("h5py")
    from unienv_interface.backends import NumpyComputeBackend as NP
    from unienv_interface.space import BinarySpace, BoxSpace, DictSpace, TextSpace
    from unienv_sim.recording import Extras

    vector = BoxSpace(NP, -100., 100., dtype=np.float32, shape=(2,))
    step = DictSpace(NP, {"data": DictSpace(NP, {"point": vector, "valid": BinarySpace(NP, shape=())}),
                          "label": TextSpace(NP, 16)})
    record = DictSpace(NP, {"json": TextSpace(NP, 65536), "goal": vector})
    world = make_world(scene(), physics="reference", num_envs=2, seed=4)
    recorder = RecordingNode(world, directory=tmp_path, episode_decision="manual" if manual else "auto",
                             extras=Extras(step=step, episode=record), strict=strict, **kwargs)
    env = make_env(world, [ActuatorTargetNode(world, "action", "arm"), Reach(world, "reach"), recorder])
    return env, recorder


def staged():
    return {"data": {"point": np.asarray([[1, 2], [3, 4]], np.float32), "valid": np.array([True, False])},
            "label": ["α", "β"]}


def test_manual_accept_pauses_done_lanes_and_guards_reset_before_mutation(tmp_path):
    env, rec = extras_env(tmp_path, save_steps=1)
    with env:
        env.reset()
        rec.stage(staged())
        env.step(np.array([[.5, 0.], [0., 0.]]))
        assert not rec.episodes
        before = env.world.state()["arm"]["joint_pos"].copy()
        for operation in (env.reset, env.reload, lambda: env.reset(mask=[True, False]),
                          lambda: env.reset(mask=[False, True], reload=True)):
            with pytest.raises(RuntimeError, match="undecided"):
                operation()
            np.testing.assert_array_equal(env.world.state()["arm"]["joint_pos"], before)
        env.step(np.zeros((2, 2)))
        with pytest.raises(ValueError, match="distinct"):
            rec.accept([1, 1])
        with pytest.raises(ValueError, match="keys"):
            rec.accept([0], {})
        rec.accept([1, 0], {"goal": np.asarray([[5, 6], [7, 8]], np.float32), "json": ['{"x":1}', '{}']})
        with pytest.raises(ValueError, match="undecided"):
            rec.discard([1])
        env.step(np.zeros((2, 2)))  # neither accepted lane resumes; publish the decisions
        with Episode(rec.episodes[0]) as one, Episode(rec.episodes[1]) as zero:
            assert one.metadata["outcome"]["reason"] == "accepted" and len(one) == 2
            assert zero.metadata["outcome"]["reason"] == "terminated" and len(zero) == 1
            assert one.extras["episode"]["json"] == '{"x":1}'
            np.testing.assert_equal(one.extras["step"]["label"], ["β", ""])
            np.testing.assert_equal(one.extras["step"]["data"]["point"], [[3, 4], [0, 0]])
            np.testing.assert_equal(zero.extras["episode"]["goal"], [7, 8])
        env.reset()
        env.step(np.zeros((2, 2)))
        rec.discard([0])
        env.reset(mask=[True, False])
        env.step(np.zeros((2, 2)))
        with pytest.raises(RuntimeError, match="undecided"):
            env.reset(mask=[False, True])
    assert len(rec.episodes) == 2
    with pytest.raises(IndexError):
        Episode(rec.episodes[0].dataset, 2)


def test_staging_consumed_once_and_cleared_on_failure(tmp_path, monkeypatch):
    env, rec = extras_env(tmp_path, manual=False, strict=True)
    action = np.zeros((2, 2))
    with env:
        env.reset()
        with pytest.raises(ValueError, match="shape"):
            rec.stage({**staged(), "data": {"point": action, "valid": np.ones(2, bool)}})
        rec.stage(staged())
        with pytest.raises(RuntimeError, match="already staged"):
            rec.stage(staged())
        rec.clear_staged()
        with pytest.raises(RuntimeError, match="Missing"):
            env.step(action)
        rec.stage(staged())
        with monkeypatch.context() as m:
            def fail(*args):
                raise RuntimeError("task failed")

            m.setattr(Reach, "evaluate", fail)
            with pytest.raises(RuntimeError, match="task failed"):
                env.step(action)
        with pytest.raises(RuntimeError, match="Missing"):
            env.step(action)
        payload = staged()
        rec.stage(payload)
        payload["data"]["point"][:] = 9
        env.step(action)
        with pytest.raises(RuntimeError, match="Missing"):
            env.step(action)
    with Episode(rec.episodes[0]) as ep:
        assert len(ep) == 1
        np.testing.assert_equal(ep.extras["step"]["data"]["point"], [[1, 2]])
        np.testing.assert_equal(ep.extras["episode"]["goal"], [0, 0])
        assert ep.extras["episode"]["json"] == ""


def test_declared_extras_roundtrip_legacy_and_lerobot(tmp_path):
    pytest.importorskip("av")
    pq = pytest.importorskip("pyarrow.parquet")
    env, rec = extras_env(tmp_path)
    with env:
        env.reset()
        rec.stage(staged())
        env.step(np.zeros((2, 2)))
        rec.accept([0], {"goal": np.asarray([[5, 6]], np.float32), "json": ['{"object":"λ"}']})
    ref, = rec.episodes
    legacy = tmp_path / "legacy"
    export_episode(ref, legacy)
    with Episode(ref) as src, Episode(legacy) as dest:
        np.testing.assert_equal(dest.extras, src.extras)
    root = tmp_path / "lerobot"
    writer = export_lerobot([ref], root, features={"action": "action"}, videos=False)
    assert "extras.data.point" in writer.features and "extras.data.valid" in writer.features
    frame = pq.read_table(next((root / "data").rglob("*.parquet")))
    assert frame["extras.data.point"].to_pylist() == [[1., 2.]]
    payload = json.loads((root / "meta/unienv_extras.json").read_text())
    assert payload == [{"step": {"label": ["α"]}, "episode": {"goal": [5, 6], "json": '{"object":"λ"}'}}]


def test_step_and_episode_extras_accept_torch_cpu_without_casting(tmp_path):
    torch = pytest.importorskip("torch")
    env, rec = extras_env(tmp_path)
    with env:
        env.reset()
        payload = staged()
        payload["data"] = {key: torch.from_numpy(value) for key, value in payload["data"].items()}
        rec.stage(payload)
        env.step(np.zeros((2, 2)))
        goal = torch.tensor([[7., 8.]], dtype=torch.float32)
        with pytest.raises(ValueError, match="dtype"):
            rec.accept([0], {"goal": goal.double(), "json": ["{}"]})
        rec.accept([0], {"goal": goal, "json": ["{}"]})
    with Episode(rec.episodes[0]) as ep:
        np.testing.assert_equal(ep.extras["step"]["data"]["point"], [[1., 2.]])
        np.testing.assert_equal(ep.extras["episode"]["goal"], goal.numpy()[0])


def test_masks_sampled_at_boundaries_and_zero_step_reset(tmp_path):
    pytest.importorskip("h5py")
    env, rec = task_env(scene(), num_envs=2, record=tmp_path)
    rec.mask = [True, False]
    with env:
        env.reset()
        env.reset()  # no step to publish
        env.step(np.zeros((2, 2)))
        rec.mask = [False, True]
        env.step(np.zeros((2, 2)))  # lane zero is still active, lane one not yet active
        env.reset(mask=[False, True])
        env.step(np.zeros((2, 2)))
        env.reset(mask=[True, False])
        env.step(np.zeros((2, 2)))
    assert len(rec.episodes) == 2
    with Episode(rec.episodes[0]) as first, Episode(rec.episodes[1]) as second:
        assert first.metadata["env_index"] == 0 and len(first) == 3
        assert second.metadata["env_index"] == 1 and len(second) == 2


def test_reload_splits_only_changed_step_schema(tmp_path):
    pytest.importorskip("h5py")
    env, rec = task_env(scene(), record=tmp_path)
    with env:
        env.reset()
        env.step(np.zeros((1, 2)))
        env.reload()
        env.step(np.zeros((1, 2)))
        rec.observations = False
        env.reload()
        # No scheduled save yet: rotation itself must publish the first dataset.
        with Episode(rec.episodes[1]) as old:
            assert "observation" in old.frame(0) and old.metadata["outcome"]["reason"] == "reload"
        env.step(np.zeros((1, 2)))
    first, second, third = rec.episodes
    assert first.dataset == second.dataset != third.dataset
    assert [ref.id for ref in rec.episodes] == [0, 1, 0]
    with Episode(third) as new:
        assert "observation" not in new.frame(0)


def test_time_save_uses_elapsed_seconds_and_disabled_step_trigger(tmp_path, monkeypatch):
    pytest.importorskip("h5py")
    import unienv_sim.nodes.recording as recording

    now = 42.
    monkeypatch.setattr(recording, "monotonic", lambda: now)
    env, rec = task_env(scene(), record=tmp_path)
    rec.save_steps, rec.save_seconds = None, 10
    with env:
        env.reset()
        env.step(np.zeros((1, 2)))
        env.reset()
        ref, = rec.episodes
        now += 9
        env.step(np.zeros((1, 2)))
        assert not (ref.dataset / "metadata.json").exists()
        now += 1
        env.step(np.zeros((1, 2)))
        with Episode(ref) as saved:
            assert len(saved) == 1


def _record_until_killed(path, mid_dump):
    import os
    from pathlib import Path
    import signal

    env, rec = task_env(scene(), num_envs=2, record=path)
    rec.save_steps, rec.save_seconds = 2, None
    env.reset()
    env.step(np.zeros((2, 2)))
    env.reset(mask=[True, False])
    env.step(np.zeros((2, 2)))  # publishes only lane 0's first step
    ref, = rec.episodes
    env.reset()
    env.step(np.full((2, 2), .1))
    if mid_dump:
        replace = os.replace

        def interrupt(source, target):
            if Path(target) == ref.dataset / "metadata.json":
                # The nested metadata was already replaced. Leave an invalid
                # top-level tmp file to ensure loaders never pick it instead.
                Path(source).write_text("{", encoding="utf-8")
                os.kill(os.getpid(), signal.SIGKILL)
            return replace(source, target)

        os.replace = interrupt
        env.step(np.zeros((2, 2)))
        raise AssertionError("did not reach parent metadata publication")
    os.kill(os.getpid(), signal.SIGKILL)


@pytest.mark.parametrize("mid_dump", [False, True])
def test_kill_reopens_exact_published_prefix(tmp_path, mid_dump):
    import multiprocessing
    import signal

    pytest.importorskip("h5py")
    if not hasattr(signal, "SIGKILL"):
        pytest.skip("SIGKILL required")
    child = multiprocessing.get_context("spawn").Process(target=_record_until_killed, args=(tmp_path, mid_dump))
    child.start()
    child.join(timeout=45)
    if child.is_alive():
        child.kill()
        child.join()
        pytest.fail("recording child stalled")
    assert child.exitcode == -signal.SIGKILL
    dataset, = tmp_path.glob("run-*")
    assert bool(list(dataset.glob("*.tmp"))) == mid_dump
    with Episode(dataset, 0) as ep:
        assert len(ep) == 1 and ep.metadata["env_index"] == 0
        np.testing.assert_equal(ep.frame(0)["action"], np.zeros(2))
    with pytest.raises(IndexError, match="not published"):
        Episode(dataset, 1)


def test_recorded_camera_visibility(tmp_path):
    pytest.importorskip("h5py")
    spec = scene()
    floor = Asset(AssetIR("floor", "base", (Link("base", visuals=(VisualGeom("pad", Box((5., 5., .1))),)),)))
    spec.objects = [ObjectSpec("floor", floor, fixed=True)]
    assert "render_visibility" not in json.dumps(spec.to_dict())  # legacy scene fingerprints
    with pytest.raises(ValueError, match="render_visibility"):
        replace(spec.objects[0], render_visibility="invisible")
    spec.objects = [replace(spec.objects[0], render_visibility="hidden_from_camera")]
    with pytest.warns(UserWarning, match="hidden_from_camera.*leaving.*floor.*visible"):
        env, recorder = task_env(spec, record=tmp_path)
        with env:
            env.reset()
            env.step(np.zeros((1, 2)))
    with Episode(recorder.episodes[0]) as episode:
        assert episode.scene().objects[0].render_visibility == "hidden_from_camera"
        with pytest.warns(UserWarning, match="hidden_from_camera.*leaving.*floor.*visible"):
            with EpisodeRenderer(episode, "reference-camera") as replay:
                assert replay.world.scene.objects[0].render_visibility == "hidden_from_camera"
