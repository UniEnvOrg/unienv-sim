import numpy as np
import pytest
from unienv_interface.remote import RemoteError
from unienv_sim import HostConfig, ObjectSpec, SceneSpec, make_world
from unienv_sim.conformance.scenes import arm_scene, asset, initialize
from unienv_sim.conformance.helpers import projection_scene


@pytest.mark.parametrize("backend", ["mujoco", "mjwarp"])
@pytest.mark.hosting
def test_remote_world_state_and_masked_writes(backend):
    pytest.importorskip("mujoco")
    if backend == "mjwarp":
        pytest.importorskip("mujoco_warp")
        if not pytest.importorskip("torch").cuda.is_available():
            pytest.skip("MJWarp requires CUDA")
    scene = arm_scene()
    w = make_world(scene, physics=backend, num_envs=3, physics_host=HostConfig(call_timeout=240.))
    w.freeze_scene()
    proc = w._session.process
    try:
        initialize(w)
        mask = np.array([False, True, False])
        assert w.index["arm"].joint_names == ("shoulder", "elbow")
        w.write_state({"arm": {"joint_pos": [[.1, .2]]}}, mask)
        np.testing.assert_allclose(w.state(mask)["arm"]["joint_pos"], [[.1, .2]])
        state = w.state()["arm"]["joint_pos"]
        np.testing.assert_allclose(state[0], state[2])
        w.reset(mask=mask)
        np.testing.assert_allclose(w.state(mask)["arm"]["joint_pos"], state[:1])
        assert w.step() == w.world_timestep
    finally:
        w.close()
        w.close()
    assert proc.returncode == 0


@pytest.mark.hosting
def test_split_remote_render_mask_and_labels(monkeypatch):
    scene = projection_scene("reference-camera", ("depth", "seg_link"))
    world = make_world(scene, physics="reference", render="reference-camera", num_envs=3,
                       render_mask=np.array([False, True, False]), render_host=HostConfig(),
                       render_options={"reference-camera": {"graphics": "numpy", "device": "cpu"}})
    world.freeze_scene()
    renderer = world.render_pipeline.renderers["reference-camera"]
    proc = renderer._session.process
    try:
        initialize(world)
        call, calls = renderer._call, []

        def record(op, *args, **kw):
            calls.append(op)
            return call(op, *args, **kw)

        monkeypatch.setattr(renderer, "_call", record)
        images = world.render_pipeline.render(["camera"])["camera"]
        assert calls == ["render_synced"]
        assert images["depth"].shape == (1, 80, 112)
        assert images["seg_link"].dtype == np.int32
        metadata = world.render_pipeline.output_metadata("camera", "depth")
        assert (metadata["render_api"], metadata["render_device"], metadata["render_gpu"]) == ("numpy", "cpu", None)
        assert set(np.unique(images["seg_link"])) <= {0, 1, 2}
    finally:
        world.close()
    assert proc.returncode == 0


def test_render_chunks_use_negotiated_frame_limit():
    from types import SimpleNamespace

    from unienv_interface.remote import RemoteServer
    from unienv_interface.transformations import IdentityTransformation
    from unienv_sim.remote.launch import Session
    from unienv_sim.remote.proxy import _Remote

    # Two rows fit under the server's advertised cap, not three. Only the
    # RPC needs a live client; chunk planning uses the limit saved at hello.
    with RemoteServer(max_frame_size=4096) as server:
        name = server.register("render", IdentityTransformation())
        session = Session(SimpleNamespace(name=name), HostConfig(address=server.listen()))
        session.close()
    assert session.max_frame_size == 4096
    renderer = _Remote()
    renderer._session = session
    renderer._cameras = {"camera": SimpleNamespace(resolution=(24, 24))}
    renderer.batch_size = 5
    request = {"camera": {"rgb": None}}
    source = np.broadcast_to(np.arange(5, dtype=np.uint8)[:, None, None, None], (5, 24, 24, 3))
    masks = []

    def draw(requests, mask):
        assert requests == request
        masks.append(np.flatnonzero(mask).tolist())
        return {"camera": {"rgb": source[mask]}}

    mask = np.array([True, False, True, True, False])
    result = renderer._render_chunks(request, mask, draw)
    assert masks == [[0, 2], [3]]
    np.testing.assert_array_equal(result["camera"]["rgb"], source[mask])


@pytest.mark.parametrize("failed", [False, True])
def test_render_preserves_session_error(failed):
    from types import SimpleNamespace

    from unienv_sim.remote.launch import HostCallUncertain, Session
    from unienv_sim.remote.proxy import _Remote

    renderer = _Remote()
    renderer._lease = "lease"
    renderer.batch_size = 3
    renderer._cameras = {"camera": SimpleNamespace(resolution=(24, 24))}
    session = renderer._session = Session.__new__(Session)
    session.client = None
    session.max_frame_size = 4096
    session.failure = "host failed during a call" if failed else None
    error = HostCallUncertain if failed else ConnectionError
    message = session.failure or "This simulator host is closed"
    for mask in (None, np.array([True, False, True])):
        with pytest.raises(error, match=message):
            renderer.render({"camera": {"rgb": None}}, mask=mask)


@pytest.mark.parametrize("selected", [[2], [0, 2]])
def test_render_chunks_split_individually_fitting_cameras_and_sync_once(monkeypatch, selected):
    from types import SimpleNamespace

    from unienv_sim.remote.proxy import RemoteRenderer

    renderer = RemoteRenderer.__new__(RemoteRenderer)
    renderer.batch_size = 3
    renderer._session = SimpleNamespace(max_frame_size=5000)
    renderer._cameras = {cam: SimpleNamespace(resolution=(24, 24)) for cam in ("left", "right")}
    renderer._sync_fields = None
    request = {cam: {"rgb": None, "depth": None} for cam in renderer._cameras}
    mask = np.isin(np.arange(renderer.batch_size), selected)
    state = {"source": np.array(selected)}
    calls = []

    def call(op, req, rows=None, *payload, **kwargs):
        if rows is None:
            rows = kwargs["mask"]
        calls.append((op, tuple(req), np.flatnonzero(rows).tolist()))
        if op == "render_synced":
            assert payload[0] is state and payload[1] is mask
        (camera,) = req
        ids = np.flatnonzero(rows)
        rgb = (ids + (10 if camera == "right" else 0)).astype(np.uint8)
        return {camera: {"rgb": np.broadcast_to(rgb[:, None, None, None], (len(ids), 24, 24, 3)),
                         "depth": np.broadcast_to(ids.astype(np.float32)[:, None, None], (len(ids), 24, 24))}}

    monkeypatch.setattr(renderer, "_call", call)
    result = renderer.render_synced(state, request, mask=mask)
    expected = [("render", (cam,), [row]) for cam in request for row in selected]
    expected[0] = ("render_synced", *expected[0][1:])
    assert calls == expected
    np.testing.assert_array_equal(result["left"]["rgb"][:, 0, 0, 0], selected)
    np.testing.assert_array_equal(result["right"]["rgb"][:, 0, 0, 0], np.array(selected) + 10)
    assert result["right"]["depth"].shape == (len(selected), 24, 24)


