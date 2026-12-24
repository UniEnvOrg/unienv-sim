"""Backend-specific CUDA tests; the shared suite owns simulator-independent checks."""

from dataclasses import replace
import importlib.util
import sys
import subprocess

import numpy as np
from PIL import Image
import pytest
import torch

from unienv_sim import CameraSpec, Intrinsics, Background, Lighting, ObjectSpec, Pose, SceneSpec, Uniform, make_world
from unienv_sim.scene.spec import SplatSpec
from unienv_sim.conformance.helpers import gaussian_ply_header
from unienv_sim.conformance.scenes import arm_scene, asset, contact_scene, initialize
from unienv_sim.nodes import JointStateNode, LinkPoseNode
from unienv_sim.plugins import resolve_component
from unienv_sim.world.segmentation import SEG_OUTPUTS

needs_gpu = pytest.mark.skipif(not torch.cuda.is_available() or importlib.util.find_spec("mujoco_warp") is None,
                                reason="requires CUDA and the mjwarp[sim] dependencies")


def test_spec_discovery_does_not_import_simulator():
    subprocess.run([sys.executable, "-c", "import sys; from unienv_sim_mjwarp.spec import BACKEND; "
                    "assert BACKEND.families == ('mujoco',); "
                    "assert not {'mujoco', 'mujoco_warp', 'warp'} & sys.modules.keys()"], check=True)


@pytest.mark.parametrize("module, explicit", [("world", None), ("render", None), ("world", "glfw")])
def test_runtime_selects_gl_before_warp_import(module, explicit):
    if importlib.util.find_spec("mujoco_warp") is None:
        pytest.skip("requires mjwarp[sim]")
    subprocess.run([sys.executable, "-c", f"""
import importlib
import os
os.environ.pop('MUJOCO_GL', None)
os.environ.pop('PYOPENGL_PLATFORM', None)
if {explicit!r} is not None:
    os.environ['MUJOCO_GL'] = {explicit!r}
importlib.import_module('unienv_sim_mjwarp.' + {module!r})
from mujoco import GLContext
assert GLContext.__module__ == 'mujoco.' + {explicit or 'egl'!r}
"""], check=True, timeout=60)


@needs_gpu
@pytest.mark.parametrize("debug,explicit", [(True, None), (False, None), (True, False), (False, True)])
def test_world_debug_action_and_solver_checks(debug, explicit):
    from unienv_sim import make_env
    from unienv_sim.nodes import ActuatorTargetNode

    adapter = {} if explicit is None else {"debug_checks": explicit}
    world = make_world(arm_scene(), physics="mjwarp", debug=debug, options={"adapter": adapter})
    node = ActuatorTargetNode(world, "drive", "arm")
    with make_env(world, [node]) as env:
        env.reset()
        assert world._debug_checks is (debug if explicit is None else explicit)
        action = torch.full(node.action_space.shape, torch.nan, device=world.device)
        if debug:
            with pytest.raises(ValueError, match="Expected finite action values"):
                env.step(action)
        else:
            node.set_next_action(action)
            node.pre_environment_step(.02)


@needs_gpu
@pytest.mark.parametrize("enabled", [True, False])
def test_capture_defers_automatic_gc_and_restores_caller_state(enabled):
    import gc
    from unienv_sim_mjwarp.device import Cuda

    cuda = Cuda()
    cuda._init_cuda("cuda")
    original = gc.isenabled()

    def record():
        assert cuda._capture_stream.is_capturing
        assert not gc.isenabled()

    def fail():
        record()
        raise RuntimeError("capture body failed")

    try:
        (gc.enable if enabled else gc.disable)()
        with pytest.raises(RuntimeError, match="capture body failed"):
            cuda._capture(fail)
        assert gc.isenabled() is enabled
        cuda._capture(record)
        assert gc.isenabled() is enabled
    finally:
        (gc.enable if original else gc.disable)()


@needs_gpu
def test_graphs_and_native_views_on_nondefault_torch_stream():
    import warp as wp

    stream = torch.cuda.Stream()
    with torch.cuda.stream(stream):
        world = initialize(make_world(arm_scene(), physics="mjwarp", num_envs=3, options={"adapter": {"substeps": 2}}))
        try:
            _, data = world.native
            assert world.tensor("qpos").data_ptr() == data.qpos.ptr
            assert all(isinstance(world._graphs[name], wp.Graph) for name in ("step", "reset", "pose"))
            world.step()
            world.step()
            world.reset(mask=torch.tensor([True, False, True], device=world.device))
            torch.testing.assert_close(world.tensor("time"), torch.tensor([0., .008, 0.], device=world.device))
            assert world.state()["arm"]["joint_pos"].is_cuda
        finally:
            world.close()


@needs_gpu
def test_deferred_step_graph_captures_once_per_build_without_advancing_time():
    import warp as wp

    stream = torch.cuda.Stream()
    with torch.cuda.stream(stream):
        world = initialize(make_world(arm_scene(), physics="mjwarp", num_envs=2,
                                      options={"adapter": {"substeps": 2, "defer_step_graph": True}}))
        try:
            for _ in range(2):
                assert set(world._graphs) == {"pose", "reset"}
                world.reset(mask=torch.tensor([True, False], device=world.device))
                torch.testing.assert_close(world.tensor("time"), torch.zeros(2, device=world.device))
                world.step()
                step = world._graphs["step"]
                assert isinstance(step, wp.Graph)
                torch.testing.assert_close(world.tensor("time"), torch.full((2,), world.world_timestep, device=world.device))
                world.step()
                assert world._graphs["step"] is step
                initialize(world)
        finally:
            world.close()


