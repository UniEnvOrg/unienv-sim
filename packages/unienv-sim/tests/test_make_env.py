import numpy as np
import pytest

from unienv_sim import (Asset, CameraSpec, Intrinsics, RobotSpec, SceneSpec, make_env, make_world,
                        register_intrinsics_preset)
from unienv_sim.assets import Actuator, AssetIR, Joint, JointLimits, Link
from unienv_sim.nodes import CameraNode, JointStateNode, ActuatorTargetNode


@pytest.mark.parametrize("variable,explicit,expected", [
    ("1", None, True), ("TrUe", None, True), ("YES", None, True), ("on", None, False),
    ("yes", False, False), ("0", True, True),
])
def test_world_debug_override_and_build_report(monkeypatch, variable, explicit, expected):
    monkeypatch.setenv("UNIENV_SIM_DEBUG", variable)
    w = make_world(SceneSpec(.02), physics="reference", debug=explicit)
    try:
        assert w.debug is w.build_report()["debug"] is expected
        with pytest.raises(AttributeError):
            w.debug = not expected
        monkeypatch.setenv("UNIENV_SIM_DEBUG", "0" if expected else "1")
        w.freeze_scene()
        assert w.debug is w.build_report()["debug"] is expected
        with pytest.raises(AttributeError):
            w.debug = not expected
    finally:
        w.close()


@pytest.mark.parametrize("debug", [True, False])
def test_named_action_still_checks_finiteness_without_debug(debug):
    pytest.importorskip("mujoco")
    from unienv_sim.conformance.scenes import arm_scene

    w = make_world(arm_scene(), physics="mujoco", debug=debug)
    node = ActuatorTargetNode(w, "drive", "arm", actuators=["bend", "raise"])
    with make_env(w, [node]) as env:
        env.reset()
        action = np.full(node.action_space.shape, np.nan)
        if debug:
            with pytest.raises(ValueError, match="Expected finite action values"):
                node.set_next_action(action)
        else:
            node.set_next_action(action)
            with pytest.raises(ValueError, match="Expected finite actuator actions"):
                node.pre_environment_step(.02)


@pytest.mark.parametrize("direct_return", [None, False])
def test_spaces_and_single_node_routing_at_construction(direct_return):
    arm = Asset(AssetIR("arm", "base", (Link("base"), Link("end")),
                        (Joint("slide", "prismatic", "base", "end", limits=JointLimits(-1, 1)),),
                        actuators=(Actuator("motor", "slide", "position"),)))
    world = make_world(SceneSpec(.02, robots=[RobotSpec("arm", arm)]), physics="reference", num_envs=2)
    observe = JointStateNode(world, "sense", "arm")
    control = ActuatorTargetNode(world, "drive", "arm", kind="position")
    options = {} if direct_return is None else {"direct_return": direct_return}
    env = make_env(world, [observe, control], **options)
    try:
        if direct_return is False:
            assert env.observation_space["sense"] is observe.observation_space
            assert env.action_space["drive"] is control.action_space
        else:
            assert env.observation_space is observe.observation_space
            assert env.action_space is control.action_space
        _, obs, _ = env.reset()
        assert ("sense" in obs) == (direct_return is False)
        action = np.full((2, 1), .4, dtype=control.action_space.dtype)
        obs, *_ = env.step({"drive": action} if direct_return is False else action)
        values = obs["sense"] if direct_return is False else obs
        assert np.all(values["joint_position"] != 0.)
    finally:
        env.close()


@pytest.mark.parametrize("default", [True, False])
def test_composed_env_uses_remote_batching_by_default(monkeypatch, default):
    from unienv_interface.remote import RemoteServer
    from unienv_interface.world import WorldNode

    calls = []

    class Hook(WorldNode):
        name = "hook"
        pre_environment_step_priorities = {10, 20}

        def pre_environment_step(self, dt, *, priority=0):
            calls.append(priority)

    world = make_world(SceneSpec(.02), physics="reference")
    world.freeze_scene()
    hosted = Hook()
    hosted.world = world
    with RemoteServer() as server:
        server.register("hook", hosted, close=False)
        with server.connect() as client:
            hook = client.node("hook")
            hook.world = world
            env = make_env(world, [hook], **({} if default else {"remote_batching": False}))
            try:
                env.reset()
                methods = []
                request = client._request

                def record(target, method, *args, **kwargs):
                    methods.append(method)
                    return request(target, method, *args, **kwargs)

                monkeypatch.setattr(client, "_request", record)
                env.step(None)
                assert calls == [20, 10]
                relevant = [m for m in methods if m in ("batch", "pre_environment_step")]
                assert relevant == (["batch"] if default else ["pre_environment_step"] * 2)
            finally:
                env.close()


