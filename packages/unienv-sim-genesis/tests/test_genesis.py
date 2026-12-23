"""Regression tests for Genesis-specific translations."""
import subprocess
import sys
from dataclasses import replace

import numpy as np
import pytest
from genesis_test_helpers import box_link as _link
from unienv_sim import (
    Asset,
    CameraSpec,
    HostConfig,
    Intrinsics,
    ObjectSlot,
    ObjectSpec,
    Pose,
    RobotSpec,
    SceneSpec,
    make_env,
    make_world,
)
from unienv_sim.assets import (
    Actuator,
    AssetIR,
    CollisionGeom,
    Joint,
    JointLimits,
    Link,
    LoopClosure,
    PBRMaterial,
    Tendon,
)
from unienv_sim.plugins import resolve_component
from unienv_sim.state import select
from unienv_sim.state.kinematics import body_poses_from_joints, compose_pose


@pytest.mark.gpu
@pytest.mark.madrona
def test_dense_mounted_camera_matches_masked_draw(world_factory):
    import torch
    from unienv_sim.conformance.scenes import arm_scene, contact_scene, initialize

    camera = CameraSpec("wrist", (96, 96), Intrinsics(90., 90., 48., 48.),
                        pose=Pose((0., 0., 1.5), (0., 1., 0., 0.)), mount=("arm", "lower"),
                        outputs={"rgb": "genesis.batch"})
    scene = replace(contact_scene(), robots=arm_scene().robots, cameras=[camera])
    world = initialize(world_factory(scene, num_envs=2))
    render = world.render_pipeline.render
    frames = []
    for angle in (.1, .4):
        world.write_state({"arm": {"joint_pos": [[angle, -.3], [-angle, .3]]}})
        world.step()
        dense = render(["wrist"])["wrist"]["rgb"].clone()
        masked = render(["wrist"], mask=np.ones(2, bool))["wrist"]["rgb"]
        assert torch.equal(dense, masked)
        # The masked draw populated the portable state cache.
        assert torch.equal(dense, render(["wrist"])["wrist"]["rgb"])
        frames.append(dense)
    assert not torch.equal(*frames)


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
    assert BACKEND.render.capabilities.optional_renderer_dependencies == {"batch": "gs_madrona", "nyx": "gs_nyx_plugin"}
    caps = BACKEND.render.capabilities.variants[variant]
    with pytest.raises(GraphicsUnavailable, match=rf"unienv-sim-genesis\[{extra}\]"):
        _graphics.setup("genesis", {variant: caps}, {})



@pytest.fixture(scope="module")
def built(tmp_path_factory, genesis_device):
    pytest.importorskip("genesis")
    pytest.importorskip("torch")
    device = genesis_device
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
    world = make_world(scene, physics="genesis", num_envs=3, device=device, seed=4,
                       options={"runtime_body_properties": True})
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
    read_effort = w.bind_joint_effort_reader("arm", ("extend", "tip"))
    w.step()
    # The park pass invalidates Genesis 1.5 step forces. The portable reader
    # must still expose the forces from the integration, not the next target.
    native_force = bind.native.get_dofs_control_force((i[0], j[0]))
    if native_force is not None:
        np.testing.assert_allclose(as_np(native_force)[1], [6., .21], atol=1e-5)
    np.testing.assert_allclose(as_np(read_effort()), [[0, 0], [6., .21], [0, 0]], atol=1e-5)
    np.testing.assert_allclose(as_np(w.state()["arm"]["actuator_target_vel"]), [[0, 0], [0, .21], [0, 0]])


def test_authored_zero_effort_limits_passive_native_joint(world_factory):
    from unienv_sim.conformance.scenes import initialize

    joint = Joint("slide", "prismatic", "base", "tip", axis=(1., 0., 0.), limits=JointLimits(-1., 1., effort=0.))
    arm = Asset(AssetIR("passive", "base", (_link("base"), _link("tip")), (joint,)))
    world = initialize(world_factory(SceneSpec(.01, robots=[RobotSpec("arm", arm)])))
    entity = world.native.get_entity("arm")
    lower, upper = entity.get_dofs_force_range(entity.get_joint("slide").dofs_idx_local)
    assert (as_np(lower) == 0.).all() and (as_np(upper) == 0.).all()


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