@needs_gpu
def test_per_world_mass_updates_inertia_and_changes_dynamics():
    scene = contact_scene()
    scene.objects = [scene.objects[0], replace(scene.objects[1], mass=Uniform(1., 3.))]
    world = initialize(make_world(scene, physics="mjwarp", num_envs=4, seed=4,
                                  options={"runtime_body_properties": True}))
    try:
        prop = resolve_component("mjwarp", "BodyProperties")(world, "props")
        before = prop.get("box", "mass").clone()
        bid = world.index["box"].native_body_ids[0]
        model, _ = world.native
        import warp as wp
        inertia = wp.to_torch(model.body_inertia)[:, bid].clone()
        assert before.unique().numel() == 4
        mask = torch.tensor([False, True, False, True], device=world.device)
        prop.set("box", "mass", [[2.], [4.]], mask)
        after = prop.get("box", "mass")
        torch.testing.assert_close(after[~mask], before[~mask])
        torch.testing.assert_close(wp.to_torch(model.body_inertia)[:, bid], inertia * (after / before))
        prop.set("box", "friction", [[.22], [.8]], mask)
        prop.set("box", "restitution", [[.15], [.4]], mask)
        torch.testing.assert_close(prop.get("box", "friction", mask), torch.tensor([[.22], [.8]], device=world.device))
        torch.testing.assert_close(prop.get("box", "restitution", mask), torch.tensor([[.15], [.4]], device=world.device))
        world.tensor("xfrc_applied")[:, bid, 0] = 12.
        world.step()
        v = world.state()["box"]["root_twist"][:, 0]
        torch.testing.assert_close(v, 12 * world.world_timestep / after[:, 0], rtol=5e-4, atol=1e-6)
        world.reset(mask=mask)
        torch.testing.assert_close(prop.get("box", "mass")[~mask], before[~mask])
    finally:
        world.close()


@needs_gpu
def test_overrides_match_generic_without_snapshot(monkeypatch):
    from unienv_sim.nodes.fusion import FusionPolicy, fusion_policy

    world = initialize(make_world(arm_scene(), physics="mjwarp", num_envs=8))
    try:
        pairs = [(JointStateNode(world, "j", "arm", joints="elbow"),
                  JointStateNode(world, "j", "arm", joints="elbow", impl="generic")),
                 (LinkPoseNode(world, "p", "arm", "tcp", frame="base"),
                  LinkPoseNode(world, "p", "arm", "tcp", frame="base", impl="generic"))]
        world.set_actuator_targets("arm", "position", [[.3, -.4]]*8)
        for _ in range(7):
            world.step()
        for native, generic in pairs:
            assert type(native) is not type(generic)
            assert fusion_policy(native) == fusion_policy(generic) == FusionPolicy(True, True)
            native.after_reload()
            generic.after_reload()
            expected = generic.get_observation()
            with monkeypatch.context() as patch:
                def forbidden(*args, **kwargs):
                    pytest.fail("native observations must not read the full world state")
                patch.setattr(world, "state", forbidden)
                torch.testing.assert_close(native.get_observation(), expected)
        assert world._cached is not None
    finally:
        world.close()


def camera(outputs):
    return CameraSpec("camera", (32, 24), Intrinsics(24., 24., 15.5, 11.5), outputs=dict.fromkeys(outputs))


@needs_gpu
def test_skybox_is_visible_in_an_empty_scene(tmp_path):
    path = tmp_path / "sky.png"
    Image.new("RGB", (16, 8), (38, 116, 201)).save(path)
    scene = SceneSpec(.02, cameras=[camera({"rgb", "depth", "seg_link"})], lighting=Lighting(background=Background(texture=str(path), intensity=1.2*2**9), dome=None, lights=()))
    w = initialize(make_world(scene, physics="mjwarp", num_envs=2))
    try:
        frame = w.render_pipeline.render(["camera"], [False, True])["camera"]
        np.testing.assert_allclose(frame["rgb"].cpu().numpy()[0, 12, 16], [38, 116, 201], atol=3.)
        assert torch.all(frame["depth"] == scene.cameras[0].far)
        assert not frame["seg_link"].any()
    finally:
        w.close()


@needs_gpu
@pytest.mark.parametrize("as_backdrop", [False, True])
def test_native_splats_rgb_and_optical_depth(tmp_path, as_backdrop):
    from unienv_sim import Alternative, Alternatives, SplatBackdrop
    columns = "x y z scale_0 scale_1 scale_2 rot_0 rot_1 rot_2 rot_3 f_dc_0 f_dc_1 f_dc_2 opacity f_rest_0".split()
    path = tmp_path / "cloud.ply"
    path.write_text(gaussian_ply_header(columns, 3) + "".join(
                        f"0 0 {z} -1.8 -1.8 -3 1 0 0 0 1.77245 -1.77245 -1.77245 8 0.25\n"
                        for z in (0., .01, .02)))
    cloud = SplatSpec("cloud", str(path), pose=Pose((0, 0, 1.8)))
    scene = SceneSpec(.02, cameras=[camera({"rgb", "depth"})],
                      splats=[] if as_backdrop else [cloud],
                      backdrop=Alternatives(Alternative(0, SplatBackdrop(cloud), "cloud")) if as_backdrop else None)
    w = initialize(make_world(scene, physics="mjwarp", num_envs=2))
    try:
        result = w.render_pipeline.render(["camera"], [True, False])["camera"]
        metadata = w.render_pipeline.output_metadata("camera", "rgb")
        item, = [row for row in metadata["fallbacks"] if row["rule_id"] == "output.mjwarp.splat.dc"]
        assert item["category"] == "approximated" and item["subject"] == ("_backdrop" if as_backdrop else "cloud")
        report = w.build_report()
        assert report["version"] == 5
        assert item in report["render_fallbacks"]["mjwarp.raytrace"]
        assert report["render_fallbacks"]["mjwarp.raytrace"] == [row for row in report["fallbacks"]
            if row["role"] == "render" and row["consumer"] == "mjwarp.raytrace"]
        assert result["rgb"][0, 12, 16, 0].item() > 200
        assert result["rgb"][0, 12, 16, 1].item() < 10
        assert result["depth"][0, 12, 16].item() == pytest.approx(1.8, abs=.16)
        metadata = w.render_pipeline.output_metadata("camera", "rgb")
        assert metadata["includes_splats"]
        if as_backdrop:
            assert metadata["backdrop"]["option"] == "cloud"
    finally:
        w.close()


