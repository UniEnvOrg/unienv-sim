"""Regression tests for Genesis-specific translations (one compiled scene)."""
import os
from dataclasses import replace
import subprocess
import sys

import numpy as np
import pytest

from unienv_sim import Asset, CameraSpec, Intrinsics, ObjectSlot, ObjectSpec, Pose, RobotSpec, SceneSpec, make_env, make_world
from unienv_sim.assets import (Actuator, AssetIR, Box, CollisionGeom, Inertial, Joint,
                              JointLimits, Link, LoopClosure, PBRMaterial, Tendon, VisualGeom)
from unienv_sim.plugins import resolve_component
from unienv_sim.state import select
from unienv_sim.state.kinematics import body_poses_from_joints, compose_pose


def test_spec_is_lazy():
    subprocess.run([sys.executable, "-c", "import sys; from unienv_sim.plugins import get_backend; "
                    "assert get_backend('genesis').physics.capabilities.seeding == 'global'; "
                    "assert 'genesis' not in sys.modules"], check=True)


@pytest.mark.parametrize(("variant", "extra"), [("batch", "batch"), ("nyx", "nyx")])
def test_optional_renderer_unavailable_without_native_package(monkeypatch, variant, extra):
    from unienv_sim.world.graphics import GraphicsUnavailable
    from unienv_sim_genesis import _graphics
    from unienv_sim_genesis.spec import BACKEND

    monkeypatch.setattr(_graphics, "find_spec", lambda _: None)
    caps = BACKEND.render.capabilities.variants[variant]
    with pytest.raises(GraphicsUnavailable, match=rf"unienv-sim-genesis\[{extra}\]"):
        _graphics.setup("genesis", {variant: caps}, {})


def _link(name, size=(.2, .2, .2), mass=.5, *, collision=True):
    box = Box(size)
    return Link(name, Inertial(mass, inertia=(.01, .01, .01, 0, 0, 0)),
                (VisualGeom("v", box),), (CollisionGeom("c", box),) if collision else ())


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    pytest.importorskip("genesis")
    torch = pytest.importorskip("torch")
    device = os.getenv("UNIENV_GENESIS_TEST_DEVICE", "cuda" if torch.cuda.is_available() else "cpu")
    links = tuple(_link(name, collision=False) for name in ("root", "l1", "l2", "l3", "l4", "tip"))
    joints = (
        # Reverse this branch's order relative to the native tree order (links are in their own published order).
        Joint("tip", "revolute", "l4", "tip", axis=(0, 0, 1), limits=JointLimits(-1, 1)),
        Joint("extend", "prismatic", "root", "l1", axis=(1, 0, 0), limits=JointLimits(-1, 1)),
        Joint("ball", "spherical", "l1", "l2", origin=Pose((.3, 0., 0.))),
        Joint("floating", "floating", "l2", "l3", origin=Pose((.3, 0., 0.))),
        Joint("plane", "planar", "l3", "l4", origin=Pose((.3, 0., 0.))),
    )
    actuators = (Actuator("slide-drive", "extend", "position", kp=150., kd=8., effort_limit=20.),
                 Actuator("tip-drive", "tip", "velocity", kd=1., effort_limit=4.))
    arm = Asset(AssetIR("joint_order", "root", links, joints, actuators=actuators))
    box = Asset(AssetIR("box", "cube", (_link("cube", (.2, .1, .2)),)))
    from PIL import Image

    texture_dir = tmp_path_factory.mktemp("pbr")
    textures = {"base_color_texture": (30, 95, 190), "metallic_roughness_texture": (90, 190, 140),
                "normal_texture": (128, 128, 255), "occlusion_texture": (160, 160, 160),
                "emissive_texture": (30, 80, 20)}
    for name, color in textures.items():
        Image.new("RGB", (2, 2), color).save(texture_dir / f"{name}.png")
    mat = PBRMaterial(metallic=.7, roughness=.4, emissive=(.1, .1, .1),
                      **{key: str(texture_dir / f"{key}.png") for key in textures})
    cuboid = _link("cuboid", (.1, .25, .2))
    box2 = Asset(AssetIR("box2", "cuboid", (replace(cuboid, visuals=(replace(cuboid.visuals[0], material=mat),)),)))
    floor = Asset(AssetIR("floor", "slab", (_link("slab", (4., 4., .1)),)))
    scene = SceneSpec(.02, robots=[RobotSpec("arm", arm, base_pose=Pose((1., 0., .8)))],
        objects=[ObjectSpec("floor", floor, fixed=True, pose=Pose((0., 0., -.05))),
                 ObjectSpec("box", box, pose=Pose((0., 0., .1), (2**-.5, 0., 2**-.5, 0.)))],
        slots=[ObjectSlot("slot", [ObjectSpec("a", box, semantic="small"),
                                  ObjectSpec("b", box2, semantic="large")], p=[1., 0.],
                          mode="park", pose=Pose((-.6, 0., .1)))],
        cameras=[CameraSpec("top", (96, 96), Intrinsics(80, 84, 45, 47), pose=Pose((0., 0., 2.), (0., 1., 0., 0.)),
                            outputs=dict.fromkeys(("rgb", "depth", "seg_entity", "seg_link", "seg_visual", "seg_class")))])
    world = make_world(scene, physics="genesis", num_envs=3, device=device, seed=4)
    contact = resolve_component("genesis", "Contact")(world, "contact", "box", ["cube"])
    props = resolve_component("genesis", "BodyProperties")(world)
    env = make_env(world, [contact]); env.reset()
    yield world, env, contact, props
    env.close()