@pytest.mark.gpu
@pytest.mark.parametrize("other", [False, True])
def test_park_free_body_masks_and_world_spin(world_factory, other):
    """Both whole-solver and subset writes preserve unselected coordinates."""
    import torch

    box = Asset(AssetIR("box", "cube", (_link("cube"),)))
    slot = ObjectSlot("prop", [ObjectSpec(name, box) for name in "abc"], p=[1., 0., 0.],
                      mode="park", allow_empty=True, pose=Pose((0., 0., 1.)))
    objects = [ObjectSpec("ballast", box, pose=Pose((3., 0., 1.)))] if other else []
    world = world_factory(SceneSpec(.002, slots=[slot], objects=objects), num_envs=3, render=False)
    env = make_env(world, [])
    try:
        env.reset()
        mask = [True, False, True]
        twists = [[.1, 0., 0., 1., 2., 3.], [0., 0., .1, -1., -2., -3.]]
        world.write_state({"prop": {"choice": [2, 1], "root_twist": twists}}, mask)
        world.write_state({"prop": {"root_pose": [[0., 0., 1., 0., 0., 1., 0.]] * 2}}, mask)
        np.testing.assert_allclose(as_np(world.state(mask)["prop"]["root_twist"]), twists, atol=1.e-6)
        world.write_state({"prop": {"choice": [-1]}}, [True, False, False])
        world.step()
        state = world.state()
        np.testing.assert_array_equal(as_np(state["prop"]["choice"]), [-1, 0, 1])
        np.testing.assert_array_equal(as_np(state["prop"]["root_pose"][0]), [0., 0., 0., 1., 0., 0., 0.])
        if other:
            assert state["ballast"]["root_twist"][0, 2] < 0
            torch.testing.assert_close(state["ballast"]["root_twist"][0], state["prop"]["root_twist"][1])
        for i, name in enumerate("abc"):
            entity = world.native.get_entity(f"prop.{name}")
            torch.testing.assert_close(entity.get_pos()[0], world.slot_parking_pose("prop", i, 1)[0, :3])
            assert not entity.get_vel()[0].any()
        env.reset(mask=[True, False, False])
        np.testing.assert_array_equal(as_np(world.state()["prop"]["choice"]), [0, 0, 1])
    finally:
        env.close()


def test_parking_switch_and_segmentation(reset):
    w, *_ = reset
    mask = [False, True, False]
    w.write_state({"slot": {"choice": [1], "root_pose": [[-.6, 0, .1, 1, 0, 0, 0]]}}, mask)
    for _ in range(4):
        w.step()
    np.testing.assert_array_equal(as_np(w.state()["slot"]["choice"]), [0, 1, 0])
    # Inspect the native bodies: portable state intentionally hides parked choices.
    for choice, name, rows in ((0, "slot.a", [1]), (1, "slot.b", [0, 2])):
        native = w.native.get_entity(name)
        np.testing.assert_allclose(as_np(native.get_pos())[rows], as_np(w.slot_parking_pose("slot", choice, len(rows)))[:, :3])
        np.testing.assert_array_equal(as_np(native.get_vel())[rows], np.zeros((len(rows), 3)))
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


def test_dense_contact_matches_masked_read_before_and_after_partial_write(world_factory):
    import torch
    from unienv_sim.conformance.scenes import contact_scene

    world = world_factory(contact_scene(), num_envs=3)
    contact = resolve_component("genesis", "Contact")(world, "contact", "box")
    env = make_env(world, [contact])

    def check():
        dense = contact.get_observation()["net_force"]
        masked = contact.get_observation(np.ones(3, bool))["net_force"]
        torch.testing.assert_close(dense, masked, rtol=0, atol=0, equal_nan=True)
        return dense

    try:
        env.reset()
        assert torch.isnan(check()).all()
        for _ in range(80):
            world.step()
        settled = check()
        assert (settled[..., 2] > 0).all()
        world.write_state({"box": {"root_twist": [[0., 0., 0., .3, -.4, .5]]}}, [False, True, False])
        partial = check()
        assert torch.isnan(partial[1]).all()
        assert torch.equal(partial[::2], settled[::2])
    finally:
        env.close()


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