@needs_gpu
def test_camera_clip_planes_change_visibility_per_camera():
    # A foreground box lies entirely in front of one camera's near plane;
    # it must not hide the target behind it. The third camera clips both.
    cams = [replace(camera({"rgb", "depth", "seg_link"}), name=name, near=near, far=far)
            for name, near, far in (("a", .01, 2.), ("b", .5, 2.), ("c", .5, .7))]
    scene = SceneSpec(.02, cameras=cams,
        objects=[ObjectSpec(name, asset("box.urdf"), fixed=True, pose=Pose((0, 0, z)))
                 for name, z in (("front", .28), ("target", 1.3))])
    w = initialize(make_world(scene, physics="mjwarp", num_envs=3))
    try:
        frames = w.render_pipeline.render(["c", "a", "b"], [True, False, True])
        labels = w.render_pipeline.segmentation_labels("a", "link")
        assert labels[frames["a"]["seg_link"][0, 12, 16].item()] == "front/box"
        assert labels[frames["b"]["seg_link"][0, 12, 16].item()] == "target/box"
        assert frames["b"]["depth"][1, 12, 16].item() == pytest.approx(1.21, abs=2e-5)
        assert not frames["c"]["seg_link"].any()
        assert torch.all(frames["c"]["depth"] == .7)
    finally:
        w.close()


@needs_gpu
def test_cpu_gpu_state_transfer_and_split_renderer():
    from unienv_sim.plugins import get_backend
    from unienv_sim.state import check_compatible, select

    try:
        get_backend("mujoco")
    except KeyError:
        pytest.skip("CPU MuJoCo plugin not installed")
    scene = arm_scene()
    scene.cameras = [camera({"rgb", "depth"})]
    cpu = initialize(make_world(scene, physics="mujoco", num_envs=2))
    gpu = initialize(make_world(scene, physics="mjwarp", render="mujoco", num_envs=2))
    try:
        assert check_compatible(gpu.state_space, cpu.state_space).ok
        assert check_compatible(cpu.state_space, gpu.state_space).ok
        gpu.write_state({"arm": {"joint_pos": [[.5, -.7]]}}, [False, True])
        mask = torch.tensor([False, True], device=gpu.device)
        cpu.write_state(select(gpu.state(mask=mask)), mask=mask)
        np.testing.assert_allclose(cpu.state()["arm"]["joint_pos"][1], [.5, -.7])
        np.testing.assert_array_equal(cpu.state()["arm"]["joint_pos"][0], [0, np.float32(.15)])
        assert gpu.render_pipeline.render(["camera"], mask)["camera"]["rgb"].shape == (1, 24, 32, 3)
    finally:
        gpu.close()
        cpu.close()


@needs_gpu
@pytest.mark.parametrize("role", ["rgb", "rgba"])
def test_native_material_samples_authored_texture(tmp_path, role):
    from unienv_sim import Asset

    path = tmp_path / "textured.xml"
    path.write_text(f'''<mujoco model="textured cube">
      <asset>
        <texture name="check" type="2d" builtin="checker" rgb1="1 0 0" rgb2="0 1 0" width="32" height="32"/>
        <material name="mat" texrepeat="2 2"><layer texture="check" role="{role}"/></material>
      </asset>
      <worldbody><body name="box"><geom type="box" size=".5 .5 .1" material="mat"/></body></worldbody>
    </mujoco>''')
    scene = SceneSpec(.02, cameras=[camera({"rgb", "seg_link"})],
                      objects=[ObjectSpec("cube", Asset.load({"*": path}), fixed=True, pose=Pose((0, 0, 1.)))])
    w = initialize(make_world(scene, physics="mjwarp"))
    try:
        frame = w.render_pipeline.render(["camera"])["camera"]
        pixels = frame["rgb"][frame["seg_link"] != 0].to(torch.int16)
        # Distinguish genuine red/green texels from any single base color.
        assert (pixels[:, 0] - pixels[:, 1]).amax() > 60
        assert (pixels[:, 1] - pixels[:, 0]).amax() > 60
    finally:
        w.close()


@needs_gpu
def test_parked_choices_are_frozen_across_substeps():
    from unienv_sim import ObjectSlot

    box = asset("box.urdf")
    scene = SceneSpec(.02, objects=[ObjectSpec("floor", asset("floor.xml"), fixed=True)],
                      slots=[ObjectSlot("slot", [ObjectSpec("a", box, Pose((0, 0, .8))),
                                                 ObjectSpec("b", box, Pose((0, 0, .6)))], mode="park", p=[1, 0])])
    w = initialize(make_world(scene, physics="mjwarp", num_envs=3, options={"adapter": {"substeps": 2}}))
    try:
        w.write_state({"slot": {"choice": [1]}}, mask=[False, True, False])
        for part in w._slots["slot"]:
            inactive = ~part.active
            before = w.tensor("qpos")[inactive, part.qroot:part.qroot+7].clone()
            for _ in range(5):
                w.step()
            torch.testing.assert_close(w.tensor("qpos")[inactive, part.qroot:part.qroot+7], before, rtol=0, atol=0)
            assert not w.tensor("qvel")[inactive, part.vroot:part.vroot+6].any()
        assert w.state()["slot"]["choice"].tolist() == [0, 1, 0]
        assert (w.state()["slot"]["root_pose"][:, 2] < 1).all()
    finally:
        w.close()


@needs_gpu
def test_batched_park_masked_writes_and_checkpoint():
    from unienv_sim import ObjectSlot
    from unienv_sim.conformance.test_checkpoint import _assert_tree

    boxes = [ObjectSpec(name, asset("box.urdf"), pose=Pose((0., 0., 1.))) for name in ("a", "b", "c")]
    scene = SceneSpec(.002, slots=[ObjectSlot("slot", boxes, mode="park", allow_empty=True, p=[1, 0, 0])])
    w = initialize(make_world(scene, physics="mjwarp", num_envs=3, render=False))
    try:
        middle = np.array([False, True, False])
        twist = [[1., 2., 3., 4., 5., 6.]]
        w.write_state({"slot": {"root_twist": twist}}, middle)
        w.write_state({"slot": {"root_pose": [[0., .1, 1., .3, .4, .5, .6]]}}, middle)
        torch.testing.assert_close(w.state(middle)["slot"]["root_twist"].cpu(), torch.tensor(twist))
        for _ in range(3):
            w.step()
            snapshot = w.state()["slot"]  # exercise state graph replay
        w.write_state({"slot": {"choice": [-1, 2, 1]}})
        switched = w.state()["slot"]
        assert switched["choice"].tolist() == [-1, 2, 1]
        assert snapshot["choice"].tolist() == [0, 0, 0]
        assert switched["root_pose"][0].tolist() == [0., 0., 0., 1., 0., 0., 0.]
        torch.testing.assert_close(switched["root_twist"][1:], snapshot["root_twist"][1:])
        first, _, third = w._slots["slot"]
        assert torch.equal(first.values["root_twist"], snapshot["root_twist"])
        assert torch.equal(third.values["root_pose"][1], snapshot["root_pose"][1])
        saved = w.state(middle, include_native=True)
        w.reset(mask=middle)
        w.write_state({"slot": {"choice": [1]}}, middle)
        other = w.state(~middle, include_native=True)
        w.write_state(saved, middle)
        _assert_tree(w.state(~middle, include_native=True), other)
        _assert_tree(w.state(middle, include_native=True), saved)
        w.step()
        assert w.state()["slot"]["choice"].tolist() == [-1, 2, 1]
    finally:
        w.close()