@pytest.mark.hosting
def test_two_camera_chunks_reuse_split_renderer_snapshot(monkeypatch):
    from dataclasses import replace

    scene = projection_scene("reference-camera", ("depth", "seg_link"))
    scene = replace(scene, cameras=[scene.cameras[0], replace(scene.cameras[0], name="second")])
    world = make_world(scene, physics="reference", render="reference-camera", num_envs=3,
                       render_host=HostConfig(),
                       render_options={"reference-camera": {"graphics": "numpy", "device": "cpu"}})
    try:
        world.freeze_scene()
        initialize(world)
        cameras = ["camera", "second"]
        mask = np.array([True, False, True])
        moved = np.array([[.18, .60, 1.8, *scene.objects[0].pose.quat]])
        world.write_state({"marker": {"root_pose": moved}}, np.array([False, False, True]))
        expected = world.render_pipeline.render(cameras, mask=mask)
        a, b = expected["camera"]["depth"]
        assert not np.array_equal(a, b)
        renderer = world.render_pipeline.renderers["reference-camera"]
        client = renderer._session.client
        # A single row for either camera fits, but two rows do not.
        monkeypatch.setattr(renderer._session, "max_frame_size", 80 << 10)
        monkeypatch.setattr(client.transport, "max_frame_size", 80 << 10)
        actual = world.render_pipeline.render(cameras, mask=mask)
        for camera in cameras:
            for key, array in expected[camera].items():
                np.testing.assert_array_equal(actual[camera][key], array)
        with pytest.raises(RemoteError, match="needs a synced snapshot"):
            renderer.render({"camera": {"depth": "reference-camera"}}, mask=~mask)
    finally:
        world.close()


@pytest.mark.hosting
def test_host_constructor_failure_includes_remote_traceback():
    with pytest.raises(RemoteError, match="unexpected_option") as err:
        make_world(SceneSpec(.02), physics="reference", options={"unexpected_option": True}, physics_host=HostConfig()).freeze_scene()
    assert "Traceback" in str(err.value)


@pytest.mark.hosting
def test_hosted_build_refusal_keeps_typed_decisions(tmp_path):
    import subprocess
    import sys
    from time import monotonic, sleep

    from unienv_sim import SelectionError

    # Inject the refusal only in the child so the build must cross the real wire.
    script = """
from unienv_sim import SelectionError, ParityRule, ParityRules
from unienv_sim._reference.backend import ReferenceWorld
from unienv_sim.__main__ import main

def refuse(*args):
    rules = ParityRules('test', (ParityRule('test.load', 'asset.field', 'approximated', 'fit', requires_opt_in=True),))
    item = rules.decide('test.load', 'entity/arm/shoulder', consumer='reference:physics', role='physics')
    raise SelectionError('solver cannot load arm', items=(item,))

ReferenceWorld.build = refuse
main()
"""
    ready = tmp_path / 'ready'
    proc = subprocess.Popen([sys.executable, '-c', script, 'host', 'reference',
                             '--ready-file', str(ready), '--parent-stdin'], stdin=subprocess.PIPE)
    try:
        deadline = monotonic() + 20
        while not ready.is_file():
            assert proc.poll() is None and monotonic() < deadline, 'refusing child failed to start'
            sleep(.02)
        world = make_world(arm_scene(), physics='reference',
                           physics_host=HostConfig(address=ready.read_text().strip(), call_timeout=15))
        try:
            world.freeze_scene()  # No refusal on client or host open.
            with pytest.raises(SelectionError, match='solver cannot load arm') as exc:
                initialize(world)
            item, = exc.value.items
            assert item.rule_id == 'test.load' and item.subject_id == 'entity/arm/shoulder'
            assert item.refusal.code == 'opt_in_required' and item.refusal.requested_category == 'approximated'
            assert exc.value.build_report['status'] == 'failed'
            assert world.build_report()['fallbacks'] == [{**item.to_metadata(), 'outputs': []}]
        finally:
            world.close()
    finally:
        proc.stdin.close()
        try:
            assert proc.wait(timeout=10) == 0
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()
            raise


@pytest.mark.hosting
def test_attach_single_lease_then_reopen(tmp_path):
    import subprocess
    import sys
    from time import monotonic, sleep

    ready = tmp_path / "ready"
    proc = subprocess.Popen([sys.executable, "-m", "unienv_sim", "host", "reference",
                             "--ready-file", str(ready), "--parent-stdin"], stdin=subprocess.PIPE)
    deadline = monotonic() + 15
    try:
        while not ready.is_file():
            assert proc.poll() is None and monotonic() < deadline, "attached server failed to start"
            sleep(.02)
        address = HostConfig(address=ready.read_text().strip(), call_timeout=10)
        scene = SceneSpec(.02, objects=[ObjectSpec("box", asset("box.urdf"))])
        first = make_world(scene, physics="reference", physics_host=address)
        first.freeze_scene()
        try:
            with pytest.raises(RemoteError, match="already owns a simulator"):
                make_world(scene, physics="reference", physics_host=address).freeze_scene()
        finally:
            first.close()
        second = make_world(scene, physics="reference", physics_host=address)
        try:
            initialize(second)
            assert second.state()["box"]["root_pose"].shape == (1, 7)
        finally:
            second.close()
    finally:
        proc.stdin.close()
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()
            raise
    assert proc.returncode == 0