def test_welded_anchor_frames_and_affine_coupling(genesis_device):
    pytest.importorskip("genesis")
    pytest.importorskip("torch")
    device = genesis_device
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


@pytest.mark.parametrize("timeconst, effective, category", [(.005, .005, "exact"), (.001, .004, "approximated")])
def test_constant_joint_coupling_is_restored_after_urdf_transport(genesis_device, timeconst, effective, category):
    from unienv_sim.assets import EqualitySolverParameters, JointCoupling
    from unienv_sim.conformance.scenes import initialize

    pytest.importorskip("genesis")
    pytest.importorskip("torch")
    device = genesis_device
    joints = (Joint("slider", "prismatic", "base", "tip", axis=(1, 0, 0), limits=JointLimits(-1., 1.)),)
    asset = Asset(AssetIR("joint", "base", (_link("base", collision=False), _link("tip", collision=False)), joints,
                          couplings=(JointCoupling("slider", leader=None, offset=.025,
                              solver_parameters=EqualitySolverParameters((timeconst, 1.), (.95, .99, .001, .5, 2.))),)))
    robot = RobotSpec("slider", asset, initial_joint_positions={"slider": .025})
    world = make_world(SceneSpec(.01, robots=[robot]), physics="genesis", device=device,
                       options={"timestep": .01, "substeps": 5})
    try:
        initialize(world)
        item, = [item for item in world.build_report()["fallbacks"] if item["rule_id"] == "asset.joint_coupling.restored"]
        assert item["category"] == "exact"
        equality, = world.native.rigid_solver.equalities
        np.testing.assert_allclose(as_np(equality.get_sol_params()).reshape(7), [effective, 1., .95, .99, .001, .5, 2.])
        result, = [row for row in world.build_report()["fallbacks"]
                   if row["feature"] == "asset.equality_solver_parameters" and row["category"] != "mapped"]
        assert result["category"] == category
        if category == "approximated":
            assert "2 * substep_dt = 0.004 s" in result["detail"]
            assert "effective [(0.004, 1.0, 0.95, 0.99, 0.001, 0.5, 2.0)]" in result["detail"]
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
    from unienv_sim_genesis._native.couplings import tendon_couplings

    ir = AssetIR("fingers", "root", (_link("root"), _link("finger")),
                 (Joint("slide", "prismatic", "root", "finger"),),
                 tendons=(Tendon("pinch", (("slide", 1.),), **setup),))
    with pytest.raises(ValueError, match=f"pinch.*{message}"):
        tendon_couplings(ir, "tool")


def test_transmission_limits_preserve_physical_targets():
    pytest.importorskip("genesis")
    torch = pytest.importorskip("torch")
    from unienv_sim_genesis._rigid import RigidBinding

    a = Actuator("tendon", "joint", "position", control_scale=.01, gear=-2., ctrl_range=(0., 200.))
    x = RigidBinding.command(a, torch.tensor([-1.2, -.4, .2]), 100.)
    torch.testing.assert_close(x, torch.tensor([-1., -.4, 0.]))
    a = Actuator("motor", "joint", "effort", gear=2., effort_gain=4., ctrl_range=(-1., 1.))
    x = RigidBinding.command(a, torch.tensor([-9., 2.5, 9.]), 100.)
    torch.testing.assert_close(x, torch.tensor([-8., 2.5, 8.]))