@needs_gpu
def test_masked_park_switch_restores_rgb_and_link_labels(tmp_path):
    from unienv_sim import ObjectSlot
    from unienv_sim.conformance.scenes import host

    # Exercise both visibility tables: geom alpha and material alpha.
    red, green = tmp_path / "red.xml", tmp_path / "green.xml"
    red.write_text('''<mujoco><worldbody><body name="red">
        <geom name="box" type="box" size=".2 .2 .1" rgba="1 0 0 1"/>
        </body></worldbody></mujoco>''')
    green.write_text('''<mujoco><asset><material name="paint" rgba="0 1 0 1"/></asset>
        <worldbody><body name="green"><geom name="box" type="box" size=".2 .2 .2" material="paint"/>
        </body></worldbody></mujoco>''')
    slot = ObjectSlot("item", [ObjectSpec("a", str(red)), ObjectSpec("b", str(green))], p=[1., 0.],
                      mode="park", pose=Pose((0., 0., 1.)))
    scene = SceneSpec(.02, cameras=[camera({"rgb", "seg_link"})], slots=[slot])
    w = initialize(make_world(scene, physics="mjwarp", render="mjwarp", num_envs=2))
    try:
        labels = {}
        for choice in (0, 1, 0, 1):
            w.write_state({"item": {"choice": [choice]}}, mask=[False, True])
            frame = w.render_pipeline.render(["camera"])["camera"]
            for row, i in enumerate((0, choice)):
                rgb = host(frame["rgb"])[row, 12, 16]
                assert rgb[i] > rgb[1-i]
                label = int(host(frame["seg_link"])[row, 12, 16])
                assert label > 0 and labels.setdefault(i, label) == label
        assert labels[0] != labels[1]
    finally:
        w.close()


@needs_gpu
def test_parked_choices_filter_contacts_per_row(tmp_path):
    from unienv_sim import ObjectSlot
    import warp as wp

    # A downward-facing native plane penetrates the old parking positions.
    # Also deliberately park a choice on top of the *active* choice.
    ceiling = tmp_path / 'ceiling.xml'
    ceiling.write_text('<mujoco><worldbody><geom name="ceiling" type="plane" '
                       'pos="0 0 1" quat="0 1 0 0" size="0 0 .1"/></worldbody></mujoco>')
    box = asset('box.urdf')
    w = initialize(make_world(SceneSpec(.002, objects=[ObjectSpec('ceiling', str(ceiling), fixed=True)],
        slots=[ObjectSlot('slot', [ObjectSpec(name, box, Pose((0, 0, .95))) for name in ('a', 'b')],
                          mode='park', p=[1, 0])]), physics='mjwarp', num_envs=3))
    try:
        m, d = w.native
        wp.synchronize()
        original = w.state(include_native=True)
        both = torch.tensor([[0, 0, .95, 1, 0, 0, 0]] * 2, device=w.device)
        w.park_slot_choice('slot', 1, both, [True, False, True])
        w.write_state({'slot': {'choice': [1]}}, mask=[False, True, False])
        w.step()
        wp.synchronize()
        n = int(wp.to_torch(d.nacon)[0])
        geoms = wp.to_torch(d.contact.geom)[:n].cpu().numpy()
        worlds = wp.to_torch(d.contact.worldid)[:n].cpu().numpy()
        for row, active in enumerate((0, 1, 0)):
            mine = geoms[worlds == row]
            assert len(mine) > 0, (row, geoms, worlds)
            assert np.isin(mine, w._slots['slot'][active].gids).any()
            assert not np.isin(mine, w._slots['slot'][1-active].gids).any()
        # The pin graph sees custom parking; a same-choice write restores the
        # default only for rows in the mask, even if this choice stays parked.
        p = w._slots['slot'][1]
        q = w.tensor('qpos')[:, p.qroot:p.qroot+7]
        assert torch.equal(q[[0, 2]], both)
        w.write_state({'slot': {'choice': [0]}}, mask=[True, False, False])
        w.step()
        assert torch.equal(q[0], p.parking[0])
        assert torch.equal(q[2], both[1])
        after = wp.to_torch(m.geom_margin).clone()
        w.write_state({'slot': {'choice': [0]}}, mask=[False, True, False])
        w.write_state(original)
        torch.testing.assert_close(wp.to_torch(m.geom_margin)[0], after[0], rtol=0, atol=0)
        torch.testing.assert_close(wp.to_torch(m.geom_margin)[1], after[0], rtol=0, atol=0)
    finally:
        w.close()


@pytest.mark.parametrize("physics", ["mjwarp", "reference"])
@pytest.mark.parametrize("output", sorted(SEG_OUTPUTS))
def test_splats_with_segmentation_fail_instead_of_returning_rigid_ids(physics, output):
    scene = SceneSpec(.02, cameras=[camera({"rgb", "depth", output})],
                      splats=[SplatSpec("cloud", "unused.ply")])
    with pytest.raises(ValueError, match="mjwarp.*segmentation.*Gaussian splats.*cannot label splats"):
        make_world(scene, physics=physics, render="mjwarp").freeze_scene()