@pytest.mark.hosting
def test_remote_world_returns_effective_asset_scale():
    from unienv_sim import ObjectSpec, SceneSpec
    from unienv_sim.conformance.scenes import asset

    pytest.importorskip("mujoco")
    unit = asset("box.urdf")
    world = make_world(SceneSpec(.02, objects=[ObjectSpec("box", unit, scale=2.)]), physics="mujoco",
                       physics_host=HostConfig())
    try:
        initialize(world)
        assert world.asset_ir("box").links[0].visuals[0].geometry.size == tuple(
            2 * v for v in unit.ir.links[0].visuals[0].geometry.size)
    finally:
        world.close()


@pytest.mark.hosting
def test_host_functional_mjx_as_stateful_world():
    from unienv_sim.plugins import backends

    if "mjx" not in backends():
        pytest.skip("MJX plugin not installed")
    pytest.importorskip("mujoco.mjx")
    w = make_world(arm_scene(), physics="mjx", num_envs=2, device="cpu",
                   physics_host=HostConfig(call_timeout=120.))
    try:
        initialize(w)
        mask = np.array([True, False])
        initial = w.state()["arm"]["joint_pos"].copy()
        w.write_state({"arm": {"joint_pos": [[.1, .2]]}}, mask=mask)
        np.testing.assert_allclose(w.state(mask)["arm"]["joint_pos"], [[.1, .2]])
        w.step()
        assert np.isfinite(w.state()["arm"]["joint_pos"]).all()
        w.reset(mask=mask)
        np.testing.assert_allclose(w.state(mask)["arm"]["joint_pos"], initial[:1])
    finally:
        w.close()


@pytest.mark.hosting
def test_host_builds_native_elements_from_frozen_contributions():
    from unienv_sim import NativeElement, SceneSpec

    pytest.importorskip("mujoco")
    scene = arm_scene()
    w = make_world(SceneSpec(scene.control_dt), physics="mujoco", physics_host=HostConfig())
    w.scene.add_robot(scene.robots[0], owner="assembly")
    w.scene.add_native_element(NativeElement("encoder", "mujoco:physics", "sensor",
                                             {"type": "jointpos", "joint": ["arm", "elbow"]}), owner="instrumentation")
    w.scene.add(NativeElement("elsewhere", "other-backend", "opaque"), owner="base")
    try:
        initialize(w)
        rows = w.build_report()["native_elements"]
        assert rows["encoder"]["status"] == "built" and rows["encoder"]["owner"] == "instrumentation"
        assert rows["elsewhere"]["status"] == "ignored"
        with pytest.raises(NotImplementedError, match="encoder.*lives in the simulator host"):
            w.native_element("encoder")
        initialize(w)
        assert w.build_report()["native_elements"] == rows
    finally:
        w.close()


def test_remote_freeze_rejects_in_process_callback():
    from unienv_sim import NativeElement, SceneSpec

    w = make_world(SceneSpec(.02), physics="reference", physics_host=HostConfig())
    w.scene.add(NativeElement("prototype", "reference", "something", callback=lambda *_: None), owner="prototype-node")
    with pytest.raises(ValueError, match="prototype.*prototype-node.*non-recordable"):
        w.freeze_scene()
    assert not w.scene_frozen


@pytest.mark.hosting
def test_hosted_derived_range_uses_client_collision_snapshot():
    from unienv_sim import make_env
    from unienv_sim.conformance.helpers import sensor_case
    from unienv_sim.nodes import RangeNode

    pytest.importorskip("mujoco")
    pytest.importorskip("warp")
    scene, params = sensor_case("Range")
    world = make_world(scene, physics="reference", physics_host=HostConfig())
    sensor = RangeNode(world, "ray", impl="generic", **params)
    env = make_env(world, [sensor])
    try:
        response, *_ = env.step(None)
        np.testing.assert_allclose(response["range"], [[2.0, np.inf]], atol=.001)
        assert world.build_report()["sensors"]["ray"]["computed"] == "derived"
    finally:
        env.close()


@pytest.mark.hosting
def test_remote_rejects_unavailable_drawing_device_on_host():
    scene = projection_scene("reference-camera", ("rgb",))
    with pytest.raises(RemoteError, match="available here: numpy/cpu") as err:
        make_world(scene, physics="reference", render="reference-camera", render_host=HostConfig(),
                   render_options={"reference-camera": {"device": "gpu:vulkan"}}).freeze_scene()
    assert err.value.type == "GraphicsUnavailable"


@pytest.mark.hosting
def test_remote_ranked_variants_get_distinct_assets_and_canonical_labels(tmp_path):
    from unienv_sim import (
        Alternative,
        Alternatives,
        Asset,
        CameraSpec,
        Intrinsics,
        ObjectSpec,
        Pose,
        SceneSpec,
    )

    paths = [tmp_path / (name + ".urdf") for name in ("point", "box")]
    paths[0].write_text('<robot name="prop"><link name="base"/></robot>')
    paths[1].write_text('<robot name="prop"><link name="base"><visual name="crate"><geometry>'
                        '<box size="1 1 1"/></geometry></visual></link></robot>')
    source = Asset.load(Alternatives(Alternative(10, paths[0], "point"), Alternative(0, paths[1], "box"),
                                     overrides={"reference-camera.flat": "box"}))
    scene = SceneSpec(.02, objects=[ObjectSpec("prop", source, fixed=True, pose=Pose((0, 0, 2)))],
                      cameras=[CameraSpec(v, (24, 24), Intrinsics(20, 20, 12, 12), outputs={
                          "rgb": f"reference-camera.{v}", "seg_link": f"reference-camera.{v}"}) for v in ("points", "flat")])
    with pytest.raises(ValueError, match="separate renderer instances"):
        world = make_world(scene, physics="reference", render="reference-camera",
                           render_host=HostConfig(address="tcp://127.0.0.1:1"))
        world.freeze_scene()
    world = make_world(scene, physics="reference", render="reference-camera", render_host=HostConfig(), render_options={"reference-camera": {
                           "graphics": {"flat": "numpy", "points": "numpy"},
                           "device": {"flat": "cpu", "points": "cpu"}}})
    try:
        initialize(world)
        pipe = world.render_pipeline
        instances = [pipe.renderer_for_route(("reference-camera", v)) for v in ("points", "flat")]
        assert instances[0]._session.process.pid != instances[1]._session.process.pid
        frames = pipe.render(["points", "flat"])
        for renderer, variant, option in zip(instances, ("points", "flat"), ("point", "box")):
            assert renderer.graphics_paths == {variant: ("numpy", "cpu")}
            meta = pipe.output_metadata(variant, "rgb")
            assert (meta["render_api"], meta["render_device"], meta["render_gpu"]) == ("numpy", "cpu", None)
            doc = renderer._archive[1]["render"]["prop"]
            assert isinstance(doc["ir"], str) and doc["ir"].endswith(".json")
            assert doc["selection"] == pipe.output_metadata(variant, "rgb")["asset_sources"]["prop"]
            assert doc["selection"]["option"] == option
            actual = frames[variant]["seg_link"]
            assert set(np.unique(actual)) == {0, 1}
            assert pipe.segmentation_labels(variant, "link")[1] == "prop/base"
        assert np.count_nonzero(frames["flat"]["seg_link"]) > np.count_nonzero(frames["points"]["seg_link"])
    finally:
        world.close()