def test_infinite_plane_uses_native_collision_and_no_stdout(capfd, caplog, genesis_device):
    gs = pytest.importorskip("genesis")
    pytest.importorskip("torch")
    from unienv_sim.assets.ir import Plane

    floor = Asset(AssetIR("floor", "ground", (Link("ground", collisions=(
        CollisionGeom("plane", Plane(), origin=Pose((0., 0., .10))),)),)))
    box = Asset(AssetIR("box", "cube", (_link("cube"),)))
    scene = SceneSpec(.02, objects=[ObjectSpec("floor", floor, fixed=True, pose=Pose((0., 0., .15))),
                                    ObjectSpec("box", box, pose=Pose((200., 0., .65)))])
    device = genesis_device
    world = make_world(scene, physics="genesis", device=device)
    try:
        env = make_env(world, [])
        env.reset()
        assert world._rigids["floor"].native.get_link("ground").geoms[0].type == gs.GEOM_TYPE.PLANE
        for _ in range(240):
            world.step()
        np.testing.assert_allclose(as_np(world.state()["box"]["root_pose"])[0, 2], .35, atol=.015)
        assert not any("Falling back to legacy URDF parser" in record.message for record in caplog.records)
        with caplog.at_level("INFO", logger="genesis"):
            gs.logger.info("test: Genesis logging routes through Python")
        assert sum(r.name == "genesis" and "routes through Python" in r.message for r in caplog.records) == 1
        assert capfd.readouterr().out == ""
    finally:
        world.close()


def test_taxels_preserve_contact_on_rows_with_inactive_parked_assets(genesis_device, world_factory):
    from unienv_sim.conformance.helpers import MASS, G, sensor_case
    from unienv_sim.nodes import TactileNode

    pytest.importorskip("genesis")
    torch = pytest.importorskip("torch")
    scene, params = sensor_case("Tactile")
    box = scene.objects[1]
    scene.slots = (ObjectSlot("prop", (replace(box, name="a"), replace(box, name="b")), mode="park",
                              p=(1., 0.), pose=Pose((2., 0., 0.))),)
    device = genesis_device
    world = world_factory(scene, physics="genesis", num_envs=2, device=device)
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


@pytest.mark.parametrize(("hosted", "solver"), [
    (False, None), (False, "portable"), (False, "native"),
    pytest.param(True, None, marks=pytest.mark.hosting),
    pytest.param(True, "portable", marks=pytest.mark.hosting),
    pytest.param(True, "native", marks=pytest.mark.hosting),
])
def test_genesis_ik_refuses_actuated_slide_locked_by_tendon(genesis_device, hosted, solver):
    from unienv_sim import IKUnavailableError
    from unienv_sim.conformance.scenes import initialize
    from unienv_sim.controllers import EEFPoseController

    joint = Joint("slide", "prismatic", "base", "tip", axis=(1, 0, 0), limits=JointLimits(0., .2))
    asset = Asset(AssetIR("locked_slide", "base", tuple(_link(n, collision=False) for n in ("base", "tip")),
                          (joint,), actuators=(Actuator("drive", "slide", "position", kp=150., kd=8.),),
                          tendons=(Tendon("lock", (("slide", 1.),), range=(.025, .025)),)))
    robot = RobotSpec("arm", asset, initial_joint_positions={"slide": .025})
    world = make_world(SceneSpec(.02, robots=[robot]), physics="genesis",
                       device="cpu" if hosted else genesis_device, physics_host=HostConfig() if hosted else None)
    node = EEFPoseController(world, "eef", "arm", "tip", **({} if solver is None else {"solver": solver}))
    try:
        initialize(world)
        assert world.hosted_physics == hosted
        assert not world.asset_ir("arm").couplings  # The equality was authored as a tendon only.
        # Reject at bind time rather than accepting (for example) a .125 m
        # EEF target for an axis locked to .025 m.
        error, match = ((IKUnavailableError, 'solver="portable"') if hosted and solver == "native" else
                        (ValueError, "does not enforce joint couplings on controlled paths"))
        with pytest.raises(error, match=match):
            node.after_reload()
    finally:
        world.close()