@needs_gpu
def test_dense_state_matches_masked_reads_and_preserves_snapshots():
    scene = replace(contact_scene(), robots=arm_scene().robots)
    world = initialize(make_world(scene, physics="mjwarp", num_envs=3))
    try:
        snapshots = []
        for angle in (.1, .3, -.5, -.2):
            world.set_actuator_targets("arm", "position", [[angle, .1]] * 3)
            world.step()
            actual = world.state()
            expected = world.state(mask=np.ones(3, bool))
            snapshots.append((actual, expected))
        assert world._composed_world._state_graphs["state"]
        assert not torch.equal(snapshots[0][0]["box"]["root_pose"], snapshots[-1][0]["box"]["root_pose"])
        for actual, expected in snapshots:
            torch.testing.assert_close(actual, expected, rtol=0, atol=0, equal_nan=True)
    finally:
        world.close()


@needs_gpu
def test_dense_render_transforms_follow_motion_and_calibration():
    camera = CameraSpec("side", (96, 96), Intrinsics(90., 90., 48., 48.),
                        pose=Pose((0., 0., 1.5), (0., 1., 0., 0.)), runtime_control=True,
                        outputs={"rgb": "mjwarp.raytrace"})
    scene = replace(arm_scene(), cameras=[camera, replace(camera, name="wrist", mount=("arm", "lower"))])
    world = initialize(make_world(scene, physics="mjwarp", num_envs=2))
    try:
        renderer, pipe = world._composed_world, world.render_pipeline

        def check():
            actual = pipe.render(["side", "wrist"])
            renderer._invalidate_render_transforms()
            eager = pipe.render(["side", "wrist"], mask=np.ones(2, bool))
            for name in actual:
                assert torch.equal(actual[name]["rgb"], eager[name]["rgb"])
            return actual["side"]["rgb"].clone()

        frames = []
        for angle in (0., .3, .6, .9):
            world.write_state({"arm": {"joint_pos": [[angle, -.3], [-angle, .3]]}})
            world.step()
            frames.append(check())
        assert not torch.equal(frames[-2], frames[-1])
        assert renderer._transform_graphs and all(renderer._transform_graphs.values())
        pipe.set_camera_pose("side", Pose((.25, 0., 1.5), (0., 1., 0., 0.)))
        assert not torch.equal(check(), frames[-1])
        assert not any(renderer._transform_graphs.values())

        # Keep all allocations alive so the allocator cannot recycle addresses.
        poses = [renderer._camera_pose_samples["side"].clone() for _ in range(20)]
        for i, pose in enumerate(poses):
            pose[:, 0] = .01 * i
            renderer._camera_pose_samples["side"] = pose
            renderer._invalidate_render_transforms()
            check()
            assert len(renderer._transform_graphs) <= 16
    finally:
        world.close()


@needs_gpu
def test_static_render_reuses_transforms_and_power_of_two_mask_contexts(monkeypatch):
    from unienv_sim.conformance.helpers import projection_scene

    world = initialize(make_world(projection_scene("mjwarp.raytrace", ["rgb", "depth", "seg_visual"]),
                                  physics="mjwarp", num_envs=8))
    try:
        renderer = world._composed_world
        requests = {"camera": dict.fromkeys(("rgb", "depth", "seg_visual"), "raytrace")}
        full = renderer.render(requests)["camera"]
        update = renderer._update_transforms
        calls = []

        def spy(*args):
            calls.append(args)
            return update(*args)

        monkeypatch.setattr(renderer, "_update_transforms", spy)
        for _ in range(2):
            for n in range(1, 6):
                mask = np.arange(8) >= 8 - n
                packed = renderer.render(requests, mask)["camera"]
                for key in full:
                    assert torch.equal(packed[key], full[key][-n:])
        assert not calls
        assert len({id(entry) for entry in renderer._contexts.values()}) == 4
        world.step()
        renderer.render(requests)
        assert len(calls) == 1
    finally:
        world.close()


@needs_gpu
def test_phong_material_factors_change_pixels_and_report_mapping():
    from unienv_sim import Asset, DistantLight
    from unienv_sim.assets import AssetIR, Box, Link, PBRMaterial, VisualGeom
    from unienv_sim.conformance.helpers import lighting_camera

    baseline = PBRMaterial(base_color=(.25,.22,.2,1.), metallic=.2, roughness=.8)
    specs = {'base': baseline, 'metal': replace(baseline, metallic=1.),
             'rough': replace(baseline, roughness=.1), 'emit': replace(baseline, emissive=(.0, .0, .8))}
    assets = [ObjectSpec(name, Asset(AssetIR(name, 'box', (Link('box', visuals=(VisualGeom('panel',
                 Box((.15,.15,.02)), material=mat),)),))), fixed=True, pose=Pose(((i-1.5)*.22, 0., 0.)))
              for i, (name, mat) in enumerate(specs.items())]
    cam = replace(lighting_camera('mjwarp.raytrace'), resolution=(96, 48), intrinsics=Intrinsics(170, 170, 48, 24))
    light = Lighting(lights=[DistantLight('key', pose=Pose(quat=(.9962, 0, .0872, 0)), illuminance=1200.,
                                          cast_shadows=False)], dome=None)
    w = initialize(make_world(SceneSpec(.02, objects=assets, lighting=light, cameras=[cam]),
                              physics='mjwarp', render='mjwarp'))
    try:
        pipe = w.render_pipeline
        image = pipe.render(['camera'])['camera']['rgb'][0].cpu().numpy()
        samples = [image[22:26, x-2:x+3].mean(axis=(0, 1)) for x in (20, 39, 57, 76)]
        rows = pipe.output_metadata('camera', 'rgb')['materials']
        for i, (name, channel, expected) in enumerate((('metal', 'metallic', 'mapped'),
                ('rough', 'roughness', 'mapped'), ('emit', 'emissive', 'approximated')), 1):
            assert np.linalg.norm(samples[i] - samples[0]) > 3, (name, samples)
            decisions = {entry['feature']: entry['category'] for entry in rows[name]['box/panel']['fallback_items']}
            assert decisions['material.' + channel] == expected, decisions
    finally:
        w.close()