@pytest.mark.hosting
def test_hosted_native_and_derived_sensors_share_step_response(monkeypatch):
    from unienv_sim import make_env
    from unienv_sim.conformance.helpers import sensor_case
    from unienv_sim.nodes import IMUNode

    pytest.importorskip("mujoco")
    scene, _ = sensor_case("IMU", "mujoco")
    world = make_world(scene, physics="mujoco", num_envs=2, physics_host=HostConfig())
    mount = ("rig", "load")
    native = IMUNode(world, "native", mount=mount)
    derived = IMUNode(world, "derived", mount=mount, impl="generic")
    env = make_env(world, [native, derived])
    try:
        env.reset()
        wrapped, calls = world._call, []

        def call(op, *args, **kwargs):
            calls.append(op)
            return wrapped(op, *args, **kwargs)

        monkeypatch.setattr(world._composed_world, "_call", call)
        env.step(None)
        assert calls == ["control_interval"]
        np.testing.assert_allclose(native.get_observation()["specific_force"],
                                   derived.get_observation()["specific_force"], atol=.02)
        assert world.state()["rig"]["joint_pos"].shape == (2, 1)
        assert calls == ["control_interval"]
        calls.clear()
        assert world.step() == pytest.approx(world.world_timestep)
        assert native.get_observation()["specific_force"].shape == (2, 3)
        assert calls == ["control_interval"]
    finally:
        env.close()


@pytest.mark.hosting
def test_hosted_targets_and_snapshot_share_substep_call(monkeypatch):
    from unienv_sim import make_env
    from unienv_sim.conformance.scenes import arm_scene
    from unienv_sim.nodes import ActuatorTargetNode, JointStateNode

    pytest.importorskip("mujoco")
    scene = arm_scene()
    kwargs = dict(physics="mujoco", num_envs=2)
    local = make_world(scene, **kwargs)
    remote = make_world(scene, physics_host=HostConfig(), **kwargs)

    def controls(w):
        return [ActuatorTargetNode(w, "target", "arm"), JointStateNode(w, "joints", "arm")]

    with_local = make_env(local, controls(local))
    with_remote = make_env(remote, controls(remote))
    try:
        with_local.reset()
        with_remote.reset()
        wrapped, calls = remote._call, []

        def call(op, *args, **kwargs):
            calls.append((op, args))
            return wrapped(op, *args, **kwargs)

        monkeypatch.setattr(remote._composed_world, "_call", call)
        assert with_remote._n_world_substeps > 1
        for value in (.15, -.075, .1):
            calls.clear()
            action = np.array([[value, -.04], [.05, value]], dtype=np.float32)
            a, b = with_local.step(action), with_remote.step(action)
            for name in a[0]:
                np.testing.assert_allclose(a[0][name], b[0][name], atol=1e-7)
            assert a[-1]["control_step_elapsed_time"] == b[-1]["control_step_elapsed_time"]
            assert len(calls) == 1 and calls[0][0] == "control_interval"
            assert calls[0][1][0] == with_remote._n_world_substeps
            assert len(calls[0][1][3]) == 1
            remote.state()
            assert len(calls) == 1
    finally:
        with_remote.close()
        with_local.close()


@pytest.mark.parametrize("renderer", ["mujoco.gl", "mujoco.filament", "mjwarp.raytrace"])
@pytest.mark.parametrize("role", ["fused", "split"])
@pytest.mark.hosting
def test_hosted_mujoco_family_render_roles(renderer, role):
    from unienv_sim.plugins import backends
    from unienv_sim.world.graphics import GraphicsUnavailable

    backend, variant = renderer.split(".")
    if backend not in backends():
        pytest.skip(f"{backend} plugin not installed")
    if backend == "mjwarp":
        torch = pytest.importorskip("torch")
        if not torch.cuda.is_available():
            pytest.skip("MJWarp requires CUDA")
    config = HostConfig(call_timeout=240.)
    scene = projection_scene(renderer, ("rgb", "depth", "seg_link"))
    mask = np.array([False, True])
    world = make_world(scene, physics=backend if role == "fused" else "reference", render=backend, num_envs=2,
        physics_host=config if role == "fused" else None, render_host=config if role == "split" else None,
        render_options={backend: {"device": "cpu"}} if variant == "filament" else None)
    try:
        try:
            initialize(world)
        except GraphicsUnavailable as exc:
            pytest.skip(str(exc))
        if role == "fused":
            world.step()
        pipeline = world.render_pipeline
        images = pipeline.render(["camera"], mask=mask)["camera"]
        assert images["depth"].shape == (1, 80, 112)
        assert images["rgb"].shape == (1, 80, 112, 3)
        assert images["seg_link"].dtype == np.int32
        assert set(np.unique(images["seg_link"])) == {0, 1, 2}
        assert pipeline.output_metadata("camera", "rgb", mask=mask)["renderer"] == renderer
        assert pipeline.segmentation_labels("camera", "link")[1] == "marker/box"
    finally:
        world.close()


