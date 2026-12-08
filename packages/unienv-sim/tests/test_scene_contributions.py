import json

import pytest
from unienv_sim import (
    Asset,
    AssetIR,
    CameraSpec,
    Intrinsics,
    NativeElement,
    ObjectSpec,
    PhysicsSpec,
    SceneOpenError,
    SceneSpec,
    make_env,
    make_world,
)
from unienv_sim.assets.ir import Link
from unienv_sim.conformance.scenes import initialize
from unienv_sim.nodes import CameraNode


def test_edits_provenance_and_lazy_observation_space():
    world = make_world(SceneSpec(.02), physics="reference")
    node = CameraNode(world, "view", "cam")
    with pytest.raises(SceneOpenError, match="scene is still open"):
        _ = node.observation_space
    with pytest.raises(SceneOpenError, match="scene is still open"):
        _ = world.state_space
    camera = CameraSpec("cam", (8, 6), Intrinsics(6, 6, 4, 3))
    world.scene.add_camera(camera, owner=node)
    with pytest.raises(ValueError, match="cam.*second.*view"):
        world.scene.add_camera(camera, owner="second")
    camera.resolution = (10, 10)
    assert world.scene.cameras[0].resolution == (8, 6)
    world.scene.replace(camera, owner="second")
    block = ObjectSpec("block", Asset(AssetIR("block", "block", (Link("block"),))))
    world.scene.add_object(block, owner="second")
    world.scene.remove("block", owner=node)
    world.scene.set_physics(PhysicsSpec(gravity=(0., 0., -1.)), owner=node)
    env = make_env(world, [node])
    try:
        assert env.observation_space["rgb"].shape == (1, 10, 10, 3)
        assert world.scene_frozen
        assert not world.scene.objects
        assert world.scene.owners["cam"] == "second"
        assert world.scene.owners["_physics"] == "view"
        with pytest.raises(RuntimeError, match="view.*cam.*second"):
            world.scene.remove("cam", owner=node)
        saved = json.loads(json.dumps(world.scene.to_dict(), allow_nan=False))
        assert SceneSpec.from_dict(saved).owners == world.scene.owners
    finally:
        env.close()


def test_failed_freeze_is_repairable_and_first_reload_freezes():
    world = make_world(SceneSpec(.02), physics="reference")
    camera = CameraSpec("illegal/name", (8, 6), Intrinsics(6, 6, 4, 3))
    world.scene.add(camera, owner="task")
    with pytest.raises(ValueError, match="Invalid camera key"):
        world.freeze_scene()
    assert not world.scene.frozen
    world.scene.remove(camera.name, owner="task")
    initialize(world)
    assert world.scene.frozen
    world.close()


def test_bind_on_freeze_is_deferred_and_runs_once():
    world = make_world(SceneSpec(.02), physics="reference")
    seen = []
    world.bind_on_freeze(seen.append)
    try:
        assert seen == []
        assert not world.scene_frozen
        world.freeze_scene()
        assert len(seen) == 1 and seen[0].backend_name == "reference"
        world.freeze_scene()
        assert len(seen) == 1
        world.bind_on_freeze(seen.append)
        assert seen[0] is seen[1]
    finally:
        world.close()


def test_native_escape_hatch_and_nonmatching_elements():
    world = make_world(SceneSpec(.02, native_elements=(NativeElement("other", "somewhere", "test"),)),
                       physics="reference")
    assert SceneSpec.from_dict(world.scene.to_dict()).native_elements[0].backend == "somewhere"
    calls = []

    def add(context, element):
        calls.append(context.owner)
        return (element.name, element.data["payload"])

    world.scene.add(NativeElement("local", "reference:physics", "anything", {"payload": 2}, callback=add), owner="task")
    with pytest.raises(TypeError, match="local.*non-recordable"):
        world.scene.to_dict()
    initialize(world)
    assert world.native_element("local") == ("local", 2)
    with pytest.raises(KeyError, match="ignored"):
        world.native_element("other")
    report = world.build_report()["native_elements"]
    assert report["other"]["status"] == "ignored"
    assert report["local"]["status"] == "built" and not report["local"]["recordable"]
    initialize(world)
    assert calls == ["task", "task"]
    world.close()


def test_restore_recreates_owned_sensor_elements_without_leaving_foreign_ones():
    from unienv_sim.nodes import RangeNode, sensor_from_config

    world = make_world(SceneSpec(.02), physics="reference")
    world.scene.add(NativeElement("_sensor_726179_range", "mujoco:physics", "collision_range"), owner="ray")
    world.scene.add(NativeElement("_sensor_726179_other", "genesis", "anything"), owner="other")
    node = sensor_from_config(world, "ray", {"kind": "Range", "config": {"mount": ["eye", "eye"]}})
    assert isinstance(node, RangeNode)
    assert [element.name for element in world.scene.native_elements] == ["_sensor_726179_other"]
    world.close()