@needs_gpu
def test_explicit_pair_with_parked_endpoints_filters_solver_per_world(tmp_path):
    from unienv_sim import NativeElement, ObjectSlot, PhysicsSpec
    import warp as wp

    ball = tmp_path / 'ball.xml'
    ball.write_text('<mujoco><worldbody><body name="ball"><freejoint/>'
                    '<geom name="collider" size=".1" contype="0" conaffinity="0" mass="1"/>'
                    '</body></worldbody></mujoco>')

    def pair(ctx, _):
        return ctx.builder.add_pair(name='authored', geomname1='__entity0:collider',
                                    geomname2='__entity2:collider', margin=.01)

    # Fixed choices can be physically co-located with their active twin even
    # during substeps. The only contact in the scene is the explicit pair.
    slots = [ObjectSlot('surface', [ObjectSpec(c, str(ball), fixed=True) for c in ('hit', 'other')],
                        mode='park', p=[1, 0]),
             ObjectSlot('probe', [ObjectSpec(c, str(ball)) for c in ('hit', 'other')],
                        mode='park', p=[1, 0], pose=Pose((0, 0, .18)))]
    scene = SceneSpec(.002, physics=PhysicsSpec(gravity=(0., 0., 0.)), slots=slots,
                      native_elements=[NativeElement('pair', 'mjwarp', 'pair', callback=pair)])
    world = initialize(make_world(scene, physics='mjwarp', num_envs=3))
    try:
        world.write_state({'surface': {'choice': [1]}}, [False, True, False])
        world.park_slot_choice('surface', 0, [[0., 0., 0., 1., 0., 0., 0.]], [False, True, False])
        world.write_state({'probe': {'choice': [1]}}, [False, False, True])
        model, _ = world.native
        torch.testing.assert_close(wp.to_torch(model.pair_margin)[:, 0].cpu(), torch.tensor([.01, -1e8, -1e8]))
        world.step()
        speed = world.state()['probe']['root_twist'][:, 2].cpu()
        assert float(speed[0]) > .01
        torch.testing.assert_close(speed[1:], torch.zeros(2))
        world.write_state({'surface': {'choice': [0]}, 'probe': {'choice': [1]}}, [False, True, False])
        assert float(wp.to_torch(model.pair_margin)[1, 0]) < 0.
        world.write_state({'probe': {'choice': [0]}}, [False, True, False])
        assert float(wp.to_torch(model.pair_margin)[1, 0]) == pytest.approx(.01)
    finally:
        world.close()


@needs_gpu
@pytest.mark.parametrize('geometry,tilt', [('sphere', 0.), ('box', 0.), ('box', .4), ('edge', .4)])
@pytest.mark.parametrize('dt', [.001, .002, .004])
@pytest.mark.parametrize('cone', ['elliptic', 'pyramidal'])
def test_mjwarp_direct_restitution_impact_matrix(geometry, tilt, dt, cone):
    import runpy
    from pathlib import Path

    # Exercise exactly the same portable fixtures and assertions as CPU MuJoCo.
    suite = Path(__file__).resolve().parents[2] / 'unienv-sim-mujoco/tests/test_direct_restitution.py'
    runpy.run_path(str(suite))['test_direct_restitution_batched_impact']('mjwarp', geometry, tilt, dt, cone)


@needs_gpu
@pytest.mark.parametrize('debug', [False, True])
def test_mjwarp_debug_state_checks_are_opt_in(debug):
    import runpy
    from pathlib import Path

    suite = Path(__file__).resolve().parents[2] / 'unienv-sim-mujoco/tests/test_direct_restitution.py'
    runpy.run_path(str(suite))['check_debug_state']('mjwarp', debug)


def test_rigid_scene_keeps_headroom_beyond_initial_manifold():
    from types import SimpleNamespace
    pytest.importorskip("mujoco_warp")
    import mujoco as mj
    from unienv_sim_mjwarp.world import _solver_capacity

    def build(n, fixed):
        shapes = '<geom size=".01"/>' * n
        joint = '' if fixed else '<freejoint/>'
        model = mj.MjModel.from_xml_string(
            f'<mujoco><worldbody><body>{joint}<body>{shapes}</body></body></worldbody></mujoco>')
        return model, mj.MjData(model)

    for case in [(1, False), (500, True)]:
        assert _solver_capacity(*build(*case), {}) == {"nconmax": 128, "njmax": 512}
    assert _solver_capacity(*build(80, False), {}) == {"nconmax": 160, "njmax": 640}
    model, data = build(500, False)
    capacity = _solver_capacity(model, data, {})
    assert capacity == {"nconmax": 256, "njmax": 1024}
    initial = SimpleNamespace(ncon=320, nefc=1410)
    assert _solver_capacity(model, initial, {}) == {"nconmax": 320, "njmax": 1410}
    assert all(isinstance(x, int) for x in _solver_capacity(*build(217, False), {}).values())
    explicit = {"nconmax": 64, "njmax": 256}
    assert _solver_capacity(model, data, explicit) == explicit
    for key in ("njmax", "njmax_nnz", "nccdmax", "nconmax"):
        assert _solver_capacity(model, data, {key: 2}) == {key: 2}


@pytest.mark.parametrize("cone, dim, rows", [("elliptic", 6, 6), ("pyramidal", 6, 10), ("pyramidal", 1, 1)])
def test_solver_capacity_pair_override_and_non_contact_rows(cone, dim, rows):
    pytest.importorskip("mujoco_warp")
    import mujoco as mj
    from unienv_sim_mjwarp.world import _solver_capacity

    model = mj.MjModel.from_xml_string(f'''<mujoco><option cone="{cone}"/>
      <worldbody><geom name="floor" type="plane" size="0 0 .1" condim="1"/>
        <body name="arm"><joint name="j" range="0 1" frictionloss=".01"/>
          <geom name="pad" size=".1" condim="1"/>
          <geom size=".1" condim="6" contype="0" conaffinity="0"/>
        </body></worldbody>
      <contact><pair geom1="pad" geom2="floor" condim="{dim}"/></contact>
      <tendon><fixed name="t" range="0 1" frictionloss=".02"><joint joint="j" coef="1"/></fixed></tendon>
      <equality><connect body1="arm" anchor="0 0 0"/><weld body1="arm"/>
        <joint joint1="j"/><tendon tendon1="t"/></equality></mujoco>''')
    # 2 limits, 2 dry friction, 3+6+1+1 equality rows. Ignore the visual geom.
    assert _solver_capacity(model, mj.MjData(model), {}) == {"nconmax": 128, "njmax": 128 * rows + 15}