@pytest.fixture
def reset(built):
    built[1].reset()
    return built


def as_np(array):
    return array.detach().cpu().numpy()


def test_native_pd_units_and_actuator_order(reset):
    w, *_ = reset
    bind = w._rigids["arm"]
    i = bind.native.get_joint("extend").dofs_idx_local
    j = bind.native.get_joint("tip").dofs_idx_local
    np.testing.assert_allclose(as_np(bind.native.get_dofs_kp(i)), [150.])
    np.testing.assert_allclose(as_np(bind.native.get_dofs_kv(i)), [8.])
    mask = np.array([False, True, False])
    w.set_actuator_targets("arm", "position", [[.04]], actuator_ids=[0], mask=mask)
    w.set_actuator_targets("arm", "velocity", [[.21]], actuator_ids=[1], mask=mask)
    w.step()
    np.testing.assert_allclose(as_np(bind.native.get_dofs_control_force(i)).ravel(), [0, 6., 0], atol=1e-5)
    np.testing.assert_allclose(as_np(bind.native.get_dofs_control_force(j)).ravel(), [0, .21, 0], atol=1e-5)
    np.testing.assert_allclose(as_np(w.state()["arm"]["actuator_target_vel"]), [[0, 0], [0, .21], [0, 0]])


def test_generalized_coordinates_and_permutation(reset):
    w, *_ = reset
    native = w._rigids["arm"].native
    assert w.index["arm"].joint_names == ("tip", "extend", "ball", "floating", "plane")
    assert native.get_joint("tip").idx > native.get_joint("extend").idx
    mask = [False, True, False]
    q = np.array([[.1, .2, .8, .6, 0, 0, .12, .3, -.2, .6, 0, .8, 0, .35, -.42, .49]])
    v = np.arange(14).reshape(1, -1) * .01
    w.write_state({"arm": {"joint_pos": q, "joint_vel": v}}, mask)
    pose = as_np(w.state(mask=mask)["arm"]["root_pose"])
    # The portable FK walks a topologically sorted tree. The Genesis binding
    # also accepts this deliberately shuffled authored joint list.
    ir = w.asset_ir("arm")
    expected = body_poses_from_joints(replace(ir, joints=ir.joints[1:] + ir.joints[:1]), pose,
                                      np.concatenate((q[:, 1:], q[:, :1]), axis=-1))
    data = w.state(mask=mask)["arm"]
    np.testing.assert_allclose(as_np(data["joint_pos"]), q, atol=1e-7)
    np.testing.assert_allclose(as_np(data["joint_vel"]), v, atol=1e-7)
    np.testing.assert_allclose(as_np(data["body_pose"]), expected, atol=2e-6)
    packed = select(w.state(mask=mask))
    w.write_state({"arm": {"joint_pos": np.broadcast_to([0., 0., 1., 0., 0., 0., 0., 0., 0., 1., 0., 0., 0., 0., 0., 0.], (1, 16))}}, mask)
    w.write_state(packed, mask)
    np.testing.assert_array_equal(as_np(w.state(mask=mask)["arm"]["joint_pos"]), as_np(packed["arm"]["joint_pos"]))