def test_native_genesis_ik_receives_clipped_gripper_and_preserves_live_state(genesis_device):
    from unienv_sim import PhysicsSpec
    from unienv_sim.conformance.controllers import contract_arm
    from unienv_sim.conformance.scenes import initialize
    from unienv_sim.controllers import EEFPoseController
    from unienv_sim.state import fields as f
    from unienv_sim.controllers.ik import PortableIK
    from unienv_sim_genesis.controllers import GenesisEEFPoseController, GenesisIK

    scene = SceneSpec(.02, robots=[RobotSpec("arm", Asset(contract_arm()))],
                      physics=PhysicsSpec(gravity=(0., 0., 0.)))
    world = make_world(scene, physics="genesis", device=genesis_device, num_envs=2)
    node = EEFPoseController(world, "tip", "arm", "tcp", gripper_joints=("q6",), solver="native")
    default = EEFPoseController(world, "tip_default", "arm", "tcp", gripper_joints=("q6",))
    try:
        initialize(world)
        default.after_reload()
        node.after_reload()
        assert isinstance(default.solver, PortableIK)
        assert default.action_space.metadata["solver"] == default.solver.name
        assert isinstance(node, GenesisEEFPoseController) and isinstance(node.solver, GenesisIK)
        assert node.action_space.metadata["solver"] == "genesis-native"
        host = world.backend.to_numpy
        before = host(world.state()["arm"][f.JOINT_POS]).copy()
        command = world.backend.asarray([[.02, 0, 0, 0, 0, 0, 1.]] * 2, device=world.device)
        node.set_next_action(command)
        node.pre_environment_step(scene.control_dt)
        actual = world.state()["arm"]
        ids = {a.name: i for i, a in enumerate(world.asset_ir("arm").actuators)}
        targets = host(actual[f.ACTUATOR_TARGET_POS])
        np.testing.assert_allclose(targets[:, ids["a6"]], .06, atol=1e-6)
        np.testing.assert_allclose(targets[:, ids["a0"]], .02, atol=5e-4)
        np.testing.assert_array_equal(host(actual[f.JOINT_POS]), before)
    finally:
        world.close()


def test_genesis_graphics_probe_propagates_adapter_environment_and_caches_it(monkeypatch):
    import os
    import uuid
    from types import SimpleNamespace

    from unienv_sim.world import gl
    from unienv_sim_genesis import _graphics
    from unienv_sim_genesis.spec import BACKEND

    variants = {"raster": BACKEND.render.capabilities.for_variant("raster")}

    monkeypatch.delitem(sys.modules, "OpenGL.platform", raising=False)
    monkeypatch.delenv("PYOPENGL_PLATFORM", raising=False)
    monkeypatch.setenv("MUJOCO_GL", "glfw")
    monkeypatch.setenv("EGL_DEVICE_ID", "4")
    monkeypatch.setattr(gl, "find_library", lambda _: "libEGL.so")
    probe = uuid.uuid4().hex
    monkeypatch.setattr(_graphics, "RASTER_GL_PROBE", probe)
    calls = []

    def run(argv, *, env, **kwargs):
        if env["MUJOCO_GL"] != "other":
            assert kwargs["timeout"] == 60
        calls.append((argv[-1], env["MUJOCO_GL"], env["PYOPENGL_PLATFORM"]))
        return SimpleNamespace(returncode=0, stdout="hardware", stderr="")

    monkeypatch.setattr(gl.subprocess, "run", run)
    assert _graphics.setup("genesis", variants, {})["raster"] == ("opengl-egl", "gpu:opengl")
    assert os.environ["MUJOCO_GL"] == os.environ["PYOPENGL_PLATFORM"] == "egl"
    assert _graphics.setup("genesis", variants, {})["raster"] == ("opengl-egl", "gpu:opengl")
    assert calls == [("4", "egl", "egl"), ("4", "osmesa", "osmesa")]
    assert gl.gl_unavailable("opengl-egl", probe, egl_device="4", environment=(("MUJOCO_GL", "other"),)) is None
    assert calls[-1] == ("4", "other", "egl") and len(calls) == 3