@needs_gpu
def test_small_grasp_solver_capacity():
    """Offline two-pad regression; library rollouts (1,000 x 2 ms, N=1, seed 0):

    FR3 + Franka Hand 0.2.1 closing on one of four blocks (pyramidal, 24
    moving geoms): peak ncon/nefc 48/200 vs 128/529 allocated (2.67x/2.65x).
    FR3 + Dex3 Right 0.1.1 sweeping eight blocks (elliptic, 23 moving geoms):
    42/144 vs 128/412 (3.05x/2.86x). Both sparse, no overflow.
    """
    objects = [ObjectSpec("floor", asset("floor.xml"), fixed=True),
               ObjectSpec("fingers", asset("finger.xml"), pose=Pose((0, 0, .1)), fixed=True)]
    objects.extend(ObjectSpec(f"box{i}", asset("box.urdf"), pose=Pose((0, .32*i, .10), (.8, 0., 0., .6)))
                   for i in range(6))
    world = initialize(make_world(SceneSpec(.02, objects=objects), physics="mjwarp", num_envs=1,
                                  options={"option": {"jacobian": "sparse"}}))
    try:
        m, d = world.native
        report = world.build_report()["native_options"]["physics"]["effective"]["solver_capacity"]
        assert report["mode"] == "automatic" and report["count"] == 8
        assert report["cone"] == "pyramidal" and report["cmax"] == 3 and report["rows_per_contact"] == 4
        assert report["fixed_rows"] == 3
        assert report["nconmax"] == d.naconmax == 128 and report["njmax"] == d.njmax == 515
        assert report["njmax_nnz"] == d.njmax_nnz == 515 * min(m.nv, m.max_efc_J_rownnz)
        world.set_actuator_targets("fingers", "position", [[.075]])
        peak = 0
        for _ in range(180):
            world.step()
            peak = max(peak, int(d.nefc.numpy()[0]))
        assert 64 < peak <= d.njmax // 2
    finally:
        world.close()


def _overflow_world(*, sparse=False, **options):
    config = {"adapter": {"njmax": 4, **options}}
    if sparse:
        config["option"] = {"jacobian": "sparse"}
    world = initialize(make_world(contact_scene(), physics="mjwarp", num_envs=2, options=config))
    # Four box-floor contacts need 16 rows. A subsequent clean step must
    # not hide overflow at the boundary, even with debug reads disabled.
    world.tensor("qpos")[:, 2] = .089
    world.step()
    world.tensor("qpos")[:, 2] = .2
    world.step()
    assert world.native[1].overflow.numpy().all()
    return world


@needs_gpu
def test_invalid_overflow_option():
    world = make_world(contact_scene(), physics="mjwarp", options={"adapter": {"overflow": "silent"}})
    try:
        with pytest.raises(ValueError, match="overflow must be"):
            world.freeze_scene()
    finally:
        world.close()


@needs_gpu
def test_default_native_overflow_never_reads_flags(monkeypatch):
    from unienv_sim_mjwarp.world import MjWarpWorld

    data_view = MjWarpWorld._data_view

    def checked_view(self, name):
        assert name != "overflow"
        return data_view(self, name)

    monkeypatch.setattr(MjWarpWorld, "_data_view", checked_view)
    world = _overflow_world()
    try:
        report = world.build_report()["native_options"]["physics"]["effective"]["solver_capacity"]
        assert report["overflow"] == "native" and report["warn_overflow"]
        world.state()
        world.reset(mask=np.array([False, True]))
        assert world.native[1].overflow.numpy().astype(bool).tolist() == [True, False]
        initialize(world)  # reload with a sticky flag still set
        world.tensor("qpos")[:, 2] = .089
        world.step()
        assert world.native[1].overflow.numpy().all()
    finally:
        world.close()


@needs_gpu
def test_raise_overflow_partial_reset_and_close():
    from unienv_sim.errors import UnienvSimError

    world = _overflow_world(overflow="raise")
    world.state()  # no check in ordinary reads
    with pytest.raises(UnienvSimError, match=r"NEFC.*worlds \[1\].*nconmax=.*njmax=4.*try nconmax=.*njmax="):
        world.reset(mask=np.array([False, True]))
    assert world.tensor("overflow").bool().tolist() == [True, False]
    with pytest.raises(UnienvSimError, match=r"NEFC.*worlds \[0\]"):
        world.close()
    world.close()  # disposed even when reporting an overflow


@needs_gpu
def test_sparse_overflow_on_full_reload():
    from unienv_sim.errors import UnienvSimError

    world = _overflow_world(sparse=True, njmax_nnz=2, overflow="raise")
    try:
        with pytest.raises(UnienvSimError, match="NJMAX_NNZ.*njmax_nnz=2.*try .*njmax_nnz="):
            world.reload()
    finally:
        world.close()


@needs_gpu
@pytest.mark.parametrize("mode", ["native", "raise"])
def test_debug_overflow_state_and_full_reset(mode):
    from unienv_sim.errors import UnienvSimError

    world = _overflow_world(debug_checks=True, overflow=mode)
    try:
        with pytest.raises(UnienvSimError, match="NEFC"):
            world.state()
        if mode == "raise":
            with pytest.raises(UnienvSimError, match=r"NEFC.*worlds \[0, 1\]"):
                world.reset()
        world.reset()
    finally:
        world.close()


@needs_gpu
@pytest.mark.parametrize("mode", ["warn", "ignore"])
@pytest.mark.parametrize("debug", [False, True])
def test_overflow_notification(mode, debug):
    import warnings

    world = _overflow_world(overflow=mode, debug_checks=debug)
    report = world.build_report()["native_options"]["physics"]["effective"]["solver_capacity"]
    assert report["mode"] == "manual" and report["overflow"] == mode
    assert bool(report["warn_overflow"]) == (mode == "warn")
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        world.state()
        world.state()
        world.reset()
        world.close()
    assert len(caught) == (1 if mode == "warn" else 0)
    if caught:
        assert "NEFC" in str(caught[0].message)


@needs_gpu
@pytest.mark.parametrize('native', [False, True])
def test_raytrace_srgb_textures(tmp_path, native):
    from unienv_sim.conformance.render_probes import check_mjcf_color_cards

    check_mjcf_color_cards(tmp_path, 'mjwarp.raytrace', native=native)