@pytest.mark.hosting
def test_hosted_mujoco_components_and_placement():
    from unienv_sim import make_env
    from unienv_sim.conformance.scenes import contact_scene
    from unienv_sim.plugins import resolve_component

    pytest.importorskip("mujoco")
    w = make_world(contact_scene(), physics="mujoco", physics_host=HostConfig(), num_envs=2,
                   options={"runtime_body_properties": True})
    try:
        with pytest.raises(ValueError, match="unavailable with hosted physics"):
            resolve_component(w, "VisualMaterials")
        local_only = resolve_component("mujoco", "Contact")(w, "legacy", "box")
        with pytest.raises(ValueError, match="Contact provider is local-only"):
            make_env(w, [local_only])
        assert not w.scene_frozen
        contact = resolve_component(w, "Contact")(w, "contact", "box")
        props = resolve_component(w, "BodyProperties")(w, "properties")
        env = make_env(w, [contact])
        assert np.isnan(contact.get_observation()["net_force"]).all()
        env.step(None)
        mask = np.array([False, True])
        assert np.isfinite(contact.get_observation(mask=mask)["net_force"]).all()
        old = props.get("box", "mass")
        props.set("box", "mass", old[1:] * 2, mask=mask)
        np.testing.assert_allclose(props.get("box", "mass"), old * [[1], [2]])
        assert np.isnan(contact.get_observation(mask=mask)["net_force"]).all()
    finally:
        w.close()


@pytest.mark.hosting
def test_lost_ack_invalidates_lease_and_restart_restores_checkpoint(monkeypatch):
    from unienv_sim import Asset, RobotSpec
    from unienv_sim.assets.ir import AssetIR, Joint, Link
    from unienv_sim.remote import HostCallUncertain

    # This is a transport test with the reference backend, not an MJCF import test.
    ir = AssetIR("arm", "base", (Link("base"), Link("upper"), Link("tip")),
                 (Joint("shoulder", "revolute", "base", "upper"), Joint("elbow", "revolute", "upper", "tip")))
    scene = SceneSpec(.02, robots=[RobotSpec("arm", Asset(ir))])
    world = make_world(scene, physics="reference", physics_host=HostConfig(), num_envs=2)
    try:
        initialize(world)
        before = world.record_state(level="L1")
        original_session = world._session
        original_process = original_session.process
        with pytest.raises(ValueError, match="full L1 checkpoint"):
            world.restart_from_checkpoint({"physics": {}})
        assert original_process.poll() is None
        proxy = original_session.proxy
        transform = proxy.transform
        observed = []

        class LostAcknowledgement:
            def transform(self, space, event):
                result = transform(space, event)
                op, args, kwargs = event
                if op == "write_state":
                    observed.append(transform(None, ("state", args[:1], kwargs))["arm"]["joint_pos"].copy())
                    raise TimeoutError("reply lost after committed write")
                return result

        monkeypatch.setattr(original_session, "proxy", LostAcknowledgement())
        mask = np.array([False, True])
        with pytest.raises(HostCallUncertain, match="may have committed"):
            world.write_state({"arm": {"joint_pos": [[.35, .25]]}}, mask)
        np.testing.assert_allclose(observed[0], [[.35, .25]])
        with pytest.raises(HostCallUncertain, match="unusable"):
            world.state()
        world.restart_from_checkpoint(before)
        assert original_process.returncode == 0
        assert world._session.process.pid != original_process.pid
        np.testing.assert_array_equal(world.state()["arm"]["joint_pos"], before["physics"]["arm"]["joint_pos"])
    finally:
        world.close()


def test_stream_send_timeout_bounds_stalled_peer():
    import socket

    from unienv_interface.remote.transport import _NONBLOCKING_SEND, StreamTransport

    if not _NONBLOCKING_SEND:
        pytest.skip("requires nonblocking stream sends")
    writer, reader = socket.socketpair()
    transport = StreamTransport(writer)
    try:
        writer.setsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF, 4096)
        transport.send_timeout = .03
        data = b"x" * 1024**2
        with pytest.raises(TimeoutError, match="read nothing"):
            transport.send((data,), len(data))
    finally:
        transport.close()
        reader.close()


@pytest.mark.hosting
def test_hung_owned_host_is_killed_and_reaped(tmp_path):
    import os
    import signal
    import subprocess
    import sys
    from time import monotonic, sleep

    from unienv_sim.remote.launch import Session

    if os.name != "posix":
        pytest.skip("requires POSIX process-group cleanup")
    ready = tmp_path / "hung-ready"
    program = ("import pathlib, signal, sys, time; signal.signal(signal.SIGTERM, signal.SIG_IGN); "
               "pathlib.Path(sys.argv[1]).touch(); time.sleep(60)")
    proc = subprocess.Popen([sys.executable, "-c", program, str(ready)], stdin=subprocess.PIPE,
                            start_new_session=True)
    session = Session.__new__(Session)
    session.client = session.container = session.log = session.directory = None
    session.process = proc
    try:
        deadline = monotonic() + 5.
        while not ready.exists() and monotonic() < deadline:
            sleep(.01)
        assert ready.exists()
        session.close()
        assert proc.returncode == -signal.SIGKILL
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait(timeout=2.)


def test_docker_gpu_command_and_owned_cleanup(monkeypatch, tmp_path):
    from types import SimpleNamespace

    from unienv_sim.remote import launch
    from unienv_sim.plugins.spec import Hosting

    monkeypatch.setenv("UNIENV_SIM_CACHE", str(tmp_path / "cache"))
    commands = []

    def popen(cmd, *, stdin, stdout, stderr, start_new_session):
        commands.append(cmd)
        from pathlib import Path
        Path(cmd[cmd.index("--ready-file") + 1]).write_text("unix:///tmp/unienv-fake")
        return SimpleNamespace(stdin=SimpleNamespace(close=lambda: None), wait=lambda timeout: 0)

    def docker_cleanup(cmd, **kwargs):
        commands.append(cmd)
        return SimpleNamespace(returncode=0, stderr=b"")

    monkeypatch.setattr(launch.subprocess, "Popen", popen)
    monkeypatch.setattr(launch.subprocess, "run", docker_cleanup)
    session = launch.Session.__new__(launch.Session)
    session.config = HostConfig(docker="smoke:local", gpus="device=0")
    session.client = None
    session._disposable_asset_audit = False
    try:
        session._launch(SimpleNamespace(name="test-renderer", hosting=Hosting(
            docker_gpu_env={"NVIDIA_DRIVER_CAPABILITIES": "compute,utility,graphics"})))
        cmd = commands[0]
        assert cmd[cmd.index("--gpus") + 1] == "device=0"
        assert "NVIDIA_DRIVER_CAPABILITIES=compute,utility,graphics" in cmd
        container = cmd[cmd.index("--name") + 1]
    finally:
        session.close()
    assert commands[1] == ["docker", "rm", "-f", container]