def test_parking_switch_and_segmentation(reset):
    w, *_ = reset
    mask = [False, True, False]
    w.write_state({"slot": {"choice": [1], "root_pose": [[-.6, 0, .1, 1, 0, 0, 0]]}}, mask)
    for _ in range(4):
        w.step()
    a, b = (w._rigids[f"slot/{key}"].native for key in ("a", "b"))
    np.testing.assert_array_equal(as_np(w.state()["slot"]["choice"]), [0, 1, 0])
    # The park poses sit above the half-space of any analytic floor.
    np.testing.assert_allclose(as_np(a.get_pos())[1], as_np(w._park_pose("slot", 0, 1))[0, :3])
    np.testing.assert_allclose(as_np(b.get_pos())[[0, 2]], as_np(w._park_pose("slot", 1, 2))[:, :3])
    np.testing.assert_array_equal(as_np(a.get_vel())[1], [0, 0, 0])
    pipe = w.render_pipeline
    out = pipe.render(["top"], [True, True, False])["top"]
    assert out["seg_link"].shape == (2, 96, 96)
    labels = {level: pipe.segmentation_labels("top", level) for level in ("entity", "link", "visual", "class")}
    # The active choice has a different link, visual and class ID in the two
    # rows, but the very same entity ID. Parked choices remain invisible.
    slot_id = next(i for i, label in labels["entity"].items() if label == "slot")
    for row, (link, other, semantic) in enumerate((("slot.a/cube", "slot.b/cuboid", "small"),
                                                   ("slot.b/cuboid", "slot.a/cube", "large"))):
        pixels = as_np(out["seg_entity"])[row] == slot_id
        assert pixels.any()
        links = {labels["link"][i] for i in np.unique(as_np(out["seg_link"])[row])}
        assert {link, "box/cube", "floor/slab"} <= links
        assert other not in links
        visuals = {labels["visual"][i] for i in np.unique(as_np(out["seg_visual"])[row][pixels])}
        assert len(visuals) == 1 and next(iter(visuals)).startswith(link + "/")
        assert {labels["class"][i] for i in np.unique(as_np(out["seg_class"])[row][pixels])} == {semantic}
    assert as_np(out["depth"])[1, 47, 45] == pytest.approx(1.8, abs=.03)


def test_contact_world_frame_and_mass_scaling(reset):
    world, env, contact, props = reset
    mask = [False, True, False]
    assert np.isnan(as_np(contact.get_observation(mask)["net_force"])).all()
    body = world._rigids["box"].native
    inertia = as_np(body.get_links_inertia()).copy()
    props.set("box", "mass", [[1.0]], mask)
    np.testing.assert_allclose(as_np(props.get("box", "mass")), [[.5], [1.], [.5]])
    np.testing.assert_allclose(as_np(body.get_links_inertia())[1], 2 * inertia[1])
    props.set("box", "friction", [[.37]], mask)
    np.testing.assert_allclose(as_np(props.get("box", "friction", mask)), [[.37]], atol=1e-7)
    for _ in range(65):
        world.step()
    net = as_np(contact.get_observation()["net_force"])[:, 0]
    np.testing.assert_allclose(net[:, :2], 0, atol=.1)
    np.testing.assert_allclose(net[:, 2], [4.905, 9.81, 4.905], rtol=.15)
    world.write_state({"box": {"root_twist": [[0., 0., 0., .3, -.4, .5]]}}, mask)
    np.testing.assert_allclose(as_np(world.state(mask=mask)["box"]["root_twist"]), [[0., 0., 0., .3, -.4, .5]], atol=1e-6)
    assert np.isnan(as_np(contact.get_observation(mask)["net_force"])).all()
    assert np.isfinite(as_np(contact.get_observation([True, False, True])["net_force"])).all()
    props.set("box", "mass", [[.5]], mask)