def test_ray_texture_decode_is_isolated_and_idempotent(tmp_path):
    import mujoco as mj
    from unienv_sim_mjwarp.render import _ray_texture_model

    Image.new('RGBA', (8, 8), (32, 64, 128, 192)).save(tmp_path / 'rgba.png')
    path = tmp_path / 'maps.xml'
    path.write_text('''<mujoco><asset>
      <texture name="color" type="2d" colorspace="sRGB" file="rgba.png" nchannel="4"/>
      <texture name="data" type="2d" colorspace="linear" file="rgba.png"/>
      <material name="paint"><layer role="rgba" texture="color"/><layer role="normal" texture="data"/></material>
      <material name="unlit" texture="data"/>
    </asset></mujoco>''')
    original = mj.MjModel.from_xml_path(str(path))
    before = original.tex_data.copy()
    ray = _ray_texture_model(original)
    np.testing.assert_array_equal(original.tex_data, before)
    assert not np.shares_memory(original.tex_data, ray.tex_data)
    assert ray.tex_data[:4].tolist() == [4, 13, 55, 192]
    start = ray.tex_adr[1]
    np.testing.assert_array_equal(ray.tex_data[start:], before[start:])
    assert _ray_texture_model(ray) is ray
    np.testing.assert_array_equal(_ray_texture_model(original).tex_data, ray.tex_data)


@needs_gpu
def test_scheduled_targets_reuse_graph(monkeypatch):
    from unienv_sim.conformance.helpers import check_target_schedule

    with torch.cuda.stream(torch.cuda.Stream()):
        world = initialize(make_world(arm_scene(), physics='mjwarp', num_envs=2,
                                      options={'adapter': {'substeps': 2}}))
        try:
            captures = []
            original = world._capture

            def capture(fn):
                captures.append(fn)
                return original(fn)

            monkeypatch.setattr(world._composed_world, '_capture', capture)
            check_target_schedule(world)
            assert len(captures) == 1  # ordinary step graph already exists
        finally:
            world.close()


@needs_gpu
def test_sidecar_syncs_integrated_row_not_last_solved_pose():
    import mujoco as mj
    from unienv_sim.errors import UnsupportedError
    from unienv_sim_mjwarp._upstream import mjw

    scene = replace(contact_scene(), robots=arm_scene().robots)
    world = make_world(scene, physics="mjwarp", num_envs=2, render=False)
    try:
        assert world.capabilities.mujoco_sidecar
        with pytest.raises(UnsupportedError):
            world.mujoco_sidecar()
        initialize(world)
        world.set_actuator_targets("arm", "position", [[.3, -.1], [.6, .2]])
        world.tensor("qfrc_applied")[1, 0] = .1
        for _ in range(100):
            world.step()
        model, data = world.native
        # The step's contact buffer predates integration. Refresh for comparison.
        with world._cuda():
            mjw.fwd_position(model, data, factorize=False)
        ncon = np.bincount(data.contact.worldid.numpy()[:data.nacon.numpy()[0]], minlength=2)
        assert np.all(ncon > 0)
        sidecar = world.mujoco_sidecar()
        assert world.mujoco_sidecar() is sidecar
        with pytest.raises(ValueError, match="Invalid environment row"):
            sidecar.sync(-1)
        template = world.host_model
        mass, friction, timestep = template.body_mass.copy(), template.geom_friction.copy(), template.opt.timestep
        for i in (0, 1):
            m, d = sidecar.sync(i, forward=False)
            assert m is template
            for name in ("time", "qpos", "qvel", "ctrl", "qacc_warmstart", "qfrc_applied", "xfrc_applied"):
                np.testing.assert_array_equal(getattr(d, name), world.tensor(name)[i].cpu().numpy())
            mj.mj_forward(m, d)
            np.testing.assert_allclose(d.xpos, data.xpos.numpy()[i], atol=1e-6)
            np.testing.assert_allclose(d.xquat, data.xquat.numpy()[i], atol=1e-6)
            assert d.ncon == ncon[i]
            mj.mj_step(m, d)
            assert sidecar.sync(i) == (m, d)
            np.testing.assert_allclose(d.xpos, data.xpos.numpy()[i], atol=1e-6)
            np.testing.assert_array_equal(d.qpos, data.qpos.numpy()[i])
        np.testing.assert_array_equal(template.body_mass, mass)
        np.testing.assert_array_equal(template.geom_friction, friction)
        assert template.opt.timestep == timestep
    finally:
        world.close()
    with pytest.raises(RuntimeError, match="invalidated"):
        sidecar.sync(0)


@needs_gpu
def test_sidecar_refuses_only_overridden_rows():
    world = initialize(make_world(contact_scene(), physics="mjwarp", num_envs=2, render=False,
                                  options={"runtime_body_properties": True}))
    try:
        prop = resolve_component("mjwarp", "BodyProperties")(world, "props")
        prop.set("box", "friction", [[.22]], [False, True])
        sidecar = world.mujoco_sidecar()
        with pytest.raises(ValueError, match="row 1.*geom_friction"):
            sidecar.sync(1)
        m, _ = sidecar.sync(0)
        original = m.body_mass.copy()
        prop.set("box", "mass", [[4.]], [False, True])
        with pytest.raises(ValueError, match="row 1.*body_mass.*geom_friction"):
            sidecar.sync(1)
        sidecar.sync(0)
        np.testing.assert_array_equal(m.body_mass, original)
    finally:
        world.close()


@needs_gpu
def test_capacity_uses_the_worst_sampled_park_assignment():
    from unienv_sim import ObjectSlot

    scene = contact_scene()
    choices = [ObjectSpec(f'item{i}', asset('box.urdf'), pose=Pose((0, 0, z)))
               for i, z in enumerate((.0899, .0899, 1.))]
    slot = ObjectSlot('slot', choices, mode='park', p=[.25, .25, .5])
    scene = replace(scene, objects=scene.objects[:1], slots=[slot])
    w = initialize(make_world(scene, physics='mjwarp', render=False, num_envs=16), seed=123)
    try:
        assert set(w.state()['slot']['choice'].tolist()) == {0, 1, 2}
        report = w.build_report()['native_options']['physics']['effective']['solver_capacity']
        assert report['initial_ncon'] == 4 and report['initial_nefc'] == 16
        assert report['park_assignments_sampled'] == report['park_assignments_total'] == 3
    finally:
        w.close()