@pytest.mark.hosting
def test_split_renderer_restart_rebuilds_current_scene():
    scene = projection_scene('reference-camera', ('depth', 'seg_link'))
    world = make_world(scene, physics='reference', render='reference-camera', render_host=HostConfig())
    try:
        initialize(world)
        pipe = world.render_pipeline
        before = pipe.render(['camera'])['camera']['depth']
        proc = pipe.renderers['reference-camera']._session.process
        pipe.restart_renderer('reference-camera')
        assert proc.returncode == 0
        assert pipe.renderers['reference-camera']._session.process.pid != proc.pid
        np.testing.assert_array_equal(pipe.render(['camera'])['camera']['depth'], before)
    finally:
        world.close()


@pytest.mark.hosting
def test_split_render_sync_camera_edit_and_draw_use_one_rpc(monkeypatch):
    from dataclasses import replace

    from unienv_sim import Pose

    scene = projection_scene('reference-camera', ('depth', 'seg_link'))
    scene = replace(scene, cameras=[replace(scene.cameras[0], runtime_control=True)])
    mask = np.array([False, True, False])
    world = make_world(scene, physics='reference', render='reference-camera', num_envs=3,
                       render_host=HostConfig())
    local = make_world(scene, physics='reference', render='reference-camera', num_envs=3)
    try:
        for w in (world, local):
            initialize(w)
            w.render_pipeline.set_camera_pose('camera', Pose((.2, 0., 0.)), mask=mask)
        renderer = world.render_pipeline.renderers['reference-camera']
        call, ops = renderer._session.call, []

        def spy(op, *args, **kwargs):
            ops.append(op)
            return call(op, *args, **kwargs)

        monkeypatch.setattr(renderer._session, 'call', spy)
        local_frames = local.render_pipeline.render(['camera'], mask)['camera']
        remote_frames = world.render_pipeline.render(['camera'], mask)['camera']
        assert ops == ['render_synced']
        for key, frame in local_frames.items():
            np.testing.assert_array_equal(frame, remote_frames[key])
        assert not world.render_pipeline._runtime_dirty
    finally:
        world.close()
        local.close()


@pytest.mark.hosting
def test_websocket_reply_planes_do_not_pin_each_other(tmp_path):
    import subprocess
    import sys
    from time import monotonic, sleep

    pytest.importorskip('websockets.sync.server')
    ready = tmp_path / 'ws-ready'
    proc = subprocess.Popen([sys.executable, '-m', 'unienv_sim', 'host', 'reference-camera',
                             '--address', 'ws://127.0.0.1:0', '--ready-file', str(ready), '--parent-stdin'],
                            stdin=subprocess.PIPE)
    deadline = monotonic() + 30
    try:
        while not ready.is_file():
            assert proc.poll() is None and monotonic() < deadline, 'WebSocket test host failed to start'
            sleep(.02)
        cfg = HostConfig(address=ready.read_text().strip(), startup_timeout=30., call_timeout=10., send_timeout=35.)
        scene = projection_scene('reference-camera', ('depth', 'seg_link'))
        world = make_world(scene, physics='reference', render='reference-camera', render_host=cfg, num_envs=3)
        try:
            initialize(world)
            pipe = world.render_pipeline
            session = pipe.renderers['reference-camera']._session
            assert session.client.timeout == cfg.call_timeout
            assert session.client.transport.send_timeout == cfg.send_timeout
            # UniEnv owns the WebSocket send deadline; Session does not wrap send.
            assert 'send' not in vars(session.client.transport)
            cam = scene.cameras[0].name
            pipe.schedule(cam, ['depth', 'seg_link'])
            result = pipe.observation(cam, ['depth', 'seg_link'])
            assert pipe._images._images[cam, 'depth'].flags.owndata
            seg_cache = pipe._images._images[cam, 'seg_link']
            assert seg_cache.flags.owndata and seg_cache.base is None
            stale = result['seg_link']
            expected = stale.copy()
            del result
            pipe.schedule(cam, ['depth'])
            seg = pipe.observation(cam, ['depth', 'seg_link'])['seg_link']
            assert np.shares_memory(seg, stale)
            assert pipe._images._images[cam, 'seg_link'] is seg_cache
            np.testing.assert_array_equal(stale, expected)
        finally:
            world.close()
    finally:
        proc.stdin.close()
        try:
            proc.wait(timeout=10.)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()
            raise
    assert proc.returncode == 0


@pytest.mark.parametrize('peer', [14, 15, 16, 17, 18, 19, 20, 21, 22, 24])
def test_render_host_rejects_other_wire_versions(peer):
    from unienv_sim import __version__
    from unienv_sim.plugins import get_backend
    from unienv_sim.remote.endpoint import WIRE_VERSION, Endpoint, MainThread

    endpoint = Endpoint(get_backend('reference-camera'), MainThread())
    assert WIRE_VERSION == 23
    with pytest.raises(RuntimeError, match=rf'Incompatible unienv-sim client .*wire {peer}.*wire 23'):
        endpoint.dispatch('open', (peer, __version__, ['render'], {}, 1, None, None, {}), {})
    assert endpoint.lease is endpoint.obj is None