def test_glb_material_channels_survive_urdf_path(built):
    w, *_ = built
    native = w._rigids["slot/b"].native
    material = native.vgeoms[0].trimesh.visual.material
    for channel in ("baseColorTexture", "metallicRoughnessTexture", "normalTexture", "occlusionTexture", "emissiveTexture"):
        assert getattr(material, channel) is not None, channel
    assert material.metallicFactor == pytest.approx(.7)
    assert material.roughnessFactor == pytest.approx(.4)


def test_welded_anchor_frames_and_affine_coupling():
    pytest.importorskip("genesis")
    torch = pytest.importorskip("torch")
    device = os.getenv("UNIENV_GENESIS_TEST_DEVICE", "cuda" if torch.cuda.is_available() else "cpu")
    a = Pose(quat=(np.cos(.3), np.sin(.3), 0, 0))
    b = Pose(quat=(np.cos(.4), 0, np.sin(.4), 0))
    slide = {"axis": (1, 0, 0), "limits": JointLimits(-1, 1)}
    links = tuple(_link(name, collision=False) for name in ("root", "lever", "slider_a", "slider_b"))
    joints = (Joint("ball", "spherical", "root", "lever"),
              Joint("leader", "prismatic", "root", "slider_a", **slide),
              Joint("follower", "prismatic", "root", "slider_b", **slide))
    arm = Asset(AssetIR("constraints", "root", links, joints,
                       actuators=(Actuator("drive", "leader", "position", kp=150., kd=8.),),
                       tendons=(Tendon("brace", (("follower", 1.), ("leader", .5)), range=(.03, .03)),),
                       loop_closures=(LoopClosure("weld", "root", "lever", a, b, "weld"),)))
    scene = SceneSpec(.02, robots=[RobotSpec("arm", arm)])
    w = make_world(scene, physics="genesis", num_envs=2, device=device)
    env = make_env(w, [])
    try:
        env.reset()
        w.set_actuator_targets("arm", "position", [[.05], [.10]])
        for _ in range(round(.6 / w.world_timestep)):
            w.step()
        result = w.state()["arm"]
        q = as_np(result["joint_pos"])
        np.testing.assert_allclose(q[:, -2], [.05, .10], atol=.002)
        np.testing.assert_allclose(q[:, -1], -.5 * q[:, -2] + .03, atol=.001)
        poses = as_np(result["body_pose"])
        left = compose_pose(poses[:, 0], np.array((*a.position, *a.quat)))
        right = compose_pose(poses[:, 1], np.array((*b.position, *b.quat)))
        np.testing.assert_allclose(np.abs(np.sum(left[:, 3:] * right[:, 3:], axis=-1)), 1., atol=1e-5)
    finally:
        env.close()


def test_constant_joint_coupling_is_restored_after_urdf_transport():
    from unienv_sim.assets import JointCoupling
    from unienv_sim.conformance.scenes import initialize

    pytest.importorskip("genesis")
    torch = pytest.importorskip("torch")
    device = os.getenv("UNIENV_GENESIS_TEST_DEVICE", "cuda" if torch.cuda.is_available() else "cpu")
    joints = (Joint("slider", "prismatic", "base", "tip", axis=(1, 0, 0), limits=JointLimits(-1., 1.)),)
    asset = Asset(AssetIR("joint", "base", (_link("base", collision=False), _link("tip", collision=False)), joints,
                          couplings=(JointCoupling("slider", leader=None, offset=.025),)))
    robot = RobotSpec("slider", asset, initial_joint_positions={"slider": .025})
    world = make_world(SceneSpec(.02, robots=[robot]), physics="genesis", device=device)
    try:
        initialize(world)
        item, = [item for item in world.build_report()["fallbacks"] if item["rule_id"] == "asset.joint_coupling.restored"]
        assert item["category"] == "exact"
        world.write_state({"slider": {"joint_pos": [[.06]]}})
        # Let the native compliant equality settle after the discontinuity.
        for _ in range(round(1. / world.world_timestep)):
            world.step()
        np.testing.assert_allclose(as_np(world.state()["slider"]["joint_pos"]), [[.025]], atol=.003)
    finally:
        world.close()