def test_loaded_parity_omits_pinned_scene_base_coordinates(genesis_device):
    from unienv_sim.assets.loaded_parity import run_loaded

    # A USD-style placement edge + three hinges: source qpos width 10,
    # fixed Genesis fixture width 3. Exercise a non-rest sample too.
    names = ("frame", "arm", "forearm", "hand")
    links = (Link("world"), *(_link(name) for name in names))
    joints = (Joint("placement", "floating", "world", "frame"), *(
        Joint(f"hinge{i}", "revolute", parent, child, origin=Pose((.5, 0., 0.)),
              axis=(0., 0., 1.), limits=JointLimits(-1., 1.))
        for i, (parent, child) in enumerate(zip(names, names[1:]))))
    asset = Asset(AssetIR("fixture", "world", links, joints, scene_base="placement"))
    audit = run_loaded(asset, "genesis", device=genesis_device, samples=2)
    assert audit["checks"].get("joint_state") == {"passed": 2}, audit["items"]
    assert audit["checks"]["kinematics.position"] == {"passed": 2 * len(links)}
    assert asset.ir.scene_base == "placement"


def test_fixed_fixture_pins_only_the_standalone_placement_edge(world_factory):
    from unienv_sim.conformance.scenes import host, initialize

    links = (Link("world"), _link("frame"), _link("leaf"))
    joints = (Joint("placement", "floating", "world", "frame", origin=Pose((0., 0., .7))),
              Joint("hinge", "revolute", "frame", "leaf", origin=Pose((.5, 0., 0.)),
                    axis=(0., 0., 1.), limits=JointLimits(-1., 1.)))
    ir = AssetIR("fixture", "world", links, joints, scene_base="placement")
    fixture = RobotSpec("door", Asset(ir), fixed_base=True, base_pose=Pose((1., 0., .2)),
                        initial_joint_positions={"hinge": -.55})
    world = initialize(world_factory(SceneSpec(.005, robots=[fixture]), num_envs=2, render=False))
    assert world.index["door"].joint_names == ("hinge",)
    assert world.asset_ir("door").scene_base is None
    for _ in range(50):
        world.step()
    np.testing.assert_allclose(host(world.state()["door"]["joint_pos"]), -.55, atol=1e-5)
    np.testing.assert_allclose(host(world.body_poses("door"))[:, 1, :3], [[1., 0., .9]] * 2, atol=1e-5)
    assert ir.scene_base == "placement"


@pytest.mark.parametrize("labels", [("", ""), (None, ""), ("front", "")])
def test_drawer_collision_names_fall_back_to_link_local_urdf(tmp_path, labels):
    from types import SimpleNamespace
    from unienv_sim_genesis._upstream import _collision_sources

    path = tmp_path / "dresser.urdf"
    path.write_text('''<robot name="dresser">
        <link name="drawer_1"><collision name="tray"/><collision name="front"/></link>
        <link name="drawer_2"><collision name="front"/><collision name="tray"/></link></robot>''')
    morph = SimpleNamespace(file=path)
    patch = SimpleNamespace(name="dresser", alias=None)
    tray, front = (SimpleNamespace(name=n) for n in ("tray", "front"))
    cols = [{"mesh": SimpleNamespace(metadata={"name": n})} for n in labels]
    assert _collision_sources(morph, patch, "drawer_2", cols, [tray, front]) == [front, tray]
    cols[0]["mesh"].metadata["name"] = "tray"
    with pytest.raises(ValueError, match="cannot map collision sources"):
        _collision_sources(morph, patch, "drawer_2", cols, [tray, front])


def test_graphics_probe_does_not_cache_a_cold_start_timeout(monkeypatch):
    import uuid
    from types import SimpleNamespace

    from unienv_sim.world import gl

    monkeypatch.setattr(gl, "find_library", lambda _: "libEGL.so")
    probe = uuid.uuid4().hex
    timeouts = []

    def run(argv, *, timeout, **kwargs):
        timeouts.append(timeout)
        if len(timeouts) == 1:
            raise gl.subprocess.TimeoutExpired(argv, timeout)
        return SimpleNamespace(returncode=0, stdout="hardware", stderr="")

    monkeypatch.setattr(gl.subprocess, "run", run)
    assert "timed out" in gl.gl_unavailable("opengl-egl", probe, timeout=60)
    assert gl.gl_unavailable("opengl-egl", probe, timeout=60) is None
    assert gl.gl_unavailable("opengl-egl", probe) is None
    assert timeouts == [60, 60, 15]