@pytest.mark.parametrize("custom_hook", [False, True])
@pytest.mark.hosting
def test_hosted_fusion_preserves_intermediate_update_hooks(custom_hook, monkeypatch):
    from unienv_interface.world import WorldNode
    from unienv_sim import make_env
    from unienv_sim.nodes import ActuatorTargetNode, JointStateNode

    pytest.importorskip("mujoco")

    class Probe(WorldNode):
        pre_environment_step_priorities = post_environment_step_priorities = {0}

        def __init__(self, w, dt):
            super().__init__()
            self.world, self.name, self.update_timestep = w, "probe", dt
            self.trace = []

        def pre_environment_step(self, dt, *, priority=0):
            self.trace.append(("pre", dt, self.world.state()["arm"]["joint_pos"].copy()))

        def post_environment_step(self, dt, *, priority=0):
            self.trace.append(("post", dt, self.world.state()["arm"]["joint_pos"].copy()))

    def build(host_config):
        world = make_world(arm_scene(), physics="mujoco", num_envs=2, physics_host=host_config)
        dt = world.scene.control_dt / 2
        targets = ActuatorTargetNode(world, "targets", "arm")
        sense = JointStateNode(world, "joints", "arm")
        targets.update_timestep = sense.update_timestep = dt
        probe = Probe(world, dt)
        return world, make_env(world, [targets, sense, *([probe] if custom_hook else [])]), probe

    lhs, local, lhs_probe = build(None)
    rhs, remote, rhs_probe = build(HostConfig())
    try:
        local.reset()
        remote.reset()
        calls, original = [], rhs._call

        def call(op, *args, **kwargs):
            calls.append(op)
            return original(op, *args, **kwargs)

        monkeypatch.setattr(rhs._composed_world, "_call", call)
        assert remote._n_update_substeps == 2
        assert remote._n_world_substeps > 1
        for value in (.15, -.07, .23):
            calls.clear()
            action = np.array([[value, -.04], [.05, value]], dtype=np.float32)
            a, b = local.step(action), remote.step(action)
            assert a[-1]["control_step_elapsed_time"] == b[-1]["control_step_elapsed_time"]
            for key in a[0]:
                np.testing.assert_allclose(a[0][key], b[0][key], atol=1e-7)
            assert calls.count("control_interval") == 2
            assert "step" not in calls
            if custom_hook:
                assert calls.count("set_actuator_targets") == 2  # no target deferral across an arbitrary hook
            else:
                assert calls == ["control_interval"] * 2
        assert len(lhs_probe.trace) == len(rhs_probe.trace) == (12 if custom_hook else 0)
        for (stage_a, dt_a, data_a), (stage_b, dt_b, data_b) in zip(lhs_probe.trace, rhs_probe.trace, strict=True):
            assert (stage_a, dt_a) == (stage_b, dt_b)
            np.testing.assert_allclose(data_a, data_b, atol=1e-7)
    finally:
        local.close()
        remote.close()


@pytest.mark.hosting
def test_hosted_invalid_deferred_target_raises_before_rpc(monkeypatch):
    from unienv_sim import make_env
    from unienv_sim.nodes import ActuatorTargetNode, JointStateNode

    pytest.importorskip("mujoco")
    world = make_world(arm_scene(), physics="mujoco", num_envs=2, physics_host=HostConfig())
    env = make_env(world, [ActuatorTargetNode(world, "targets", "arm"), JointStateNode(world, "joints", "arm")])
    try:
        env.reset()
        before = world.state()["arm"]["joint_pos"].copy()
        original, calls = world._call, []

        def call(op, *args, **kwargs):
            calls.append(op)
            return original(op, *args, **kwargs)

        monkeypatch.setattr(world._composed_world, "_call", call)
        with pytest.raises(ValueError, match="finite actuator values"):
            env.step(np.full((2, 2), np.nan))
        with world.control_interval(4, world.scene.control_dt, defer_targets=True):
            for values, kwargs, message in (
                (np.zeros((1, 2)), {}, "finite actuator values"),
                (np.zeros((2, 2)), {"actuator_ids": [0, 7]}, "Invalid position actuator IDs"),
                (np.zeros((2, 2)), {"mask": np.ones(2, dtype=np.int64)}, "boolean env mask"),
            ):
                with pytest.raises(ValueError, match=message):
                    world.set_actuator_targets("arm", "position", values, **kwargs)
        assert not calls
        np.testing.assert_array_equal(world.state()["arm"]["joint_pos"], before)
        calls.clear()
        env.step(np.full((2, 2), .1))
        assert calls == ["control_interval"]
    finally:
        env.close()


def test_render_history_reset_reaches_hosted_renderer():
    from types import SimpleNamespace
    from unittest.mock import Mock

    from unienv_sim.plugins import get_backend
    from unienv_sim.remote.endpoint import Endpoint, MainThread
    from unienv_sim.remote.proxy import RemoteRenderer

    endpoint = Endpoint(get_backend("reference-camera"), MainThread())
    endpoint.roles = {"render"}
    endpoint.lease = "lease"
    endpoint.obj = SimpleNamespace(reset_render_history=Mock(return_value=None))
    proxy = RemoteRenderer.__new__(RemoteRenderer)
    proxy._session = SimpleNamespace(call=lambda op, *args, **kw: endpoint.transform(None, (op, args, kw)))
    proxy._lease = endpoint.lease
    proxy.reset_render_history()
    endpoint.obj.reset_render_history.assert_called_once_with()