def test_camera_codec_defaults_select_only_the_requested_camera():
    from unienv_interface.remote import RemoteServer

    pytest.importorskip("zstandard")
    outputs = {"rgb": None, "depth": None, "seg_link": None}
    cameras = [CameraSpec(name, (32, 24), Intrinsics(24., 24., 16., 12.), outputs=outputs) for name in ("wide", "wrist")]
    world = make_world(SceneSpec(.02, cameras=cameras), physics="reference", render="reference-camera")
    wide, wrist = [CameraNode(world, name, name) for name in ("wide", "wrist")]
    env = make_env(world, [wide, wrist], direct_return=False)
    with RemoteServer() as server:
        server.register("task", env)
        defaults = wrist.stream_codec_options(key_interval=12)
        assert defaults == {
            "image": {"codec": "rgb-delta", "sources": ["wrist"], "key_interval": 12},
            "depth": {"codec": "depth-xor", "sources": ["wrist"], "key_interval": 12},
        }
        with server.connect(stream_codecs=defaults) as client:
            assert client.negotiated_stream_codecs == defaults
            proxy = client.env("task")
            _, obs, _ = proxy.reset()
            assert obs.keys() == {"wide", "wrist"}
            assert set(client._streams["task"].previous) == {
                ("observation", "wrist", "rgb"), ("observation", "wrist", "depth"),
            }
            assert proxy.observation_space["wrist"]["seg_link"].metadata["labels"] == {0: "background"}


def test_intrinsics_presets_resolve_before_routing_and_retain_authored_name():
    name = "unit-test-calibration"
    intrinsics = Intrinsics(9., 8., 4., 3.)
    register_intrinsics_preset(name, intrinsics, (8, 6))
    register_intrinsics_preset(name, intrinsics, (8, 6))
    with pytest.raises(ValueError, match="already registered"):
        register_intrinsics_preset(name, intrinsics, (12, 8))
    camera = CameraSpec("cam", (8, 6), name, outputs={"rgb": None, "depth": None, "rgb_debug": "overlay"})
    scene = SceneSpec(.02, cameras=[camera])
    with pytest.raises(ValueError, match="unknown intrinsics preset.*unit-test-calibration"):
        make_world(SceneSpec(.02, cameras=[CameraSpec("cam", (8, 6), "no-such-preset")]), physics="reference").freeze_scene()
    with pytest.raises(ValueError, match="requires resolution"):
        make_world(SceneSpec(.02, cameras=[CameraSpec("cam", (7, 6), name)]), physics="reference").freeze_scene()
    intrinsics.fx = 99.
    world = make_world(scene, physics="reference")
    assert scene.cameras[0].intrinsics == name
    world.freeze_scene()
    assert world.scene.cameras[0].intrinsics == Intrinsics(9., 8., 4., 3.)
    env = make_env(world, [CameraNode(world, "vision", "cam")])
    try:
        meta = env.observation_space["rgb"].metadata
        np.testing.assert_array_equal(meta["intrinsics"], [[9., 0, 4.], [0, 8., 3.], [0, 0, 1]])
        _, obs, _ = env.reset()
        assert obs["rgb_debug"].shape == (1, 6, 8, 3)
    finally:
        env.close()


def test_eager_spaces_do_not_read_observations_and_initial_seed_rebuilds(monkeypatch):
    from unienv_sim import ObjectSpec, Uniform
    from unienv_sim.nodes import RootPoseNode

    obj = Asset(AssetIR("cube", "body", (Link("body"),)))
    draws = Uniform((0., 0., 0., 1., 0., 0., 0.), (1., 0., 0., 1., 0., 0., 0.))
    scene = SceneSpec(.02, objects=[ObjectSpec("cube", obj, pose=draws, resample_on="build")])
    world = make_world(scene, physics="reference", seed=1, num_envs=2)
    expected = make_world(scene, physics="reference", seed=2, num_envs=2)
    observe = RootPoseNode(world, "cube_pose", "cube")
    reads = []
    read = observe.get_observation

    def record_read():
        reads.append(True)
        return read()

    monkeypatch.setattr(observe, "get_observation", record_read)
    env = make_env(world, [observe])
    baseline = make_env(expected, [RootPoseNode(expected, "cube_pose", "cube")])
    try:
        assert not reads and env.observation_space is not None
        before = world.sampled_scene().values["cube"]["pose"].copy()
        mask = np.array([False, True])
        _, obs, _ = env.reset(seed=2, mask=mask)
        _, same, _ = baseline.reset()
        assert len(reads) == 1
        assert not np.array_equal(before, same["pose"])
        np.testing.assert_array_equal(world.sampled_scene().values["cube"]["pose"],
                                      expected.sampled_scene().values["cube"]["pose"])
        np.testing.assert_array_equal(obs["pose"], same["pose"][mask])
    finally:
        env.close()
        baseline.close()