@pytest.mark.parametrize("setup, message", [
    ({"range": (0., .1)}, "length interval"),
    ({"damping": 1.}, "springs and damping"),
    ({"stiffness": 1.}, "springs and damping"),
])
def test_unsupported_tendons_name_the_limitation(setup, message):
    pytest.importorskip("genesis")
    from unienv_sim_genesis._native import tendon_couplings

    ir = AssetIR("fingers", "root", (_link("root"), _link("finger")),
                 (Joint("slide", "prismatic", "root", "finger"),),
                 tendons=(Tendon("pinch", (("slide", 1.),), **setup),))
    with pytest.raises(ValueError, match=f"pinch.*{message}"):
        tendon_couplings(ir, "tool")


def test_transmission_limits_preserve_physical_targets():
    pytest.importorskip("genesis")
    torch = pytest.importorskip("torch")
    from unienv_sim_genesis._rigid import Rigid

    a = Actuator("tendon", "joint", "position", control_scale=.01, gear=-2., ctrl_range=(0., 200.))
    x = Rigid.command(a, torch.tensor([-1.2, -.4, .2]), 100.)
    torch.testing.assert_close(x, torch.tensor([-1., -.4, 0.]))
    a = Actuator("motor", "joint", "effort", gear=2., effort_gain=4., ctrl_range=(-1., 1.))
    x = Rigid.command(a, torch.tensor([-9., 2.5, 9.]), 100.)
    torch.testing.assert_close(x, torch.tensor([-8., 2.5, 8.]))


def test_infinite_plane_uses_native_collision_and_no_stdout(capfd, caplog):
    gs = pytest.importorskip("genesis")
    torch = pytest.importorskip("torch")
    from unienv_sim.assets.ir import Plane

    floor = Asset(AssetIR("floor", "ground", (Link("ground", collisions=(
        CollisionGeom("plane", Plane(), origin=Pose((0., 0., .10))),)),)))
    box = Asset(AssetIR("box", "cube", (_link("cube"),)))
    scene = SceneSpec(.02, objects=[ObjectSpec("floor", floor, fixed=True, pose=Pose((0., 0., .15))),
                                    ObjectSpec("box", box, pose=Pose((200., 0., .65)))])
    device = os.getenv("UNIENV_GENESIS_TEST_DEVICE", "cuda" if torch.cuda.is_available() else "cpu")
    world = make_world(scene, physics="genesis", device=device)
    try:
        env = make_env(world, [])
        env.reset()
        assert world._rigids["floor"].native.get_link("ground").geoms[0].type == gs.GEOM_TYPE.PLANE
        for _ in range(240):
            world.step()
        np.testing.assert_allclose(as_np(world.state()["box"]["root_pose"])[0, 2], .35, atol=.015)
        assert not any("Falling back to legacy URDF parser" in record.message for record in caplog.records)
        gs.logger.warning("test: Genesis logging routes through Python")
        assert any(record.name == "genesis" and "routes through Python" in record.message for record in caplog.records)
        assert capfd.readouterr().out == ""
    finally:
        world.close()


def test_taxels_preserve_contact_on_rows_with_inactive_parked_assets():
    from unienv_sim.conformance.test_sensors import G, MASS, sensor_case
    from unienv_sim.nodes import TactileNode

    pytest.importorskip("genesis")
    torch = pytest.importorskip("torch")
    scene, params = sensor_case("Tactile")
    box = scene.objects[1]
    scene.slots = (ObjectSlot("prop", (replace(box, name="a"), replace(box, name="b")), mode="park",
                              p=(1., 0.), pose=Pose((2., 0., 0.))),)
    device = os.getenv("UNIENV_GENESIS_TEST_DEVICE", "cuda" if torch.cuda.is_available() else "cpu")
    world = make_world(scene, physics="genesis", num_envs=2, device=device)
    node = TactileNode(world, "pad", **params)
    env = make_env(world, [node])
    try:
        env.reset()
        assert torch.isnan(node.get_observation()["pressure"]).all()
        for _ in range(100):
            obs = env.step(None)[0]
        want = np.broadcast_to([[0., 0.], [0., MASS * G / .16]], (2, 2, 2))
        np.testing.assert_allclose(obs["pressure"].cpu().numpy(), want, atol=.1)
        env.reset(mask=torch.tensor([True, False], device=world.device))
        reset_pressure = node.get_observation()["pressure"]
        assert torch.isnan(reset_pressure[0]).all()
        assert torch.isfinite(reset_pressure[1]).all()
    finally:
        env.close()