@pytest.mark.parametrize('operation', ['update_scene', 'update_render_lighting'])
@pytest.mark.parametrize('capability_refusal', [False, True])
def test_render_synced_preserves_typed_refusal_from_runtime_update(operation, capability_refusal):
    from types import SimpleNamespace

    from unienv_sim.errors import SelectionError, UnsupportedError
    from unienv_sim.plugins import get_backend
    from unienv_sim.remote.documents import pack_sample
    from unienv_sim.remote.endpoint import Endpoint, MainThread
    from unienv_sim.remote.proxy import RemoteRenderer
    from unienv_sim.scene.parity import FallbackItem
    from unienv_sim.scene.sample import SceneSample

    item = FallbackItem('test.camera', 'cam', 'Refuse the proposed edit', category='refused', role='render')

    error = UnsupportedError if capability_refusal else SelectionError

    def refuse(_sample):
        raise error('runtime edit refused', items=(item,))

    def unexpected(*args, **kwargs):
        pytest.fail('host attempted to sync or draw after refusing the edit')

    endpoint = Endpoint(get_backend('reference-camera'), MainThread())
    endpoint.roles = {'render'}
    endpoint.lease = 'lease'
    endpoint.obj = SimpleNamespace(sync=unexpected, render=unexpected, **{operation: refuse})
    proxy = RemoteRenderer.__new__(RemoteRenderer)
    proxy._session = SimpleNamespace(call=lambda op, *args, **kw: endpoint.transform(None, (op, args, kw)))
    proxy._lease = endpoint.lease
    sample = pack_sample(SceneSample('reset', np.array([0], dtype=np.int64), {}))
    lighting, cameras = (None, sample) if operation == 'update_scene' else (sample, None)
    with pytest.raises(error, match='runtime edit refused') as exc:
        proxy._call('render_synced', {'cam': {'rgb': 'points'}}, None, {}, None, lighting, cameras)
    assert type(exc.value) is error
    assert exc.value.items == (item,)


@pytest.mark.hosting
def test_host_placement_is_fixed_before_scene_freeze(monkeypatch, tmp_path):
    cfg = tmp_path / 'unienv_sim.toml'
    cfg.write_text('[hosting.reference]\n')
    monkeypatch.chdir(tmp_path)
    world = make_world(SceneSpec(.02), physics='reference')
    other = tmp_path / 'other'
    other.mkdir()
    monkeypatch.chdir(other)
    try:
        assert world.hosted_physics
        initialize(world)
        assert world.hosted_physics and world._session.process.poll() is None
    finally:
        world.close()


def test_named_host_env_resolves_an_interpreter_without_activation(monkeypatch, tmp_path):
    import os
    import sys

    from unienv_sim.plugins import get_backend
    from unienv_sim.remote import launch

    spec = get_backend('reference')
    envs = tmp_path / 'envs'
    relative = 'python.exe' if os.name == 'nt' else 'bin/python'
    python = envs / 'known-host' / relative
    python.parent.mkdir(parents=True)
    python.touch()
    monkeypatch.setenv('CONDA_ENVS_PATH', str(envs))
    calls = []

    class LaunchCaptured(Exception):
        pass

    def popen(command, **kwargs):
        calls.append(command[0])
        assert tuple(command[1:5]) == ('-u', '-m', 'unienv_sim', 'host')
        assert 'env' not in kwargs
        raise LaunchCaptured

    monkeypatch.setattr(launch.subprocess, 'Popen', popen)
    default = HostConfig()
    assert default.env is None
    with pytest.raises(LaunchCaptured):
        launch.Session(spec, default)
    with pytest.raises(LaunchCaptured):
        launch.Session(spec, HostConfig(env='known-host'))
    assert calls == [sys.executable, str(python)]
    with pytest.raises(ValueError, match=r"No Python executable found for host env.*interpreter="):
        launch.Session(spec, HostConfig(env='unknown-unienv-test-host'))
    assert len(calls) == 2


@pytest.mark.hosting
def test_hosted_mujoco_rod_keeps_build_evidence_across_masked_reload():
    from unienv_sim import DeformableSpec, Rod

    pytest.importorskip('mujoco')
    scene = SceneSpec(.01, deformables=[DeformableSpec('rod', 'rod', Rod(.25, 4))])
    world = make_world(scene, physics='mujoco', num_envs=2, physics_host=HostConfig())
    try:
        initialize(world)
        before = world.build_report()['deformables']['rod']
        assert any(row['category'] == 'approximated' for row in before['fallbacks'])
        assert any(row['rule_id'] == 'deformable.rest.procedural' for row in before['fallbacks'])
        untouched = world.state()['rod']['vertex_pos'][1].copy()
        mask = np.array([True, False])
        for _ in range(2):
            world.reload(mask=mask)
            world.reload_stage2(mask=mask)
            world.after_reload(mask=mask)
            report = world.build_report()
            assert report['status'] == 'built'
            assert report['deformables']['rod'] == before
            np.testing.assert_array_equal(world.state()['rod']['vertex_pos'][1], untouched)
    finally:
        world.close()


@pytest.mark.hosting
@pytest.mark.parametrize('representation', ['rod', 'cloth'])
def test_hosted_and_local_procedural_deformable_evidence_matches(representation):
    from unienv_sim import ClothGrid, DeformableSpec, Rod

    pytest.importorskip('mujoco')
    source = Rod(.25, 4) if representation == 'rod' else ClothGrid((.2, .2), (3, 3))
    scene = SceneSpec(.01, deformables=[DeformableSpec('soft', representation, source)])
    entries = []
    for host in (None, HostConfig()):
        world = make_world(scene, physics='mujoco', physics_host=host)
        try:
            initialize(world)
            entries.append(world.build_report()['deformables']['soft'])
        finally:
            world.close()
    local, hosted = entries
    assert hosted == local
    assert any(row['rule_id'] == 'deformable.rest.procedural' for row in hosted['fallbacks'])


@pytest.mark.hosting
@pytest.mark.parametrize("kind", ["JointState", "LinkPose"])
def test_mjwarp_hosted_proprioception_uses_snapshot(kind):
    from unienv_sim.nodes import JointStateNode, LinkPoseNode

    pytest.importorskip("mujoco_warp")
    if not pytest.importorskip("torch").cuda.is_available():
        pytest.skip("MJWarp requires CUDA")
    node, kwargs = (JointStateNode, {"joints": "elbow"}) if kind == "JointState" else (
        LinkPoseNode, {"links": "tcp", "frame": "base"})
    world = initialize(make_world(arm_scene(), physics="mjwarp", num_envs=2,
                                  physics_host=HostConfig(call_timeout=240.)))
    try:
        native = node(world, "native", "arm", **kwargs)
        generic = node(world, "generic", "arm", impl="generic", **kwargs)
        assert type(native) is not type(generic)
        native.after_reload()
        generic.after_reload()
        for _ in range(2):
            expected = generic.get_observation()
            actual = native.get_observation()
            assert actual.keys() == expected.keys()
            for field in expected:
                np.testing.assert_array_equal(actual[field], expected[field])
            world.step()
    finally:
        world.close()