def test_component_runtime_fields_are_shared_with_the_backend():
    world = initialize(make_world(SceneSpec(.02), physics="reference"))
    try:
        native = world.native  # the reference backend exposes the implementation itself
        world._component_enabled = True
        assert native._component_enabled
        native._component_enabled = False
        assert world._component_enabled is False
        del world._component_enabled
        assert not hasattr(native, "_component_enabled")
    finally:
        world.close()


def test_task_contributes_before_freeze_and_resets_episode_clock_on_reload():
    import numpy as np
    from unienv_sim.nodes import TaskNode, TaskSignals

    class Task(TaskNode):
        def __init__(self, world):
            super().__init__(world, "task", max_episode_steps=2)
            self.world.scene.add_object(ObjectSpec("target", Asset(AssetIR("target", "base", (Link("base"),)))),
                                        owner=self)

        def evaluate(self, state):
            flags = np.zeros(self.world.batch_size, dtype=bool)
            return TaskSignals(np.ones_like(state["target"]["root_pose"][:, 0]), flags, flags)

    world = make_world(SceneSpec(.02), physics="reference", num_envs=2)
    task = Task(world)
    env = make_env(world, [task])
    try:
        assert world.scene.owners["target"] == "task"
        _, _, info = env.reset()
        assert not info["success"].any()
        env.step(None)
        assert not task.get_truncation().any()
        env.step(None)
        assert task.get_truncation().all()
        env.reload()
        assert not task.get_truncation().any()
    finally:
        env.close()


def test_native_payload_validation_and_unknown_kind_are_actionable():
    with pytest.raises(TypeError, match="bad_payload.*plain JSON"):
        NativeElement("bad_payload", "reference", "x", {"invalid": float("nan")})
    with pytest.raises(ValueError, match="bad_selector.*invalid backend selector"):
        NativeElement("bad_selector", "reference/physics", "x")
    world = make_world(SceneSpec(.02), physics="reference")
    try:
        world.scene.add(NativeElement("unknown", "reference:physics", "not_registered"), owner="task")
        with pytest.raises(ValueError, match="unknown.*task.*reference.*no handler.*not_registered"):
            world.freeze_scene()
        assert not world.scene_frozen
    finally:
        world.close()


def test_selected_backend_handler_reports_invalid_data_with_owner():
    from unienv_sim.conformance.scenes import arm_scene

    pytest.importorskip("mujoco")
    world = make_world(arm_scene(), physics="mujoco")
    try:
        world.scene.add(NativeElement("broken_encoder", "mujoco", "sensor", {
            "type": "jointpos", "joint": ["arm", "missing_joint"],
        }), owner="instrumentation")
        world.freeze_scene()
        with pytest.raises(RuntimeError, match="available only after"):
            world.native_element("broken_encoder")
        with pytest.raises(ValueError, match="broken_encoder.*instrumentation.*missing_joint.*arm"):
            initialize(world)
    finally:
        world.close()


def test_split_render_native_element_stops_at_freeze():
    from unienv_sim import CameraSpec, Intrinsics

    world = make_world(SceneSpec(.02, cameras=[CameraSpec("cam", (16, 16), Intrinsics(8, 8, 8, 8),
                                                         outputs={"rgb": "reference-camera"})]), physics="reference")
    world.scene.add(NativeElement("post", "reference-camera:render", "custom", {}), owner="task")
    with pytest.raises(ValueError, match="Native element 'post'.*owner 'task'.*split render builds"):
        world.freeze_scene()


def test_typed_scene_edits_register_elements_and_owners():
    from unienv_sim.scene import (
        ClothGrid,
        DeformableSpec,
        Lighting,
        ObjectSlot,
        RenderSpec,
        RobotSpec,
        SplatSpec,
    )
    from unienv_sim.scene.contributions import SceneContributions

    scene = SceneContributions(SceneSpec(.02))
    asset = Asset(AssetIR("block", "block", (Link("block"),)))
    lighting, render = Lighting(lights=()), RenderSpec(backends={"reference": {"test": True}})
    scene.set_lighting(lighting, owner="task")
    scene.set_render(render, owner="task")
    assert scene.lighting == lighting and scene.render == render
    assert scene.owners["_lighting"] == scene.owners["_render"] == "task"
    for suffix, group, element in (
        ("robot", "robots", RobotSpec("arm", asset)),
        ("slot", "slots", ObjectSlot("target", (ObjectSpec("block", asset),))),
        ("deformable", "deformables", DeformableSpec("cloth", "cloth", ClothGrid((1., 1.), (2, 2)))),
        ("splat", "splats", SplatSpec("splat", "splat.ply")),
        ("native_element", "native_elements", NativeElement("native", "reference", "test")),
    ):
        getattr(scene, f"add_{suffix}")(element, owner="task")
        assert getattr(scene, group)[0].name == element.name
        assert scene.owners[element.name] == "task"
