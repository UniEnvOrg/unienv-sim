"""Plugin-specific checks; set UNIENV_ISAAC_BACKEND for a live GPU test."""
import subprocess
import sys

import numpy as np
import pytest


def test_discovery_without_simulator():
    code = """
import sys
from unienv_sim.plugins import get_backend
before = set(sys.modules)
for name, variant in [('isaaclab', 'rtx'), ('isaaclab-newton', 'warp'), ('ovphysx', 'ovrtx')]:
    spec = get_backend(name)
    assert spec.families == ('isaac',)
    assert spec.hosting.python == '==3.12.*'
    assert spec.render.capabilities.renderers == ((variant,) if name != 'isaaclab-newton' else ('ovrtx', 'warp', 'optix'))
    caps = spec.render.capabilities.for_variant(variant)
    assert caps.output_devices == ('cuda',)
    path, = caps.graphics
    assert path.api == variant
    assert path.verified == (('nvidia:rtx',) if variant != 'warp' else ('nvidia:cuda',))
    assert spec.physics.capabilities.slot_modes == frozenset({'park', 'reload'})
    assert spec.physics.capabilities.seeding == 'none'
    assert spec.physics.capabilities.worlds_per_process == 1
    assert spec.physics.capabilities.tick_scheduled_targets == (name == 'isaaclab-newton')
    assert spec.physics.capabilities.tick_interpolated_targets == (name == 'isaaclab-newton')
assert not ({'isaaclab', 'omni', 'torch', 'newton', 'pxr', 'ovphysx', 'ovrtx', 'warp_optix'}.intersection(sys.modules) - before)
"""
    subprocess.run([sys.executable, "-c", code], check=True)


def test_ball_rotation_vector_roundtrip():
    torch = pytest.importorskip("torch")
    from unienv_sim_isaaclab._binding import quaternion, rotation_vector

    vectors = torch.tensor([[0., 0., 0.], [1.e-8, 0., 0.], [.7, -.11, .6]])
    q = quaternion(vectors)
    torch.testing.assert_close(rotation_vector(q), vectors)
    torch.testing.assert_close(rotation_vector(-q), vectors)


@pytest.mark.gpu
def test_normal_in_camera_frame(isaac_backend, isaac_world):
    backend = isaac_backend
    from unienv_sim import CameraSpec, Intrinsics, ObjectSpec, Pose, SceneSpec
    from unienv_sim.conformance.scenes import asset, host, initialize
    from unienv_sim.plugins import get_backend

    if "normals" not in get_backend(backend).render.capabilities.outputs:
        pytest.skip("the renderer has no geometric normals")
    # The top face points along world +Z but optical-axis -Z. Checking only
    # a camera with identity extrinsics cannot distinguish those two frames.
    scene = SceneSpec(.02, objects=[ObjectSpec("box", asset("box.urdf"), fixed=True)],
                      cameras=[CameraSpec("camera", (64, 64), Intrinsics(64, 64, 31.5, 31.5),
                                          pose=Pose((0, 0, 1), (0, 1, 0, 0)),
                                          outputs={"normals": None, "depth": None})])
    world = isaac_world(scene, physics=backend, num_envs=2)
    initialize(world)
    images = world.render_pipeline.render(["camera"], mask=[False, True])["camera"]
    normal = host(images["normals"])
    assert normal.dtype == np.float32 and normal.shape == (1, 64, 64, 3)
    np.testing.assert_allclose(normal[0, 32, 32], [0, 0, -1], atol=.015)
    assert np.isnan(normal[0, 0, 0]).all()
    np.testing.assert_allclose(host(images["depth"])[0, 32, 32], .91, atol=.001)


@pytest.mark.gpu
@pytest.mark.kit
def test_kit_same_clone_contacts_after_rtx_close(isaac_backend, isaac_world):
    from unienv_sim import CameraSpec, Intrinsics, ObjectSpec, SceneSpec
    from unienv_sim.conformance.scenes import arm_scene, asset, host, initialize

    camera = CameraSpec("camera", (32, 32), Intrinsics(32, 32, 16, 16), outputs={"depth": None})
    scene = SceneSpec(.02, objects=[ObjectSpec("marker", asset("box.urdf"), fixed=True)], cameras=[camera])
    world = initialize(isaac_world(scene, physics=isaac_backend, num_envs=2))
    world.render_pipeline.render(["camera"])
    world.close()
    _assert_fixed_box_teleport_moves_collision(isaac_backend, isaac_world).close()

    scene = SceneSpec(.02, robots=arm_scene().robots, objects=[ObjectSpec("stack", asset("box.urdf"))])
    overlap = initialize(isaac_world(scene, physics=isaac_backend, num_envs=40, options={"env_spacing": .05}))
    for _ in range(5):
        overlap.step()
    state = overlap.state()
    np.testing.assert_allclose(host(state["stack"]["root_pose"])[:, :2], 0., atol=1e-5)
    arm = host(state["arm"]["joint_pos"])
    assert np.isfinite(arm).all() and np.ptp(arm, axis=0).max() < 1e-5


@pytest.mark.parametrize("split", [False, True])
@pytest.mark.gpu
def test_camera_mounted_on_moved_body(split, isaac_backend, isaac_world):
    backend = isaac_backend
    from unienv_sim import CameraSpec, Intrinsics, ObjectSpec, Pose, SceneSpec
    from unienv_sim.conformance.scenes import asset, host, initialize

    box = asset("box.urdf")
    scene = SceneSpec(.02, objects=[ObjectSpec("mount", box, fixed=True),
                                  ObjectSpec("target", box, fixed=True, pose=Pose((0, 0, 2.)))],
                      cameras=[CameraSpec("mounted", (64, 64), Intrinsics(80, 80, 31.5, 31.5),
                                          mount=("mount", "box"), pose=Pose((0, 0, .5)),
                                          outputs={"depth": None})])
    world = isaac_world(scene, physics="reference" if split else backend, render=backend, num_envs=3)
    initialize(world)
    mask = np.array([True, False, True])
    world.write_state({"mount": {"root_pose": np.array([[0, 0, .2, 1, 0, 0, 0],
                                                      [0, 0, .3, 1, 0, 0, 0]])}}, mask=mask)
    depth = host(world.render_pipeline.render(["mounted"], mask)["mounted"]["depth"])
    np.testing.assert_allclose(depth[:, 32, 32], [1.21, 1.11], atol=.001)


@pytest.mark.gpu
def test_overlapping_clones_do_not_collide(isaac_backend, isaac_world):
    backend = isaac_backend
    from unienv_sim import ObjectSpec, SceneSpec
    from unienv_sim.conformance.scenes import asset, host, initialize

    # Two boxes straddle the common env boundary, deliberately interpenetrating
    # in world coordinates. Collision filtering must isolate the clones.
    world = isaac_world(SceneSpec(.02, objects=[ObjectSpec("box", asset("box.urdf"))]),
                       physics=backend, num_envs=2, options={"env_spacing": .05})
    initialize(world)
    if backend == "isaaclab":
        # Native PhysX environment IDs isolate the rigid clones by themselves.
        stage = world.native.stage
        scene = stage.GetPrimAtPath(world.native.cfg.physics_prim_path)
        assert scene.GetAttribute("physxScene:envIdInBoundsBitCount").Get() == 4
        assert not stage.GetPrimAtPath("/World/UniEnvCollisionGroups")
        assert world._kit_env_cloner is not None
    for _ in range(5):
        world.step()
    np.testing.assert_allclose(host(world.state()["box"]["root_twist"])[:, :2], 0., atol=1.e-5)


@pytest.mark.gpu
def test_fixed_box_teleport_moves_collision(isaac_backend, isaac_world):
    _assert_fixed_box_teleport_moves_collision(isaac_backend, isaac_world)


def _assert_fixed_box_teleport_moves_collision(backend, isaac_world):
    from unienv_sim import ObjectSpec, Pose, SceneSpec
    from unienv_sim.conformance.scenes import asset, host, initialize

    box = asset("box.urdf")
    world = isaac_world(SceneSpec(.02, objects=[ObjectSpec("support", box, fixed=True),
                                               ObjectSpec("drop", box, pose=Pose((0, 0, .5)))]),
                       physics=backend, num_envs=2)
    initialize(world)
    world.write_state({"support": {"root_pose": [[1, 0, 0, 1, 0, 0, 0]]}}, mask=[False, True])
    with pytest.raises(ValueError, match="fixed"):
        world.write_state({"support": {"root_twist": [[1, 0, 0, 0, 0, 0]]}}, mask=[False, True])
    np.testing.assert_allclose(host(world.state()["support"]["root_pose"])[:, :3], [[0, 0, 0], [1, 0, 0]])
    for _ in range(100):
        world.step()
    settled = world.state()
    np.testing.assert_allclose(host(settled["support"]["root_twist"]), 0.)
    z = host(settled["drop"]["root_pose"])[:, 2]
    assert .16 < z[0] < .24 and z[1] < -.5, z
    return world


@pytest.mark.gpu
@pytest.mark.physx
def test_kit_verbatim_collision_groups(tmp_path, isaac_backend, isaac_world):
    from unienv_sim import Asset, ClothGrid, DeformableSpec, ObjectSpec, SelectionError, SceneSpec
    from unienv_sim.conformance.scenes import initialize
    from unienv_sim_isaaclab._runtime import prepare_kit_assets, prepare_ovphysx_assets

    (prepare_kit_assets if isaac_backend == "isaaclab" else prepare_ovphysx_assets)()
    from pxr import Usd, UsdGeom, UsdPhysics

    path = tmp_path / "native.usda"
    stage = Usd.Stage.CreateNew(str(path))
    UsdGeom.SetStageUpAxis(stage, UsdGeom.Tokens.z)
    UsdGeom.SetStageMetersPerUnit(stage, 1.)
    # Keep the imported canonical world name when USD composes the default
    # prim at the adapter's /Asset reference path.
    root = UsdGeom.Xform.Define(stage, "/world").GetPrim()
    root.SetDisplayName("world")
    stage.SetDefaultPrim(root)
    collider = UsdGeom.Cube.Define(stage, "/world/collider")
    collider.CreateSizeAttr(1.)
    collider.AddScaleOp().Set((.08, .14, .18))
    UsdPhysics.CollisionAPI.Apply(collider.GetPrim())
    group = UsdPhysics.CollisionGroup.Define(stage, "/world/AuthoredGroup")
    group.GetCollidersCollectionAPI().CreateIncludesRel().SetTargets([collider.GetPath()])
    other = UsdGeom.Cube.Define(stage, "/world/other")
    other.AddTranslateOp().Set((0, 0, 0.5))
    UsdPhysics.CollisionAPI.Apply(other.GetPrim())
    other_group = UsdPhysics.CollisionGroup.Define(stage, "/world/OtherGroup")
    other_group.GetCollidersCollectionAPI().CreateIncludesRel().SetTargets([other.GetPath()])
    group.CreateFilteredGroupsRel().SetTargets([other_group.GetPath()])
    stage.GetRootLayer().Save()
    model = Asset.load({"*": path, f"{isaac_backend}:physics": path})
    scene = SceneSpec(.02, objects=[ObjectSpec("support", model, fixed=True)])
    if isaac_backend == "ovphysx":
        with pytest.raises(SelectionError, match="OvPhysX rigid replicator") as exc:
            initialize(isaac_world(scene, physics=isaac_backend, num_envs=2))
        assert exc.value.items[0].rule_id == "physics.isaac.clone_groups.unsupported"
        return
    world = initialize(isaac_world(scene, physics=isaac_backend, num_envs=2))
    try:
        assert world._kit_env_cloner is not None
        assert not world.native.stage.GetPrimAtPath("/World/UniEnvCollisionGroups")
        from pxr import Sdf

        for row in (0, 1):
            root_path = f"/World/envs/env_{row}/Entity0/Asset"
            group = world.native.stage.GetPrimAtPath(root_path + "/AuthoredGroup")
            assert group and not group.IsActive()
            collider = world.native.stage.GetPrimAtPath(root_path + "/collider")
            assert UsdPhysics.FilteredPairsAPI(collider).GetFilteredPairsRel().GetTargets() == [Sdf.Path(root_path + "/other")]
        assert any(row["rule_id"] == "physics.isaac.clone_groups.pairs" for row in world.build_report()["isaac_parity"])
    finally:
        world.close()
    soft_scene = SceneSpec(.02, objects=[ObjectSpec("support", model, fixed=True)],
                           deformables=[DeformableSpec("cloth", "cloth", ClothGrid((.1, .1), (3, 3)))])
    with pytest.raises(SelectionError, match="cannot preserve native USD collision groups") as exc:
        initialize(isaac_world(soft_scene, physics=isaac_backend, num_envs=2))
    assert exc.value.items[0].rule_id == "physics.isaac.clone_groups.unsupported"


@pytest.mark.gpu
def test_fixed_robot_teleport_survives_step(isaac_backend, isaac_world):
    backend = isaac_backend
    from unienv_sim.conformance.scenes import arm_scene, host, initialize

    world = isaac_world(arm_scene(), physics=backend, num_envs=2)
    initialize(world)
    before = host(world.body_poses("arm")).copy()
    world.write_state({"arm": {"root_pose": [[.4, 0, .5, 1, 0, 0, 0]]}}, mask=[False, True])
    after = host(world.body_poses("arm"))
    np.testing.assert_allclose(after[1, :, :3] - before[1, :, :3],
                               np.broadcast_to([.4, 0, 0], after[1, :, :3].shape), atol=1.e-6)
    for _ in range(12):
        world.step()
    np.testing.assert_allclose(host(world.state()["arm"]["root_pose"])[:, :3],
                               [[0., 0., .5], [.4, 0., .5]], atol=1.e-5)


@pytest.mark.gpu
@pytest.mark.newton
def test_newton_planar_native_kinematics(isaac_backend, isaac_world):
    backend = isaac_backend
    from unienv_sim import Asset, Fixed, Pose, RobotSpec, SceneSpec
    from unienv_sim.assets import AssetIR, Inertial, Joint, Link
    from unienv_sim.conformance.scenes import host, initialize
    from unienv_sim_isaaclab._binding import wxyz

    ir = AssetIR("planar", "base", (Link("base"), Link("child", Inertial(.5, inertia=(.1, .1, .1, 0, 0, 0)))),
                 (Joint("plane", "planar", "base", "child", axis=(.6, 0., .8), pivot=(.03, .02, .1)),))
    scene = SceneSpec(.02, robots=[RobotSpec("robot", Asset(ir), base_pose=Pose((0, 0, 1)),
                                            initial_joint_positions={"plane": Fixed((.07, .13, .6))})])
    world = isaac_world(scene, physics=backend, num_envs=2)
    initialize(world)
    world.write_state({"robot": {"joint_vel": [[.12, -.3, .2]]}}, mask=[True, False])
    for _ in range(4):
        world.step()
    bind = world._rigids["robot"]
    native = bind.native.data.body_link_pose_w.torch[:, list(bind.index.native_body_ids), :]
    portable = host(world.body_poses("robot"))
    np.testing.assert_allclose(host(native[..., :3] - world._origins[:, None]), portable[..., :3], atol=1.e-5)
    native_q = host(wxyz(native[..., 3:]))
    np.testing.assert_allclose(np.abs((native_q * portable[..., 3:]).sum(-1)), 1., atol=1.e-5)


@pytest.mark.parametrize("kind, offset, height", [("plane", 0., .09), ("weld", .4, .18)])
@pytest.mark.gpu
def test_masked_fixed_plane_and_welded_support(kind, offset, height, isaac_backend, isaac_world):
    backend = isaac_backend
    from dataclasses import replace

    from unienv_sim import Asset, ObjectSpec, Pose, SceneSpec
    from unienv_sim.assets import AssetIR, Joint
    from unienv_sim.conformance.scenes import asset, host, initialize

    box = asset("box.urdf")
    if kind == "plane":
        support = asset("floor.xml")
    else:
        link, = box.ir.links
        support = Asset(AssetIR("welded", link.name, (link, replace(link, name="other")), (
            Joint("weld", "fixed", link.name, "other", Pose((offset, 0., 0.))),)))
    scene = SceneSpec(.02, objects=[ObjectSpec("support", support, fixed=True),
                                   ObjectSpec("drop", box, pose=Pose((offset, 0., 1.)))])
    world = isaac_world(scene, physics=backend, num_envs=2)
    initialize(world)
    world.write_state({"support": {"root_pose": [[0., 0., .4, 1., 0., 0., 0.]]}}, mask=[False, True])
    if kind == "weld":
        np.testing.assert_allclose(host(world.body_poses("support"))[:, 1, :3], [[offset, 0., 0.], [offset, 0., .4]])
    for _ in range(160):
        world.step()
    np.testing.assert_allclose(host(world.state()["drop"]["root_pose"])[:, 2], [height, height + .4], atol=.02)


@pytest.mark.gpu
def test_dynamic_slot_parking_across_edits_and_resets(isaac_backend, isaac_world):
    import torch
    from unienv_sim import ObjectSlot, ObjectSpec, Pose, SceneSpec
    from unienv_sim.conformance.scenes import asset, host, initialize

    box = asset("box.urdf")
    slot = ObjectSlot("slot", [ObjectSpec("a", box, pose=Pose((0., 0., 1.))),
                               ObjectSpec("b", box, pose=Pose((0., 0., 2.)))],
                      p=[1., 0.], allow_empty=True, mode="park")
    world = initialize(isaac_world(SceneSpec(.02, slots=[slot]), physics=isaac_backend, num_envs=3))

    def check(choices):
        for _ in range(3):
            world.step()
            np.testing.assert_array_equal(host(world.state()["slot"]["choice"]), choices)
            for i, key in enumerate(("slot/a", "slot/b")):
                # Recompute the old tick's parking writes independently. Portable
                # reads hide the physical parked bodies behind their saved state.
                data = world._rigids[key].native.data
                rows = np.flatnonzero(np.asarray(choices) != i)
                if len(rows):
                    pose = world.slot_parking_pose("slot", i, len(rows))
                    expected = torch.cat((pose[:, :3] + world._origins[rows], pose[:, 4:], pose[:, 3:4]), 1)
                    assert torch.equal(data.root_link_pose_w.torch[rows], expected)
                    assert not data.root_link_vel_w.torch[rows].any()
                active = np.flatnonzero(np.asarray(choices) == i)
                assert (data.root_link_vel_w.torch[active, 2] < 0.).all()

    check([0, 0, 0])
    world.write_state({"slot": {"choice": [-1, 1]}}, mask=[True, False, True])
    check([-1, 0, 1])
    checkpoint = world.native_state() if world.capabilities.native_checkpoint else None
    world.reset(mask=[True, False, False])
    check([0, 0, 1])
    world.write_state({"slot": {"choice": [1, 1, 1]}})
    check([1, 1, 1])
    if checkpoint is not None:
        world.write_native_state(checkpoint)
        check([-1, 0, 1])
    world.reset()
    check([0, 0, 0])


@pytest.mark.parametrize("split", [False, True])
@pytest.mark.gpu
def test_masked_slot_switch_changes_segmentation(split, isaac_backend, isaac_world):
    backend = isaac_backend
    from unienv_sim import CameraSpec, Intrinsics, ObjectSlot, ObjectSpec, Pose, SceneSpec
    from unienv_sim.conformance.scenes import asset, host, initialize

    box = asset("box.urdf")
    scene = SceneSpec(.02, slots=[ObjectSlot("slot", [
        ObjectSpec("front", box, fixed=True, pose=Pose((0., 0., 1.5))),
        ObjectSpec("back", box, fixed=True, pose=Pose((0., 0., 2.))),
    ], mode="park", p=[1, 0])], cameras=[CameraSpec("view", (48, 48), Intrinsics(52., 52., 24., 24.),
                                                   outputs={"seg_visual": None, "depth": None})])
    world = isaac_world(scene, physics="reference" if split else backend, render=backend, num_envs=2)
    initialize(world)
    pipeline = world.render_pipeline
    before = pipeline.render(["view"])["view"]
    # A split renderer consumes the physics world's portable pose. Write
    # the new pose explicitly, since different physics adapters may retain
    # the alias pose on a choice-only write for shared-layout slots.
    world.write_state({"slot": {"choice": [1], "root_pose": [[0., 0., 2., 1., 0., 0., 0.]]}},
                      mask=[False, True])
    after = pipeline.render(["view"])["view"]
    # Validate the restored fixed variant immediately, without stepping.
    np.testing.assert_allclose(host(before["depth"])[:, 24, 24], [1.41, 1.41], atol=.02)
    np.testing.assert_allclose(host(after["depth"])[:, 24, 24], [1.41, 1.91], atol=.02)
    ids = host(after["seg_visual"])[:, 24, 24]
    table = pipeline.segmentation_labels("view", "visual")
    assert table[ids[0]].startswith("slot.front/") and table[ids[1]].startswith("slot.back/"), table


@pytest.mark.gpu
def test_recordable_native_wrench_and_ray_caster(isaac_backend, isaac_world):
    backend = isaac_backend
    from unienv_sim import Asset, AssetIR, NativeElement, ObjectSpec, Pose
    from unienv_sim.assets.ir import CollisionGeom, Inertial, Link, TriangleMesh
    from unienv_sim.conformance.scenes import host, initialize
    from unienv_sim.conformance.helpers import sensor_case

    import trimesh

    # Use a closed, thick mesh: the MJWarp solver rejects planar trimeshes.
    mesh = trimesh.creation.box(extents=(8., .1, 4.))
    wall_shape = TriangleMesh(tuple(map(tuple, mesh.vertices)), tuple(map(tuple, mesh.faces)))
    wall = Asset(AssetIR("wall", "wall", (Link("wall", Inertial(1.), collisions=(
        CollisionGeom("surface", wall_shape, mesh_approximation="convex_hull"),)),)))
    scene, _ = sensor_case("JointTorque")
    scene.objects = (ObjectSpec("wall", wall, Pose((0., 2.05, .5)), fixed=True),)
    world = isaac_world(scene, physics=backend, num_envs=2)
    caster = {"type": "range", "mount": ["rig", "base"], "position": [0., 0., .5],
              "directions": [[0., 1., 0.], [0., -1., 0.]], "max_range": 5.}

    world.scene.add_native_element(NativeElement("load_cell", backend, "sensor",
                                                {"type": "joint_wrench", "mount": ["rig", "load"]}))
    if backend != "isaaclab-newton":
        # The explicit USD target is part of PhysX routes' native (nonportable) API.
        caster["mesh_prim_path"] = "/World/envs/env_0/Entity1/Asset/Asset/L0_wall/C0_surface"
    world.scene.add_native_element(NativeElement("rays", backend, "sensor", caster))
    initialize(world)
    for _ in range(12):
        world.step()
    wrench = world.native_element("load_cell")
    assert len(wrench.body_names) >= 1
    force = host(wrench.data.force.torch)
    assert force.shape[0] == 2 and np.max(np.linalg.norm(force, axis=-1)) > 1.
    ray = world.native_element("rays")
    def ray_depth():
        if backend == "isaaclab-newton":
            return host(ray.data.ray_distances.torch)
        return np.linalg.norm(host(ray.data.ray_hits_w.torch) - host(ray.data.pos_w.torch)[:, None], axis=-1)

    depth = ray_depth()
    np.testing.assert_allclose(depth[:, 0], 2., atol=.01)
    assert np.isposinf(depth[:, 1]).all()
    assert all(row["status"] == "built" for row in world.build_report()["native_elements"].values())
    if backend != "isaaclab":
        world.write_state({"wall": {"root_pose": [[0., 3.05, .5, 1., 0., 0., 0.]]}}, mask=[False, True])
        ray.update(0., force_recompute=True)
        np.testing.assert_allclose(ray_depth()[:, 0], [2., 3.], atol=.01)


def _scalar_joint_asset(name, joint_type, *, armature=0., friction=0., speed=None, tendons=()):
    from unienv_sim import Asset, Pose
    from unienv_sim.assets.ir import Actuator, AssetIR, CollisionGeom, Inertial, Joint, JointLimits, Link, Sphere

    inertia = Inertial(1., inertia=(1., 1., 1., 0., 0., 0.))
    links = (Link("base", inertia, collisions=(CollisionGeom("base", Sphere(.05)),)),
             Link("load", inertia, collisions=(CollisionGeom("load", Sphere(.05)),)))
    joint = Joint("joint", joint_type, "base", "load", Pose((0, 0, .3)), axis=(1., 0., 0.),
                  limits=JointLimits(-1., 1., velocity=speed), friction=friction, armature=armature)
    return Asset(AssetIR(name, "base", links, (joint,), actuators=(Actuator("motor", "joint", "effort"),),
                         tendons=tendons))


def test_newton_rejects_physical_speed_limit_at_freeze():
    from unienv_sim import ObjectSpec, SceneSpec, make_world

    a = _scalar_joint_asset("limited", "prismatic", speed=.1)
    world = make_world(SceneSpec(.02, objects=[ObjectSpec("limited", a, fixed=True)]), physics="isaaclab-newton",
                       fallback_policy={"*": {"joint.velocity_limit": ["reject"]}})
    with pytest.raises(ValueError, match="isaaclab-newton.*physical joint.velocity_limit.*limited/joint"):
        world.freeze_scene()


@pytest.mark.parametrize(("joint_args", "tendon_args", "message"), [
    ({"armature": -.1}, None, "armature must be finite and nonnegative"),
    ({"friction": float("nan")}, None, "friction must be finite and nonnegative"),
    ({}, {"damping": -1.}, "tendon gains must be finite and nonnegative"),
    ({}, {"range": (1., -1.)}, "requires finite ordered tendon limits"),
])
def test_isaac_invalid_values_are_not_capability_refusals(joint_args, tendon_args, message):
    from unienv_sim import ObjectSpec, SceneSpec, make_world
    from unienv_sim.assets.ir import Tendon

    tendons = () if tendon_args is None else (Tendon("invalid", (("joint", 1.),), **tendon_args),)
    asset = _scalar_joint_asset("bad", "prismatic", tendons=tendons, **joint_args)
    world = make_world(SceneSpec(.02, objects=[ObjectSpec("bad", asset, fixed=True)]), physics="isaaclab")
    try:
        with pytest.raises(ValueError, match=message) as exc:
            world.freeze_scene()
        assert type(exc.value) is ValueError
        assert exc.value.build_report["fallbacks"] == []
    finally:
        world.close()


@pytest.mark.parametrize("joint_type", ["prismatic", "revolute"])
@pytest.mark.gpu
def test_scalar_joint_dynamics_in_si(joint_type, isaac_backend, isaac_world):
    from unienv_sim import ObjectSpec, Pose, SceneSpec
    from unienv_sim.conformance.scenes import host, initialize

    backend = isaac_backend
    params = {"bare": {}, "inertial": {"armature": 1.}, "friction": {"friction": 2.}}
    if backend == "isaaclab":
        params["limit"] = {"speed": .1}
    objects = [ObjectSpec(name, _scalar_joint_asset(name, joint_type, **props), Pose((i, 0, .5)), fixed=True)
               for i, (name, props) in enumerate(params.items())]
    world = isaac_world(SceneSpec(.02, objects=objects), physics=backend, num_envs=2)
    initialize(world)
    world.set_actuator_targets("friction", "effort", [[1.], [-1.]])
    for _ in range(12):
        world.step()
    np.testing.assert_allclose(host(world.state()["friction"]["joint_vel"]), 0., atol=.014)
    world.write_state({"friction": {"joint_pos": [[0.], [0.]], "joint_vel": [[0.], [0.]]}})
    for name in params:
        world.set_actuator_targets(name, "effort", [[4.], [-4.]])
    for _ in range(12):
        world.step()
    state = world.state()
    for name, expected in (("bare", .24), ("inertial", .12), ("friction", .12), ("limit", .1)):
        if name in params:
            np.testing.assert_allclose(host(state[name]["joint_vel"])[:, 0], [expected, -expected], atol=.02,
                                       err_msg=f"{backend} {joint_type} {name}")


@pytest.mark.parametrize(("config", "error"), [
    ({"stiffness": 20., "spring_length": (0., .1), "range": (-.2, .2)}, "interval of spring rest lengths"),
])
@pytest.mark.parametrize("backend", ["isaaclab", "ovphysx"])
def test_physx_refuses_unverified_tendon_forms_at_freeze(config, error, backend):
    from unienv_sim import ObjectSpec, SceneSpec, make_world
    from unienv_sim.assets.ir import Tendon

    a = _scalar_joint_asset("slider", "prismatic", tendons=(Tendon("spring", (("joint", 1.),), **config),))
    world = make_world(SceneSpec(.02, objects=[ObjectSpec("slider", a, fixed=True)]), physics=backend)
    from unienv_sim import SelectionError

    with pytest.raises(SelectionError, match=f"{backend}: slider/spring.*{error}") as exc:
        world.freeze_scene()
    item, = exc.value.items
    assert (item.rule_id, item.consumer, item.subject_id, item.refusal.code) == (
        "physics.isaac.tendon.unsupported", f"{backend}:physics", "entity/slider/spring", "unsupported")
    assert world.build_report()["fallbacks"][0]["rule_id"] == item.rule_id


@pytest.mark.parametrize("joint_type", ["prismatic", "revolute"])
@pytest.mark.gpu
def test_passive_tendon_force_damping_and_limit(joint_type, isaac_backend, isaac_world):
    from unienv_sim import ObjectSpec, Pose, SceneSpec
    from unienv_sim.assets.ir import Actuator, Tendon
    from unienv_sim.conformance.scenes import host, initialize

    backend = isaac_backend
    if backend == "isaaclab-newton":
        from pxr import Usd, UsdPhysics
        from types import SimpleNamespace
        from unienv_sim_isaaclab._tendons import author_tendon_drives, author_tendons

        # A USD relationship deduplicates paths; the coefficient array must
        # describe exactly the same ordered terms for the native split drive.
        stage = Usd.Stage.CreateInMemory()
        root = stage.DefinePrim("/Asset")
        prims = {n: UsdPhysics.RevoluteJoint.Define(stage, f"/Asset/{n}").GetPrim() for n in ("driver", "follower")}
        tendon = Tendon("split", (("driver", .2), ("driver", .3), ("follower", .5)), spring_length=(0., 0.))
        ir = SimpleNamespace(movable_joints=[SimpleNamespace(name=n) for n in prims], tendons=(tendon,))
        split = author_tendons(stage, root, ir, prims, newton=True, driven={"split"})["split"]
        assert split.GetRelationship("mjc:path").GetTargets() == [p.GetPath() for p in prims.values()]
        np.testing.assert_allclose(split.GetAttribute("mjc:path:coef").Get(), [.5, .5])
        # A cancelling unconnected joint is not part of the drive transmission.
        ir.tendons = (Tendon("split", (("driver", .5), ("follower", .25), ("follower", -.25)),
                             spring_length=(0., 0.)),)
        ir.couplings = ()
        tendons = author_tendons(stage, root, ir, prims, newton=True, driven={"split"})
        assert tendons["split"].GetRelationship("mjc:path").GetTargets() == [prims["driver"].GetPath()]
        drive = Actuator("drive", "driver", "position", kp=25., kd=2.5, gear=.5, tendon="split")
        author_tendon_drives(stage, root, ir, {0: drive}, tendons, (), backend)
        native_drive = stage.GetPrimAtPath("/Asset/UniEnvTendonDrive_0")
        assert native_drive.GetAttribute("mjc:gear").Get()[0] == 1.
        assert native_drive.GetAttribute("mjc:gainPrm").Get()[0] == 100.
    variants = {"spring": {"stiffness": 20., "spring_length": (.1, .1)},
                "damper": {"damping": 2.5}, "bare": {}}
    variants["dead_zone"] = {"stiffness": 20., "spring_length": (-.1, .1)}
    if backend == "isaaclab-newton":
        variants["limit"] = {"range": (-.3, .3)}
        variants["spring_repeated"] = variants["spring"]
    objects = []
    for i, (name, cfg) in enumerate(variants.items()):
        terms = (("joint", .5), ("joint", 1.5)) if name == "spring_repeated" else (("joint", 2.),)
        tendons = (Tendon(name, terms, **cfg),) if cfg else ()
        objects.append(ObjectSpec(name, _scalar_joint_asset(name, joint_type, tendons=tendons),
                                  Pose((0., 2.*i, .5)), fixed=True))
    world = isaac_world(SceneSpec(.02, objects=objects), physics=backend, num_envs=2, options={"env_spacing": 12.})
    initialize(world)
    state = {"spring": {"joint_pos": [[.2], [-.1]]}, "damper": {"joint_vel": [[1.], [-1.]]}}
    if "spring_repeated" in variants:
        state["spring_repeated"] = state["spring"]
    if "dead_zone" in variants:
        state["dead_zone"] = {"joint_pos": [[.02], [-.2]]}
    world.write_state(state)
    for _ in range(8):
        world.step()
    state = world.state()
    # Stiffness 20 along a tendon with gearing 2 and initially +/- .3
    # length error gives +/-12 N or N*m at each (unit-inertia) DOF.
    np.testing.assert_allclose(host(state["spring"]["joint_vel"])[:, 0], [-.47, .47], atol=.075)
    if "spring_repeated" in variants:
        np.testing.assert_allclose(host(state["spring_repeated"]["joint_vel"]), host(state["spring"]["joint_vel"]), atol=1e-5)
    # Tendon damping transforms with gearing squared; both rows decay.
    np.testing.assert_allclose(host(state["damper"]["joint_vel"])[:, 0], [.67, -.67], atol=.09)
    if "dead_zone" in variants:
        # One row is inside the length interval; the other sees the same
        # .3 length error as the point-rest spring, with opposite sign.
        np.testing.assert_allclose(host(state["dead_zone"]["joint_vel"])[:, 0], [0., .47], atol=.075)
        assert abs(float(host(state["dead_zone"]["joint_vel"])[0, 0])) < 1e-4
    if "limit" in variants:
        for name in ("bare", "limit"):
            world.set_actuator_targets(name, "effort", [[3.], [-3.]])
        for _ in range(125):
            world.step()
        state = world.state()
        np.testing.assert_allclose(host(state["limit"]["joint_pos"])[:, 0], [.15, -.15], atol=.035)
        assert (np.abs(host(state["bare"]["joint_pos"])) > .4).all()


def test_inherited_usd_material_outside_visual_subtree_keeps_shader(tmp_path):

    # Isolate pxr in its own subprocess; importing standalone USD into the Kit
    # test process before AppLauncher would use the wrong native ABI.
    code = """
from pathlib import Path
from types import SimpleNamespace
import sys
from pxr import Gf, Sdf, Usd, UsdGeom, UsdShade
from unienv_sim.assets.ir import AssetIR, Link
from unienv_sim_isaaclab._usd import attach_visuals

file = sys.argv[1]
src = Usd.Stage.CreateNew(file)
UsdGeom.SetStageUpAxis(src, "Z")
UsdGeom.SetStageMetersPerUnit(src, 1.)
root = UsdGeom.Xform.Define(src, "/Model").GetPrim()
src.SetDefaultPrim(root)
body = UsdGeom.Xform.Define(src, "/Model/body").GetPrim()
shape = UsdGeom.Cube.Define(src, "/Model/body/shape").GetPrim()
mat = UsdShade.Material.Define(src, "/Model/Looks/MDL")
shader = UsdShade.Shader.Define(src, "/Model/Looks/MDL/Shader")
shader.SetSourceAsset(Sdf.AssetPath("OmniPBR.mdl"), "mdl")
mat.CreateSurfaceOutput("mdl").ConnectToSource(shader.CreateOutput("out", Sdf.ValueTypeNames.Token))
UsdShade.MaterialBindingAPI.Apply(body).Bind(mat)
src.GetRootLayer().Save()
dst = Usd.Stage.CreateInMemory()
parent = UsdGeom.Xform.Define(dst, "/Render/body").GetPrim()
handle = SimpleNamespace(ir=AssetIR("sample", "body", (Link("body"),)), body_map={}, native=True, file=lambda target: file)
attach_visuals(dst, handle, {"body": parent})
shape = dst.GetPrimAtPath("/Render/body/Visual_0")
material, _ = UsdShade.MaterialBindingAPI(shape).ComputeBoundMaterial()
assert material
connected = material.GetSurfaceOutput("mdl").GetConnectedSource()
assert connected and UsdShade.Shader(connected[0].GetPrim()).GetSourceAsset("mdl").path == "OmniPBR.mdl"
"""
    # Use the Kit USD runtime only if its interpreter does not expose standalone
    # pxr; the supported Newton test environment always does.
    if subprocess.run([sys.executable, "-c", "from pxr import Usd"], capture_output=True, check=False).returncode:
        pytest.skip("standalone USD unavailable in this interpreter")
    subprocess.run([sys.executable, "-c", code, str(tmp_path / "native.usda")], check=True)


@pytest.mark.gpu
@pytest.mark.newton
def test_warp_masked_light_edit_keeps_neighbor_pixels(tmp_path, isaac_backend, isaac_world):
    from unienv_sim import CameraSpec, DistantLight, Intrinsics, Lighting, Pose, SceneSpec
    from unienv_sim.conformance.scenes import grey_card, host, initialize

    scene = SceneSpec(.02, objects=[grey_card(tmp_path / "card.urdf")],
                      cameras=[CameraSpec("camera", (32, 32), Intrinsics(32., 32., 16., 16.),
                                          pose=Pose((0., 0., 2.), (0., 1., 0., 0.)), outputs={"rgb": None})],
                      lighting=Lighting(dome=None, lights=[DistantLight("sun", illuminance=450., angle=0.,
                                                                        cast_shadows=True)]))
    world = isaac_world(scene, physics="isaaclab-newton", renderer="warp", num_envs=2)
    initialize(world)
    pipe = world.render_pipeline
    before = host(pipe.render(["camera"])["camera"]["rgb"]).copy()
    pipe.set_light("sun", illuminance=900., mask=[False, True])
    after = host(pipe.render(["camera"])["camera"]["rgb"])
    np.testing.assert_array_equal(after[0], before[0])
    assert after[1, 15:17, 15:17].mean() > before[1, 15:17, 15:17].mean() + 20
    assert any(row["rule_id"] == "lighting.shadows" and row["category"] == "dropped"
               for row in pipe.output_metadata("camera", "rgb")["fallbacks"])


@pytest.mark.gpu
def test_masked_inertial_and_scalar_joint_draws_change_acceleration(isaac_backend, isaac_world):
    from dataclasses import replace

    from unienv_sim import Asset, ObjectSpec, Pose, SceneSpec, Uniform
    from unienv_sim.assets.overrides import AssetOverrides, JointOverride, LinkOverride
    from unienv_sim.conformance.scenes import host, initialize

    backend = isaac_backend
    ir = _scalar_joint_asset("pendulum", "revolute").ir
    asset = Asset(replace(ir, joints=(replace(ir.joints[0], axis=(0, 1, 0)),)))
    patches = {
        "com": AssetOverrides(links={"load": LinkOverride(com=Uniform((.04, 0., 0.), (.12, 0., 0.)))}),
        "inertia": AssetOverrides(links={"load": LinkOverride(inertia=Uniform(
            (.2, .2, .2, 0., .03, 0.), (.6, .6, .6, 0., .03, 0.)))}),
        "armature": AssetOverrides(joints={"joint": JointOverride(armature=Uniform(1., 4.))}),
        "friction": AssetOverrides(joints={"joint": JointOverride(friction=Uniform(.5, 1.4))}),
    }
    objects = [ObjectSpec(name, asset, Pose((i, 0., .7)), fixed=True, overrides=patch)
               for i, (name, patch) in enumerate(patches.items())]
    world = isaac_world(SceneSpec(.005, objects=objects), physics=backend, num_envs=3, seed=29)
    initialize(world)
    dt = world.world_timestep

    def check(mask):
        sample = world.sampled_scene(mask).values
        for name in patches:
            section, key = ("links", "load") if name in {"com", "inertia"} else ("joints", "joint")
            draw = sample[name]["overrides"][section][key][name]
            if name == "com":
                expected = 9.81 * draw[:, 0] / (1. + draw[:, 0]**2)
            elif name == "inertia":
                expected = 3. / draw[:, 1]
            elif name == "armature":
                expected = 3. / (1. + draw)
            else:
                expected = 3. - draw
            np.testing.assert_allclose(host(world.state(mask=mask)[name]["joint_vel"])[:, 0],
                                       expected * dt, rtol=.055, atol=1e-5, err_msg=name)

    for name in patches.keys() - {"com"}:
        world.set_actuator_targets(name, "effort", [[3.]] * 3)
    world.step()
    check(None)
    mask = np.array([True, False, True])
    control = host(world.state(mask=~mask)["friction"]["joint_vel"]).copy()
    before_draws = {name: data["overrides"] for name, data in world.sampled_scene(~mask).values.items()
                    if name in patches}
    world.reset(mask=mask)
    np.testing.assert_array_equal(host(world.state(mask=~mask)["friction"]["joint_vel"]), control)
    for name in patches.keys() - {"com"}:
        world.set_actuator_targets(name, "effort", [[3.]] * 2, mask=mask)
    world.step()
    check(mask)
    for name, data in before_draws.items():
        section, key = ("links", "load") if name in {"com", "inertia"} else ("joints", "joint")
        np.testing.assert_array_equal(world.sampled_scene(~mask).values[name]["overrides"][section][key][name],
                                      data[section][key][name])
    np.testing.assert_allclose(host(world.state(mask=~mask)["friction"]["joint_vel"]), 2. * control, rtol=.05)


@pytest.mark.gpu
@pytest.mark.kit
def test_rtx_ranked_mdl_and_preview_emissive_reach_pixels(tmp_path, isaac_backend, isaac_world):
    from unienv_sim import (Alternative, Alternatives, Asset, CameraSpec, Intrinsics, Lighting, ObjectSpec,
                            Pose, SceneSpec)
    from unienv_sim.assets import AssetOverrides, GeomOverride, PBRMaterial
    from unienv_sim.conformance.scenes import host, initialize
    from unienv_sim_isaaclab._runtime import prepare_kit_assets

    prepare_kit_assets()
    from pxr import Gf, Sdf, Usd, UsdShade

    canonical = tmp_path / "card.urdf"
    canonical.write_text('''<robot name="panel"><link name="base">
      <visual name="panel"><geometry><box size=".5 .5 .05"/></geometry></visual>
      <collision name="solid"><geometry><box size=".5 .5 .05"/></geometry></collision>
    </link></robot>''')
    model = Asset.load(canonical)
    native = model.export("usd", tmp_path / "native", role="render").path
    src = Usd.Stage.Open(str(native))
    root = src.GetDefaultPrim()
    body = next(p for p in src.Traverse() if p.GetCustomDataByKey("unienvSimLink"))
    material = UsdShade.Material.Define(src, root.GetPath().AppendPath("Looks/Builtin"))
    shader = UsdShade.Shader.Define(src, material.GetPath().AppendChild("Shader"))
    shader.SetSourceAsset(Sdf.AssetPath("OmniEmissive.mdl"), "mdl")
    shader.SetSourceAssetSubIdentifier("OmniEmissive", "mdl")
    shader.CreateInput("emissive_color", Sdf.ValueTypeNames.Color3f).Set(Gf.Vec3f(.02, .9, .02))
    material.CreateSurfaceOutput("mdl").ConnectToSource(shader.CreateOutput("out", Sdf.ValueTypeNames.Token))
    UsdShade.MaterialBindingAPI.Apply(body).Bind(material, bindingStrength=UsdShade.Tokens.strongerThanDescendants)
    src.GetRootLayer().Save()
    model = Asset.load({"*": canonical, "isaaclab:render": Alternatives(
        Alternative(10, native, "mdl"), Alternative(0, canonical, "portable"))})

    red = PBRMaterial(base_color=(0., 0., 0., 1.), emissive=(.75, .01, .01))
    opaque = PBRMaterial(base_color=(0., 0., .5, 1.))
    patch = AssetOverrides(geoms={"base/panel": GeomOverride(material=Alternatives(
        Alternative(10, red, "emissive"), Alternative(0, opaque, "dark")))})
    objects = [ObjectSpec("native", model, Pose((0., 0., 1.5)), fixed=True),
               ObjectSpec("preview", canonical, Pose((1., 0., 1.5)), overrides=patch, fixed=True),
               ObjectSpec("control", canonical, Pose((2., 0., 1.5)), fixed=True)]
    names = [obj.name for obj in objects]
    cameras = [CameraSpec(f"cam_{name}", (32, 32), Intrinsics(25, 25, 16, 16), pose=Pose((float(i), 0., 0.)),
                          outputs={"rgb": "isaaclab.rtx"}) for i, name in enumerate(names)]
    world = isaac_world(SceneSpec(.02, objects=objects, cameras=cameras, lighting=Lighting(dome=None)),
                       physics="isaaclab", render="isaaclab")
    initialize(world)
    pipe = world.render_pipeline
    rendered = pipe.render([camera.name for camera in cameras])
    centers = {name: host(rendered[f"cam_{name}"]["rgb"])[0, 14:18, 14:18].mean((0, 1)) for name in names}
    source = pipe.output_metadata("cam_native", "rgb")["asset_sources"]["native"]
    assert source["option"] == "mdl" and not source["fallback_items"], source
    assert any(item["rule_id"] == "asset.mdl_material.native_source" and item["category"] == "native"
               for item in source["decisions"]), source
    preview = pipe.output_metadata("cam_preview", "rgb")["materials"]["preview"]["base/panel"]
    assert preview["option"] == "emissive" and not preview["fallback_items"], preview
    assert centers["native"][1] > 30 + max(centers["native"][0], centers["native"][2]), centers
    assert centers["preview"][0] > 30 + max(centers["preview"][1], centers["preview"][2]), centers
    assert centers["control"].max() <= 3., centers


@pytest.mark.gpu
@pytest.mark.newton
def test_warp_gaussian_rgb_uses_native_depth_order_and_keeps_dark_rigid(tmp_path, isaac_backend):
    from unienv_sim import CameraSpec, Intrinsics, Lighting, ObjectSpec, Pose, SceneSpec, SplatSpec, Uniform, make_world
    from unienv_sim.conformance.scenes import host, initialize
    from unienv_sim_isaaclab._splats import _export_ply

    ply = tmp_path / "emission.ply"
    from unienv_sim.conformance.helpers import write_gaussian_ply

    columns = ["x", "y", "z", "nx", "ny", "nz", "f_dc_0", "f_dc_1", "f_dc_2", "opacity",
               "scale_0", "scale_1", "scale_2", "rot_0", "rot_1", "rot_2", "rot_3"]
    write_gaussian_ply(ply, columns,
                       [[0., 0., 0., 0., 0., 0., 1.77, -1.77, -1.77, 8., -1.8, -1.8, -2.5, 1., 0., 0., 0.]])

    card = tmp_path / "occ.urdf"
    card.write_text('''<robot name="occluder"><link name="base"><visual><geometry><box size=".16 .16 .05"/>
        </geometry></visual><collision><geometry><box size=".16 .16 .05"/></geometry></collision></link></robot>''')
    camera = CameraSpec("camera", (64, 64), Intrinsics(80., 80., 32., 32.), outputs={"rgb": None})
    spec = SceneSpec(.02, objects=[ObjectSpec("block", card, pose=Pose((0., 0., 1.5)), fixed=True)],
                     cameras=[camera], lighting=Lighting(dome=None),
                     splats=[SplatSpec("cloud", str(ply), Uniform(Pose((-.06, 0., 2.)), Pose((.06, 0., 2.))))])
    world = make_world(spec, physics="isaaclab-newton", renderer="warp", num_envs=2, seed=11)
    try:
        initialize(world)
        path = _export_ply(ply)
        assert path.stat().st_mtime_ns == _export_ply(ply).stat().st_mtime_ns
        rgb = host(world.render_pipeline.render(["camera"])["camera"]["rgb"])
        assert (rgb[:, 31:33, 31:33] == 0).all()  # The nearer unlit card is not classified as a splat.
        assert (rgb[..., 0].max(axis=(1, 2)) > 140).all()
        item, = [item for item in world.build_report()["isaac_parity"] if item["feature"] == "splat.rgb"]
        assert item["category"] == "approximated" and item["consumer"] == "isaaclab-newton.warp"
        assert item in world.render_pipeline.output_metadata("camera", "rgb")["fallbacks"]
    finally:
        world.close()
    camera.outputs["depth"] = None
    with pytest.raises(ValueError, match="'depth' is not available with Gaussian splats"):
        make_world(spec, physics="isaaclab-newton", renderer="warp", num_envs=2).freeze_scene()


@pytest.mark.newton
def test_newton_native_usd_restitution_is_mapped(isaac_backend):
    from pxr import Usd, UsdGeom, UsdPhysics, UsdShade
    from isaaclab_newton.sim.schemas import MujocoCollisionCfg, apply_mujoco_collision
    from unienv_sim import SelectionError
    from unienv_sim_isaaclab._usd import _newton_restitution

    stage = Usd.Stage.CreateInMemory()
    collider = UsdGeom.Cube.Define(stage, "/Collider").GetPrim()
    UsdPhysics.CollisionAPI.Apply(collider)
    material = UsdShade.Material.Define(stage, "/PhysMaterial")
    attr = UsdPhysics.MaterialAPI.Apply(material.GetPrim()).CreateRestitutionAttr(.65)
    UsdShade.MaterialBindingAPI.Apply(collider).Bind(material, materialPurpose="physics")
    assert list(_newton_restitution([collider])) == ["/Collider"]
    ref = collider.GetAttribute("mjc:solref")
    assert tuple(ref.Get()) == pytest.approx((.02, .1358512), abs=1e-5)
    # A native contact reference takes precedence over material restitution.
    assert apply_mujoco_collision(MujocoCollisionCfg(solref=(.02, .6)), "/Collider", stage=stage)
    assert list(_newton_restitution([collider])) == []
    assert tuple(ref.Get()) == pytest.approx((.02, .6))
    ref.Clear()
    attr.Set(.65, 0.)
    attr.Set(.9, 1.)
    with pytest.raises(SelectionError, match="time-varying USD restitution"):
        list(_newton_restitution([collider]))


@pytest.mark.gpu
@pytest.mark.physx
def test_physx_passive_damping_preserves_position_caps_and_velocity_feed_in(isaac_backend, isaac_world):
    from dataclasses import replace

    from unienv_sim import Asset, ObjectSpec, Pose, SceneSpec, Uniform
    from unienv_sim.assets.overrides import AssetOverrides, JointOverride
    from unienv_sim.conformance.scenes import host, initialize

    template = _scalar_joint_asset("damper", "prismatic").ir
    joint = template.joints[0]
    actuator = template.actuators[0]
    unlimited = Asset(replace(template, joints=(replace(joint, damping=3.),),
                              actuators=(replace(actuator, kind="position", kp=10., kd=2.),)))
    capped = Asset(replace(unlimited.ir, actuators=(replace(unlimited.ir.actuators[0], effort_limit=.4),)))
    velocity = Asset(replace(unlimited.ir, actuators=(replace(actuator, kind="velocity", kd=2.),)))
    sampled = Asset(replace(unlimited.ir, joints=(replace(joint, damping=0.),)))
    patch = AssetOverrides(joints={"joint": JointOverride(damping=Uniform(1., 5.))})
    objects = [ObjectSpec(key, model, Pose((i, 0., .7)), fixed=True, overrides=patch if key == "sampled" else None)
               for i, (key, model) in enumerate((("unlimited", unlimited), ("capped", capped),
                                                 ("velocity", velocity), ("sampled", sampled)))]
    world = isaac_world(SceneSpec(.005, objects=objects), physics=isaac_backend, num_envs=2, seed=23)
    initialize(world)
    dt = world.world_timestep
    world.write_state({"unlimited": {"joint_vel": [[1.], [-1.]]},
                       "capped": {"joint_pos": [[.5], [-.5]], "joint_vel": [[1.], [-1.]]},
                       "sampled": {"joint_vel": [[1.], [-1.]]}})
    world.set_actuator_targets("velocity", "velocity", [[1.], [-1.]])
    world.step()
    state = world.state()
    sign = np.array([1., -1.])
    np.testing.assert_allclose(host(state["unlimited"]["joint_vel"])[:, 0], sign/(1. + 5.*dt), atol=.002)
    # Passive damping must act in addition to the saturated servo effort.
    np.testing.assert_allclose(host(state["capped"]["joint_vel"])[:, 0], sign*(1. - 3.4*dt), atol=.002)
    # At rest the damping coefficient cannot contribute to the requested target force.
    np.testing.assert_allclose(host(state["velocity"]["joint_vel"])[:, 0], sign*2.*dt, atol=.001)

    def draw():
        return world.sampled_scene().values["sampled"]["overrides"]["joints"]["joint"]["damping"]

    initial = draw().copy()
    np.testing.assert_allclose(host(state["sampled"]["joint_vel"])[:, 0], sign/(1. + (2. + initial)*dt), atol=.002)
    world.reset(mask=[True, False])
    refreshed = draw()
    assert refreshed[0] != initial[0] and refreshed[1] == initial[1]
    world.write_state({"sampled": {"joint_vel": [[1.], [-1.]]}})
    world.step()
    np.testing.assert_allclose(host(world.state()["sampled"]["joint_vel"])[:, 0],
                               sign/(1. + (2. + refreshed)*dt), atol=.002)


@pytest.mark.gpu
def test_public_gpu_shape_validation_is_atomic_and_snapshots_are_detached(isaac_backend, isaac_world):
    backend = isaac_backend
    import torch

    from unienv_sim.conformance.scenes import arm_scene, initialize
    from unienv_sim.state import fields as f

    world = initialize(isaac_world(arm_scene(), physics=backend, num_envs=3))
    before = world.state()["arm"]
    q = before[f.JOINT_POS].clone()
    mask = torch.tensor([False, True, False], device=world.device)
    bad = before[f.JOINT_VEL][:2].clone()
    with pytest.raises(ValueError, match="(?i)shape"):
        world.write_state({"arm": {f.JOINT_POS: q[1:2] + .1, f.JOINT_VEL: bad}}, mask=mask)
    with pytest.raises(ValueError, match="(?i)shape"):
        world.set_actuator_targets("arm", "position", bad, mask=mask)
    torch.testing.assert_close(world.state()["arm"][f.JOINT_POS], q)
    world.write_state({"arm": {f.JOINT_POS: q[1:2] + .1}}, mask=mask)
    after = world.state()["arm"][f.JOINT_POS]
    torch.testing.assert_close(before[f.JOINT_POS], q)
    torch.testing.assert_close(after[::2], q[::2])
    torch.testing.assert_close(after[1], q[1] + .1)


@pytest.mark.gpu
def test_static_camera_upload_once_but_scene_depth_refreshes(monkeypatch, isaac_backend, isaac_world):
    backend = isaac_backend
    from unienv_sim import CameraSpec, Intrinsics, ObjectSpec, Pose, SceneSpec
    from unienv_sim.conformance.scenes import asset, host, initialize
    from unienv_sim.state import fields as f

    scene = SceneSpec(.02, objects=[ObjectSpec("box", asset("box.urdf"), fixed=True, pose=Pose((0, 0, 1.)))],
                      cameras=[CameraSpec("camera", (32, 32), Intrinsics(40, 40, 15.5, 15.5), outputs={"depth": None})])
    world = initialize(isaac_world(scene, physics=backend, num_envs=2))
    camera = world._cameras.cameras["camera"]
    original, calls = camera.set_world_poses, []

    def observe(*args, **kwargs):
        calls.append(1)
        return original(*args, **kwargs)

    monkeypatch.setattr(camera, "set_world_poses", observe)
    pipe = world.render_pipeline
    mask = np.array([False, True])
    def draw(which=None):
        return host(pipe.render(["camera"], mask=which)["camera"]["depth"])[:, 16, 16].copy()

    old = draw()
    world.write_state({"box": {f.ROOT_POSE: np.array([[0., 0., 1.25, 1., 0., 0., 0.]], np.float32)}}, mask=mask)
    assert len(calls) == 1
    np.testing.assert_allclose(draw(mask), old[1:] + .25, atol=.002)
    np.testing.assert_allclose(draw(~mask), old[:1], atol=.002)
    assert len(calls) == 1
    pipe.set_camera_pose("camera", Pose((0., 0., .1)), mask=mask)
    np.testing.assert_allclose(draw(), old + [0., .15], atol=.002)
    assert len(calls) == 2


@pytest.mark.gpu
def test_native_imu_orientation_after_masked_write_without_solver_tick(isaac_backend):
    backend = isaac_backend
    from unienv_sim import Pose, make_env, make_world
    from unienv_sim.conformance.scenes import host
    from unienv_sim.conformance.helpers import sensor_case
    from unienv_sim.nodes import IMUNode
    from unienv_sim.state import fields as f
    from unienv_sim.state.kinematics import compose_pose

    scene, params = sensor_case("IMU", backend)
    world = make_world(scene, physics=backend, num_envs=2)
    local = Pose(quat=(np.sqrt(.5), np.sqrt(.5), 0., 0.))
    imu = IMUNode(world, "sensor", pose=local, **params)
    env = make_env(world, [imu])
    try:
        env.reset()
        env.step(None)
        before = host(imu.get_observation()["orientation"]).copy()
        world.write_state({"rig": {f.JOINT_POS: np.array([[.4]], dtype=np.float32),
                                   f.JOINT_VEL: np.array([[.8]], dtype=np.float32)}}, mask=[False, True])
        result = imu.get_observation()
        pose = host(world.body_poses("rig"))[:, world.index["rig"].body_names.index("load")]
        expected = compose_pose(pose, np.array((*local.position, *local.quat)))[:, 3:]
        observed = host(result["orientation"])
        np.testing.assert_allclose(np.abs(np.sum(observed * expected, axis=1)), 1., atol=1e-5)
        np.testing.assert_allclose(observed[0], before[0], atol=1e-6)
        np.testing.assert_allclose(host(result["angular_velocity"])[1], [0, .8, 0], atol=1e-5)
        assert np.isnan(host(result["specific_force"])[1]).all()
    finally:
        env.close()


@pytest.mark.gpu
def test_host_state_validation_and_mutable_host_mask(isaac_backend, isaac_world):
    backend = isaac_backend
    from unienv_sim.conformance.scenes import arm_scene, host, initialize
    from unienv_sim.state import fields as f

    world = initialize(isaac_world(arm_scene(), physics=backend, num_envs=3))
    old = {name: host(value).copy() for name, value in world.state()["arm"].items()}
    mask = np.array([True, False, False])
    possible = {f.JOINT_POS: old[f.JOINT_POS][:1] + .08}
    for field, bad, message in (
        (f.JOINT_VEL, np.zeros((2, 2)), "shape"),
        (f.JOINT_VEL, np.full_like(old[f.JOINT_VEL][:1], np.nan), "Nonfinite"),
        (f.ROOT_POSE, np.zeros((1, 7)), "Zero quaternion"),
        (f.ROOT_POSE, np.zeros((1, 6)), "shape"),
        (f.ROOT_TWIST, np.ones((1, 5)), "shape"),
    ):
        with pytest.raises(ValueError, match=message):
            world.write_state({"arm": {**possible, field: bad}}, mask=mask)
    np.testing.assert_array_equal(host(world.state()["arm"][f.JOINT_POS]), old[f.JOINT_POS])
    world.write_state({"arm": possible}, mask=mask)
    held = host(world.state(mask=mask)["arm"][f.JOINT_POS])
    mask[:] = [False, False, True]
    world.write_state({"arm": {f.JOINT_POS: old[f.JOINT_POS][2:] - .04}}, mask=mask)
    expected = old[f.JOINT_POS].copy()
    expected[0] += .08
    expected[2] -= .04
    np.testing.assert_allclose(host(world.state()["arm"][f.JOINT_POS]), expected, atol=1e-6)
    np.testing.assert_allclose(held, expected[:1], atol=1e-6)



def test_scaled_asset_retains_value_hash_and_empty_overrides():
    from unienv_sim.assets import AssetOverrides
    from unienv_sim_isaaclab._scale import ScaledAsset

    a = ScaledAsset("ir", "physics", "isaaclab:physics", "box")
    b = ScaledAsset("ir", "physics", "isaaclab:physics", "box", decisions={"usd": "cached"})
    assert a.overrides == AssetOverrides()
    assert a == b and hash(a) == hash(b)


@pytest.mark.parametrize("backend", ["isaaclab", "isaaclab-newton", "ovphysx"])
def test_isaac_eef_defaults_to_portable_without_loading_simulator(backend):
    from types import SimpleNamespace

    from unienv_sim.controllers import EEFPoseController
    from unienv_sim.controllers.ik import PortableIK

    pytest.importorskip("torch")
    from unienv_sim_isaaclab.controllers import IsaacDifferentialIK, IsaacEEFPoseController

    world = SimpleNamespace(backend_name=backend, scene=SimpleNamespace(control_dt=.02))
    args = (world, "eef", "robot", "tcp")
    assert isinstance(EEFPoseController(*args).solver, PortableIK)
    assert isinstance(IsaacEEFPoseController(*args).solver, PortableIK)
    assert isinstance(EEFPoseController(*args, solver="native").solver, IsaacDifferentialIK)


def test_native_isaac_solver_rejects_missing_gripper_command_without_loading_kit():
    from types import SimpleNamespace

    pytest.importorskip("torch")
    from unienv_sim_isaaclab.controllers import IsaacDifferentialIK, IsaacEEFPoseController

    controller = SimpleNamespace(gripper_joints=("finger",))
    world = SimpleNamespace(_rows=lambda mask: [0] if mask is None else [])
    solver = IsaacEEFPoseController.native_solver_factory(world, controller)
    assert isinstance(solver, IsaacDifferentialIK) and solver.uses_gripper_command
    with pytest.raises(TypeError, match="require a packed gripper_command"):
        solver.solve(None, None)
    assert solver.solve(None, np.zeros((1, 2)), mask=[False]).shape == (0, 2)


@pytest.mark.gpu
@pytest.mark.parametrize("coupling", ["two_way", "one_way"])
def test_deformable_gripper_reaction(isaac_backend, isaac_world, coupling):
    """Two prismatic fingers squeeze a solid; the solid also resists the drive."""
    from unienv_sim import Asset, DeformableMaterial, DeformableSpec, PhysicsSpec, Pose, RobotSpec, SceneSpec, VolumeGrid
    from unienv_sim.assets import Actuator, AssetIR, Box, CollisionGeom, Inertial, Joint, JointLimits, Link
    from unienv_sim.conformance.scenes import host, initialize

    if isaac_backend != "isaaclab-newton" and coupling == "one_way":
        pytest.skip("PhysX does not offer one-way coupling")
    fingers = ("left", "right")
    pad = Box((.025, .18, .18))
    links = (Link("base"), *(Link(n, Inertial(.5, inertia=(.001, .001, .001, 0, 0, 0)),
                                   collisions=(CollisionGeom("pad", pad),)) for n in fingers))
    joints = tuple(Joint(n, "prismatic", "base", n, Pose((s * .105, 0, .4)), axis=(-s, 0., 0.), limits=JointLimits(0., .06))
                   for n, s in zip(fingers, (-1, 1), strict=True))
    actuators = tuple(Actuator(n, n, "position", kp=180., kd=10.) for n in fingers)
    robot = RobotSpec("hand", Asset(AssetIR("gripper", "base", links, joints, actuators=actuators)))
    block = DeformableSpec("block", "volume", VolumeGrid((.14, .12, .12), (3, 3, 3)),
                           material=DeformableMaterial(youngs_modulus=1e4, damping=.003), pose=Pose((0, 0, .4)),
                           coupling=coupling)
    # Lagged feedback in this low-mass fixture needs a smaller tick than the
    # stock spinning-up task; the PhysX probe keeps its original 5 ms tick.
    options = {"timestep": .001} if isaac_backend == "isaaclab-newton" else None
    world = isaac_world(SceneSpec(.005, robots=[robot], deformables=[block], physics=PhysicsSpec(gravity=(0, 0, 0))),
                        physics=isaac_backend, num_envs=2, options=options)
    initialize(world)
    block_state = host(world.state()["block"]["vertex_pos"]).copy()
    world.write_state({"block": {"vertex_pos": block_state[:1] + [0, 1, 0]}}, mask=[True, False])
    dt = world.world_timestep
    samples = []
    for tick in range(round(.45 / dt)):
        # Lagged feedback can oscillate. Compare the late closing window,
        # not an arbitrary single-frame impulse peak.
        target = min(.042, tick * dt * .12)
        world.write_state({"hand": {"actuator_target_pos": [[target, target], [target, target]]}})
        world.step()
        if tick * dt >= .36:
            packet = world.state()
            samples.append((np.ptp(host(packet["block"]["vertex_pos"])[..., 0], axis=1),
                            host(packet["hand"]["joint_pos"]).sum(axis=1)))
    widths, closure = np.mean(samples, axis=0)
    minimum_width = np.min([width[1] for width, _ in samples])
    print(f"{coupling}: gripper mean width unloaded/loaded={widths.tolist()}, "
          f"loaded minimum={minimum_width:.6f}, mean closure={closure.tolist()}")
    np.testing.assert_allclose(widths[0], .14, atol=.003)
    assert minimum_width < widths[0] - .001
    assert closure[0] > .07
    if coupling == "two_way":
        assert .005 < closure[1] < closure[0] - .002
    else:
        np.testing.assert_allclose(closure[1], closure[0], atol=.0005)



@pytest.mark.parametrize("backend", ["isaaclab", "ovphysx"])
def test_deformable_rod_refusal(backend):
    from unienv_sim import DeformableSpec, Rod, SceneSpec, make_world
    from unienv_sim.errors import UnsupportedError

    with pytest.raises(UnsupportedError, match="no cable asset") as result:
        make_world(SceneSpec(.01, deformables=[DeformableSpec("rod", "rod", Rod(.1, 4))]),
                   physics=backend).freeze_scene()
    assert result.value.items[0].feature == "deformable.solver"
    assert result.value.items[0].category == "refused"


def test_deformable_material_parameters():
    from unienv_sim import ClothGrid, DeformableMaterial, DeformableSpec, VolumeGrid
    from unienv_sim_isaaclab._deformables import material_parameters

    solid = DeformableSpec("s", "volume", VolumeGrid((.1, .1, .1), (2, 2, 2)),
                           material=DeformableMaterial(youngs_modulus=20000, poisson_ratio=.25,
                                                       overrides={"isaaclab-newton": {"k_damp": .03}}))
    params = material_parameters("isaaclab-newton", solid)
    assert (params["k_mu"], params["k_lambda"], params["k_damp"]) == (8000, 8000, .03)
    cloth = DeformableSpec("s", "cloth", ClothGrid((.1, .1), (2, 2)),
                           material=DeformableMaterial(stretch_stiffness=20, shear_stiffness=8, thickness=.001))
    params = material_parameters("isaaclab", cloth)
    assert params["youngs_modulus"] == 20000 and params["poissons_ratio"] == .25
    newton = material_parameters("isaaclab-newton", cloth)
    assert (newton["density"], newton["tri_ke"], newton["tri_ka"]) == (1., 8., 20.)


@pytest.mark.gpu
@pytest.mark.parametrize("kind", ["cloth", "volume"])
def test_deformable_attachment_to_articulated_link(kind, isaac_backend, isaac_world):
    from unienv_sim import Asset, Attachment, ClothGrid, DeformableSpec, PhysicsSpec, Pose, RobotSpec, SceneSpec, VolumeGrid
    from unienv_sim.assets import Actuator, AssetIR, Box, CollisionGeom, Inertial, Joint, Link
    from unienv_sim.conformance.scenes import host, initialize

    mass = Inertial(.2, inertia=(.002, .002, .002, 0, 0, 0))
    box = CollisionGeom("pad", Box((.04, .04, .04)))
    rail = Joint("slide", "prismatic", "base", "tip", Pose((-.3, 0, 1)), axis=(0, 1, 0))
    ir = AssetIR("mount", "base", (Link("base", mass), Link("tip", mass, collisions=(box,))), (rail,),
                 actuators=(Actuator("drive", "slide", "position", kp=1000., kd=25.),))
    mount = RobotSpec("mount", Asset(ir))
    grid = ClothGrid((.2, .2), (3, 3)) if kind == "cloth" else VolumeGrid((.2, .2, .16), (2, 2, 2))
    soft = DeformableSpec("soft", kind, grid, pose=Pose((0, 0, 1)), attachments=[Attachment([0], "mount", "tip")])
    world = isaac_world(SceneSpec(.005, robots=[mount], deformables=[soft], physics=PhysicsSpec(gravity=(0, 0, 0))),
                        physics=isaac_backend, num_envs=2)
    initialize(world)
    before = host(world.state()["soft"]["vertex_pos"]).copy()
    world.write_state({"mount": {"actuator_target_pos": [[.035]]}}, mask=[False, True])
    for _ in range(60):
        world.step()
    packet = world.state()
    displacement = host(packet["soft"]["vertex_pos"])[:, 0, 1] - before[:, 0, 1]
    joint = host(packet["mount"]["joint_pos"])[:, 0]
    print(f"{kind} attachment: measured tip {joint}, vertex {displacement}")
    assert joint[1] > .025
    np.testing.assert_allclose(displacement, joint, atol=.003)
    if isaac_backend == "isaaclab-newton":
        decision, = [row for row in world.build_report()["decisions"]
                     if row["rule_id"] == "deformable.attachment.driven_nodal_pin"]
        assert decision["category"] == "approximated"


@pytest.mark.gpu
@pytest.mark.physx
def test_deformable_fixed_attachment_pose_is_immutable(isaac_backend, isaac_world):
    from unienv_sim import Attachment, ClothGrid, DeformableSpec, ObjectSpec, Pose, SceneSpec
    from unienv_sim.conformance.scenes import asset, host, initialize

    d = DeformableSpec("soft", "cloth", ClothGrid((.2, .2), (3, 3)), pose=Pose((0., 0., 1.)),
                       attachments=[Attachment([0], "mount", "box")])
    mount = ObjectSpec("mount", asset("box.urdf"), fixed=True, pose=Pose((-.3, 0., 1.)))
    world = isaac_world(SceneSpec(.01, objects=[mount], deformables=[d]), physics=isaac_backend)
    initialize(world)
    old = host(world.state()["mount"]["root_pose"]).copy()
    world.write_state({"mount": {"root_pose": [[-.3, .03, 1., 1., 0., 0., 0.]]}})
    np.testing.assert_array_equal(host(world.state()["mount"]["root_pose"]), old)


def test_deformable_shading_option_validation():
    from unienv_sim.errors import UnsupportedError
    from unienv_sim_isaaclab._graphics import setup

    with pytest.raises(ValueError, match="deformable_shading must be smooth or flat"):
        setup("isaaclab", {"rtx": None}, {"deformable_shading": "invalid"})
    with pytest.raises(UnsupportedError, match="smooth deformable shading is unavailable") as exc:
        setup("isaaclab-newton", {"warp": None}, {"deformable_shading": "smooth"})
    assert exc.value.items[0].rule_id == "output.isaac.deformable_warp_smooth"


@pytest.mark.gpu
@pytest.mark.kit
@pytest.mark.parametrize("kind", ["cloth", "volume"])
def test_deformable_rtx_shading_pixels(isaac_backend, isaac_world, kind):
    from unienv_sim import (CameraSpec, ClothGrid, DeformableSpec, DistantLight, DomeLight, Intrinsics,
                            Lighting, PhysicsSpec, Pose, SceneSpec, VolumeGrid)
    from unienv_sim.conformance.scenes import host, initialize
    from unienv_sim.state import fields as f

    camera = CameraSpec("cam", (96, 88), Intrinsics(100, 100, 47.5, 43.5),
                        pose=Pose((0, 0, 1.64), (0, 1, 0, 0)), outputs=dict.fromkeys(("rgb", "depth", "seg_entity")))
    light = Lighting(lights=[DistantLight("angled", pose=Pose(quat=(.92387953, -.27059805, .27059805, 0)),
                                         illuminance=1700., cast_shadows=False)], dome=DomeLight(intensity=120.))
    geometry = ClothGrid((.62, .58), (8, 8)) if kind == "cloth" else VolumeGrid((.62, .58, .15), (8, 8, 2))
    cloth = DeformableSpec("cloth", kind, geometry, pose=Pose((0, 0, .7)),
                           color=(.09, .46, .93, 1.))
    scene = SceneSpec(.01, deformables=[cloth], cameras=[camera], lighting=light, physics=PhysicsSpec(gravity=(0, 0, 0)))
    frames = []
    for mode in (None, "flat", "smooth"):
        settings = {"deformable_shading": mode} if mode else {}
        world = initialize(isaac_world(scene, physics=isaac_backend, num_envs=2,
                                       render_options={isaac_backend: settings}))
        try:
            mask = [False, True]
            pos = host(world.state(mask=mask)["cloth"][f.VERTEX_POS]).copy()
            x, y = pos[..., 0].copy(), pos[..., 1].copy()
            pos[..., 2] += .092 * np.sin(12*x + .46) * np.cos(8*y - .31) + .035 * np.sin(17*y)
            world.write_state({"cloth": {f.VERTEX_POS: pos}}, mask=mask)
            images = world.render_pipeline.render(["cam"], mask=mask)["cam"]
            frames.append({key: host(value)[0].copy() for key, value in images.items()})
            from pxr import UsdGeom

            mesh = UsdGeom.Mesh.Get(world.native.stage, "/World/envs/env_1/DeformableVisual0")
            assert mesh.GetSubdivisionSchemeAttr().Get() == ("none" if mode == "flat" else "catmullClark")
            assert not mesh.GetNormalsAttr().HasAuthoredValueOpinion()
            shaded = [item for item in world.build_report()["isaac_parity"]
                      if item["rule_id"] == "output.isaac.deformable_rtx_smooth"]
            assert len(shaded) == (mode != "flat")
            if mode != "flat":
                assert mesh.GetPrim().GetAttribute("refinementEnableOverride").Get()
                assert mesh.GetPrim().GetAttribute("refinementLevel").Get() == 0
        finally:
            world.close()
    default, flat, smooth = frames
    hit = flat["seg_entity"] != 0
    assert hit.sum() > 1000
    for frame in (default, smooth):
        np.testing.assert_array_equal(frame["seg_entity"], flat["seg_entity"])
        np.testing.assert_allclose(frame["depth"], flat["depth"], rtol=0, atol=1.e-5)
    flat_rgb = flat["rgb"][hit].astype(float)
    default_change = np.mean(abs(default["rgb"][hit] - flat_rgb))
    smooth_change = np.mean(abs(smooth["rgb"][hit] - flat_rgb))
    agreement = np.mean(abs(default["rgb"][hit].astype(float) - smooth["rgb"][hit]))
    print(f"{kind}: native smooth vs flat RGB mean absolute difference {smooth_change:.3f}; "
          f"default vs explicit smooth {agreement:.3f}")
    assert smooth_change > 2. and default_change > 2.
    assert agreement < .25 * min(smooth_change, default_change), (agreement, smooth_change, default_change)


@pytest.mark.gpu
@pytest.mark.kit
def test_deformable_rtx_volume_boundary(isaac_backend, isaac_world):
    from unienv_sim import CameraSpec, DeformableSpec, Intrinsics, Pose, SceneSpec, VolumeGrid
    from unienv_sim.conformance.render_probes import check_cloth_pixel, offset_cloth
    from unienv_sim.conformance.scenes import initialize

    solid = DeformableSpec("solid", "volume", VolumeGrid((.2, .2, .12), (3, 3, 3)), pose=Pose((0., 0., 1.)))
    camera = CameraSpec("cam", (64, 60), Intrinsics(60, 60, 32, 30),
                        outputs={"rgb": None, "depth": None, "seg_visual": None})
    world = isaac_world(SceneSpec(.01, deformables=[solid], cameras=[camera]), physics=isaac_backend, num_envs=2)
    initialize(world)
    offset_cloth(world, "solid", [False, True], .4)
    images = world.render_pipeline.render(["cam"])["cam"]
    check_cloth_pixel(world.render_pipeline, "cam", images, "solid", row=1,
                      pixel=(57, 30), depth=.94, atol=.015, background=(32, 30))


@pytest.mark.gpu
@pytest.mark.physx
def test_deformable_cloth_ignores_other_clone_support(isaac_backend, isaac_world):
    from unienv_sim import ClothGrid, DeformableSpec, ObjectSpec, Pose, SceneSpec
    from unienv_sim.conformance.scenes import asset, host, initialize

    support = ObjectSpec("support", asset("box.urdf"), fixed=True, pose=Pose((0., 0., .4)), scale=5.)
    sheet = DeformableSpec("sheet", "cloth", ClothGrid((.20, .20), (3, 3)), pose=Pose((0., 0., .95)))
    world = isaac_world(SceneSpec(.004, objects=[support], deformables=[sheet]), physics=isaac_backend, num_envs=2)
    initialize(world)
    points = host(world.state()["sheet"]["vertex_pos"]).copy()
    # Native origins put env 1 +4 m in X. Move the first sheet directly
    # over the other clone's support, and remove that clone's own sheet.
    points += np.array([[[4, 0, 0]], [[0, 1, 0]]])
    world.write_state({"sheet": {"vertex_pos": points}})
    for _ in range(100):
        world.step()
    assert host(world.state()["sheet"]["vertex_pos"])[0, :, 2].max() < .35


@pytest.mark.gpu
@pytest.mark.newton
@pytest.mark.parametrize("kind,depth", [("cloth", 1.), ("volume", .94), ("rod", .980)])
def test_deformable_warp_rgb_depth(isaac_backend, isaac_world, kind, depth):
    from unienv_sim import (Background, CameraSpec, ClothGrid, DeformableMaterial, DeformableSpec, Intrinsics,
                            Lighting, Pose, Rod, SceneSpec, VolumeGrid)
    from unienv_sim.conformance.scenes import host, initialize

    rest = {"cloth": ClothGrid((.2, .2), (3, 3)), "volume": VolumeGrid((.2, .2, .12), (3, 3, 3)),
            "rod": Rod(.22, 5)}[kind]
    soft = DeformableSpec("soft", kind, rest, pose=Pose((0., 0., 1.)), color=(1., 0., 0., .4), material=DeformableMaterial(radius=.020))
    outputs = dict.fromkeys(("rgb", "depth", "normals", "seg_visual") if kind == "rod" else ("rgb", "depth", "normals"))
    camera = CameraSpec("cam", (64, 60), Intrinsics(60, 60, 32, 30), outputs=outputs)
    lights = Lighting(background=Background(color=(0., 0., 0.)))
    scene = SceneSpec(.01, deformables=[soft], cameras=[camera], lighting=lights)
    world = isaac_world(scene, physics=isaac_backend, renderer="warp", num_envs=2)
    initialize(world)
    before = host(world.render_pipeline.render(["cam"])["cam"]["depth"]).copy()
    positions = host(world.state(mask=[False, True])["soft"]["vertex_pos"]).copy()
    positions[..., 0] += .4
    if kind == "rod":
        # Center the projected rod on a camera scanline; the source starts at x=0.
        positions[..., 0] -= .10
    world.write_state({"soft": {"vertex_pos": positions}}, mask=[False, True])
    images = world.render_pipeline.render(["cam"], mask=[False, True])["cam"]
    observed, rgb = host(images["depth"]), host(images["rgb"])
    print(f"{kind}: depth before/after={before[1].min()}/{observed[0].min()}, "
          f"after bbox={np.argwhere(np.isfinite(observed[0])).min(axis=0).tolist() if np.isfinite(observed[0]).any() else None}")
    y, x = 30, 57
    np.testing.assert_allclose(observed[0, y, x], depth, atol=.015)
    assert observed[0, y, 32] >= camera.far
    assert np.max(np.abs(rgb[0, y, x].astype(int) - rgb[0, y, 32])) > 8
    hit = rgb[0, y, x].astype(int)
    if kind == "rod":
        assert hit[0] - max(hit[1:]) > 20, hit
    else:
        assert hit[0] - max(hit[1:]) < 20, hit  # synthetic particle hits have no material
    rule = "deformable_warp_cable_color" if kind == "rod" else "deformable_warp_material"
    material, = [row for row in world.build_report()["isaac_parity"] if row["rule_id"] == f"output.isaac.{rule}"]
    assert material["category"] == ("mapped" if kind == "rod" else "dropped")
    if kind == "cloth":
        assert "two-sided shading" in material["detail"]
    assert any(row["rule_id"] == "output.isaac.deformable_warp_opacity" and row["category"] == "dropped"
               for row in world.build_report()["isaac_parity"])
    normals = host(images["normals"])
    assert np.isfinite(normals[0, y, x]).all() and np.isnan(normals[0, y, 32]).all()
    assert np.linalg.norm(normals[0, y, x]) == pytest.approx(1., abs=.05)
    if kind == "rod":
        assert host(images["seg_visual"])[0, y, x] > 0
        assert host(images["seg_visual"])[0, y, 32] == 0


@pytest.mark.gpu
@pytest.mark.ovrtx
@pytest.mark.parametrize("kind,depth", [("cloth", 1.), ("volume", .94), ("rod", .980)])
def test_ovrtx_deformable_passes(isaac_backend, isaac_world, kind, depth):
    if isaac_backend == "ovphysx" and kind == "rod":
        pytest.skip("OvPhysX has no cable object")
    from unienv_sim import (Background, CameraSpec, ClothGrid, DeformableMaterial, DeformableSpec, Intrinsics,
                            Lighting, Pose, Rod, SceneSpec, VolumeGrid)
    from unienv_sim.conformance.scenes import host, initialize

    rest = {"cloth": ClothGrid((.2, .2), (3, 3)), "volume": VolumeGrid((.2, .2, .12), (3, 3, 3)),
            "rod": Rod(.22, 5)}[kind]
    soft = DeformableSpec("soft", kind, rest, pose=Pose((0., 0., 1.)), color=(1., 0., 0., 1.), material=DeformableMaterial(radius=.020))
    outputs = dict.fromkeys(("rgb", "depth", "normals", "seg_visual", "seg_entity", "seg_link", "seg_class"))
    intrinsics = Intrinsics(60, 60, 32, 30)
    camera = CameraSpec("cam", (64, 60), intrinsics, outputs=outputs)
    cameras = [camera]
    if isaac_backend == "isaaclab-newton" and kind == "cloth":
        cameras.append(CameraSpec("mixed", (64, 60), intrinsics,
                                  outputs={"depth": "isaaclab-newton.ovrtx", "normals": "isaaclab-newton.warp"}))
    lights = Lighting(background=Background(color=(.01, .02, .03), intensity=614.4))
    scene = SceneSpec(.01, deformables=[soft], cameras=cameras, lighting=lights)
    world = isaac_world(scene, physics=isaac_backend, num_envs=2)
    initialize(world)
    before = host(world.render_pipeline.render(["cam"])["cam"]["depth"]).copy()
    positions = host(world.state(mask=[False, True])["soft"]["vertex_pos"]).copy()
    positions[..., 0] += .4
    if kind == "rod":
        # Center the projected rod on a camera scanline; the source starts at x=0.
        positions[..., 0] -= .10
    world.write_state({"soft": {"vertex_pos": positions}}, mask=[False, True])
    images = world.render_pipeline.render(["cam"], mask=[False, True])["cam"]
    observed, rgb = host(images["depth"]), host(images["rgb"])
    print(f"{kind}: depth before/after={before[1].min()}/{observed[0].min()}, "
          f"after bbox={np.argwhere(np.isfinite(observed[0])).min(axis=0).tolist() if np.isfinite(observed[0]).any() else None}")
    y, x = 30, 57
    np.testing.assert_allclose(observed[0, y, x], depth, atol=.015)
    assert observed[0, y, 32] >= camera.far
    assert np.max(np.abs(rgb[0, y, x].astype(int) - rgb[0, y, 32])) > 8
    hit = rgb[0, y, x].astype(int)
    assert hit[0] > max(hit[1:]) + 15, hit
    labels = host(images["seg_visual"])
    assert world.render_pipeline.segmentation_labels("cam", "visual")[int(labels[0, y, x])] == "soft/surface/surface"
    assert labels[0, y, 32] == 0
    np.testing.assert_allclose(rgb[0, y, 32], [25, 39, 48], atol=2)
    if kind != "rod":
        rule = "output.isaac.deformable_ovrtx"
        visibility, = [item for item in world.build_report()["isaac_parity"] if item["rule_id"] == rule]
        expected = {f"camera/cam/{output}" for output in outputs}
        if len(cameras) > 1:
            expected.add("camera/mixed/depth")
            metadata = world.render_pipeline.output_metadata("mixed", "normals")
            assert metadata["renderer"] == "isaaclab-newton.warp"
            assert all(item["rule_id"] != rule for item in metadata["fallbacks"])
            assert visibility in world.render_pipeline.output_metadata("mixed", "depth")["fallbacks"]
        assert visibility["category"] == "approximated"
        assert set(visibility["outputs"]) == expected
        for output in outputs:
            assert visibility in world.render_pipeline.output_metadata("cam", output)["fallbacks"], output
    normals = host(images["normals"])
    assert np.isfinite(normals[0, y, x]).all()
    assert np.isnan(normals[0, y, 32]).all()
    assert np.linalg.norm(normals[0, y, x]) == pytest.approx(1., abs=.05)


@pytest.mark.gpu
@pytest.mark.newton
def test_ovrtx_cloth_flip_preserves_direct_lighting(isaac_backend, isaac_world):
    from pxr import UsdGeom

    from unienv_sim import CameraSpec, ClothGrid, DeformableSpec, DistantLight, Intrinsics, Lighting, Pose, SceneSpec
    from unienv_sim.conformance.scenes import host, initialize

    cloth = DeformableSpec("cloth", "cloth", ClothGrid((.10, .10), (5, 5)), pose=Pose((0., 0., .6)))
    camera = CameraSpec("cam", (112, 100), Intrinsics(230., 230., 56., 50.),
                        pose=Pose((0., 0., 1.), (0., 1., 0., 0.)), outputs=dict.fromkeys(("rgb", "depth")))
    light = Lighting(dome=None, lights=[DistantLight("sun", illuminance=900., cast_shadows=False)])
    scene = SceneSpec(.002, deformables=[cloth], cameras=[camera], lighting=light)
    world = initialize(isaac_world(scene, physics=isaac_backend, renderer="ovrtx"))
    mesh = UsdGeom.Mesh.Get(world.native.stage, "/World/envs/env_0/Deformable0/surface")
    assert mesh.GetDoubleSidedAttr().Get()
    positions = host(world.state()["cloth"]["vertex_pos"]).copy()
    colors = []
    for side in (1, -1):
        positions[..., 0] *= side
        world.write_state({"cloth": {"vertex_pos": positions}})
        image = world.render_pipeline.render(["cam"])["cam"]
        np.testing.assert_allclose(host(image["depth"])[0, 40:60, 46:66], .4, atol=1e-4)
        colors.append(np.median(host(image["rgb"])[0, 40:60, 46:66], axis=(0, 1)))
    assert colors[0].min() > 60
    np.testing.assert_allclose(colors[0], colors[1], atol=10)


@pytest.mark.gpu
@pytest.mark.ovrtx
@pytest.mark.parametrize("kind", ["cloth", "volume"])
def test_ovrtx_deformable_native_shading(isaac_backend, isaac_world, kind):
    from pxr import UsdGeom

    from unienv_sim import (CameraSpec, ClothGrid, DeformableSpec, DomeLight, Intrinsics,
                            Lighting, PhysicsSpec, Pose, SceneSpec, VolumeGrid)
    from unienv_sim.conformance.scenes import host, initialize
    from unienv_sim.errors import UnsupportedError

    camera = CameraSpec("cam", (112, 100), Intrinsics(116, 116, 55.5, 49.5),
                        pose=Pose((0, 0, -.24)), outputs=dict.fromkeys(("rgb", "depth", "seg_visual")))
    shape = ClothGrid((.62, .58), (8, 8)) if kind == "cloth" else VolumeGrid((.62, .58, .15), (8, 8, 2))
    soft = DeformableSpec("soft", kind, shape, pose=Pose((0, 0, .7)), color=(.09, .46, .93, 1.))
    scene = SceneSpec(.01, deformables=[soft], cameras=[camera], lighting=Lighting(dome=DomeLight(intensity=120.)),
                      physics=PhysicsSpec(gravity=(0, 0, 0)))
    frames = []
    for mode in (None, "flat"):
        options = {isaac_backend: {"deformable_shading": mode}} if mode else {}
        try:
            world = initialize(isaac_world(scene, physics=isaac_backend, num_envs=2, render_options=options))
        except UnsupportedError as exc:
            if not mode and [item.rule_id for item in exc.items] == ["output.isaac.ovrtx_rgb_device"]:
                assert exc.items[0].consumer == f"{isaac_backend}.ovrtx"
                pytest.skip(str(exc))
            raise
        try:
            mask = [False, True]
            pos = host(world.state(mask=mask)["soft"]["vertex_pos"]).copy()
            x, y = pos[..., 0], pos[..., 1]
            pos[..., 2] += .062 * np.sin(12*x + .45) * np.cos(8*y - .31) + .035 * np.sin(17*y)
            world.write_state({"soft": {"vertex_pos": pos}}, mask=mask)
            data = world.render_pipeline.render(["cam"], mask=mask)["cam"]
            frames.append({key: host(value)[0].copy() for key, value in data.items()})
            mesh = UsdGeom.Mesh.Get(world.native.stage, "/World/envs/env_1/Deformable0/surface")
            assert mesh.GetSubdivisionSchemeAttr().Get() == ("none" if mode else "catmullClark")
            assert not mesh.GetNormalsAttr().HasAuthoredValueOpinion()
            if not mode:
                assert mesh.GetPrim().GetAttribute("refinementLevel").Get() == 0
            rules = {item["rule_id"] for item in world.build_report()["isaac_parity"]}
            assert ("output.isaac.deformable_rtx_smooth" in rules) == (mode is None)
            assert "output.isaac.deformable_ovrtx_color" in rules
        finally:
            world.close()
    smooth, flat = frames
    hit = flat["seg_visual"] != 0
    assert hit.sum() > 1000
    np.testing.assert_array_equal(smooth["seg_visual"], flat["seg_visual"])
    np.testing.assert_allclose(smooth["depth"], flat["depth"], rtol=0, atol=1.e-5)
    rgb = np.median(smooth["rgb"][hit].astype(float), axis=0)
    assert rgb[2] > rgb[1] + 10 and rgb[1] > rgb[0] + 10, rgb
    # The RGB edge contrast across the same interior triangles decreases with
    # native smooth normals, without filtering either metric or label pixels.
    def contrast(frame):
        image = frame["rgb"].astype(float)
        return np.abs(image[:, 1:] - image[:, :-1])[hit[:, 1:] & hit[:, :-1]].mean()
    print(f"{kind} OVRTX first capture colour {rgb}; interior RGB edge contrast {contrast(flat):.3f} -> {contrast(smooth):.3f}")
    assert contrast(smooth) < contrast(flat)


def test_deformable_warp_segmentation_refused():
    from unienv_sim import CameraSpec, ClothGrid, DeformableSpec, Intrinsics, SceneSpec, make_world
    from unienv_sim.errors import UnsupportedError

    soft = DeformableSpec("soft", "cloth", ClothGrid((.2, .2), (4, 4)))
    camera = CameraSpec("cam", (64, 60), Intrinsics(60, 60, 32, 30), outputs={"seg_visual": None})
    with pytest.raises(UnsupportedError, match="cloth surface 'seg_visual'"):
        make_world(SceneSpec(.01, deformables=[soft], cameras=[camera]), physics="isaaclab-newton", renderer="warp").freeze_scene()

    # Depth works fused; request depth alone to isolate the split surface refusal
    # from the separate lack of cloth segmentation IDs.
    camera.outputs = {"depth": "isaaclab-newton.warp"}
    with pytest.raises(UnsupportedError, match="cloth surface 'depth'.*unsupported on this route") as exc:
        make_world(SceneSpec(.01, deformables=[soft], cameras=[camera]),
                   physics="mujoco", render="isaaclab-newton").freeze_scene()
    assert exc.value.items[0].rule_id == "output.deformables.unsupported"


@pytest.mark.gpu
@pytest.mark.newton
@pytest.mark.parametrize("ids", [(0,), (0, 1), (3,)])
def test_newton_native_cable_pin(isaac_backend, isaac_world, ids):
    from unienv_sim import Attachment, DeformableMaterial, DeformableSpec, ObjectSpec, Pose, Rod, SceneSpec
    from unienv_sim.conformance.scenes import asset, host, initialize

    mount = ObjectSpec("mount", asset("box.urdf"), fixed=True, pose=Pose((0., 2., 1.)))
    rod = DeformableSpec("rod", "rod", Rod(.4, 9), pose=Pose((0., 0., 1.)),
                         attachments=[Attachment(ids, "mount", "box")],
                         material=DeformableMaterial(youngs_modulus=2.e4, radius=.004))
    world = initialize(isaac_world(SceneSpec(.004, objects=[mount], deformables=[rod]),
                                   physics=isaac_backend, num_envs=2))
    start = host(world.state()["rod"]["vertex_pos"]).copy()
    tip = []
    drift = 0.
    for _ in range(120):
        world.step()
        pos = host(world.state()["rod"]["vertex_pos"])
        drift = max(drift, float(np.linalg.norm(pos[:, ids] - start[:, ids], axis=-1).max()))
        tip.append(pos[:, -1, 2].copy())
    print(f"native pin {ids}: maximum drift={drift:.3g} m, minimum tip height={np.min(tip):.4f} m")
    assert drift < (1.e-3 if ids != (0,) else 1.e-5)
    assert np.min(tip) < .96
    cable_policy, = [row for row in world.build_report()["decisions"]
                     if row["rule_id"] == "deformable.cable.self_contact"]
    assert cable_policy["category"] == "approximated"


@pytest.mark.gpu
@pytest.mark.newton
def test_newton_cable_damping_changes_trajectory(isaac_backend, isaac_world):
    from unienv_sim import Attachment, DeformableMaterial, DeformableSpec, ObjectSpec, Pose, Rod, SceneSpec
    from unienv_sim.conformance.scenes import asset, host, initialize

    traces = []
    for damping in (.0, 5.):
        mount = ObjectSpec("mount", asset("box.urdf"), fixed=True, pose=Pose((0., 2., 1.)))
        rod = DeformableSpec("rod", "rod", Rod(.4, 9), pose=Pose((0., 0., 1.)),
                             material=DeformableMaterial(youngs_modulus=2.e4, damping=damping),
                             attachments=[Attachment((0,), "mount", "box")])
        world = initialize(isaac_world(SceneSpec(.004, objects=[mount], deformables=[rod]), physics=isaac_backend))
        trace = []
        for _ in range(150):
            world.step()
            trace.append(float(host(world.state()["rod"]["vertex_pos"])[0, -1, 2]))
        traces.append(np.asarray(trace))
        world.close()
    undamped, damped = traces
    print(f"cable tip: undamped min/final={undamped.min():.4f}/{undamped[-1]:.4f}; "
          f"damped min/final={damped.min():.4f}/{damped[-1]:.4f}")
    # Compare whole trajectories rather than require a turning point to
    # coincide with the end of the measurement window.
    assert np.max(np.diff(damped)) < .002
    assert np.max(np.abs(np.diff(damped))) < np.max(np.abs(np.diff(undamped)))
    assert float(np.max(np.abs(undamped - damped))) > .05


@pytest.mark.gpu
@pytest.mark.newton
@pytest.mark.parametrize("kind", ["cloth", "volume"])
def test_newton_nodal_pin_tracks_masked_mount(isaac_backend, isaac_world, kind):
    from unienv_sim import Attachment, ClothGrid, DeformableSpec, ObjectSpec, Pose, SceneSpec, VolumeGrid
    from unienv_sim.conformance.scenes import asset, host, initialize

    mount = ObjectSpec("mount", asset("box.urdf"), fixed=True, pose=Pose((0., 2., 1.)))
    rest = ClothGrid((.2, .2), (5, 5)) if kind == "cloth" else VolumeGrid((.2, .2, .08), (3, 3, 2))
    soft = DeformableSpec("soft", kind, rest, pose=Pose((0., 0., 1.)),
                          attachments=[Attachment((0, 4), "mount", "box")])
    world = initialize(isaac_world(SceneSpec(.004, objects=[mount], deformables=[soft]),
                                   physics=isaac_backend, num_envs=2))
    start = host(world.state()["soft"]["vertex_pos"]).copy()
    world.write_state({"mount": {"root_pose": [[.04, 2., 1., 1., 0., 0., 0.]]}}, mask=[False, True])
    for _ in range(30):
        world.step()
    displacement = host(world.state()["soft"]["vertex_pos"]) - start
    np.testing.assert_allclose(displacement[:, (0, 4)], [[[0., 0., 0.]]*2, [[.04, 0., 0.]]*2], atol=.01)
    assert displacement[0, -1, 2] < -.004
    decision, = [item for item in world.build_report()["decisions"]
                 if item["rule_id"] == "deformable.attachment.nodal_pin"]
    assert decision["category"] == "mapped"


def test_newton_coupled_contacts_refused(monkeypatch):
    from unienv_sim import ClothGrid, DeformableSpec, NativeElement, SceneSpec, make_world
    from unienv_sim.conformance.scenes import arm_scene
    from unienv_sim.errors import UnsupportedError
    from unienv_sim_isaaclab import world as adapter

    def unexpected_launch(**kwargs):
        pytest.fail("coupled contact refusal should precede launch")

    monkeypatch.setattr(adapter, "launch", unexpected_launch)
    scene = SceneSpec(.004, robots=arm_scene().robots, deformables=[DeformableSpec("soft", "cloth", ClothGrid((.2, .2), (3, 3)))])
    world = make_world(scene, physics="isaaclab-newton")
    try:
        world.scene.add_native_element(NativeElement("contact", "isaaclab-newton:physics", "sensor",
                                                    {"type": "contact_group", "entity": "arm", "bodies": ["link1"]}))
        with pytest.raises(UnsupportedError, match="cannot use contact sensors with experimental Newton coupling"):
            world.reload()
    finally:
        world.close()


def test_newton_cable_pin_rejects_dynamic_mount():
    from unienv_sim import Attachment, DeformableSpec, ObjectSpec, Rod, SceneSpec, make_world
    from unienv_sim.conformance.scenes import asset
    from unienv_sim.errors import UnsupportedError

    mount = ObjectSpec("mount", asset("box.urdf"))
    soft = DeformableSpec("soft", "rod", Rod(.22, 5), attachments=[Attachment((0,), "mount", "box")])
    with pytest.raises(UnsupportedError, match="fixed non-articulated cable pin mount"):
        make_world(SceneSpec(.01, objects=[mount], deformables=[soft]), physics="isaaclab-newton").freeze_scene()


@pytest.mark.gpu
@pytest.mark.newton
def test_newton_bent_cable_round_trip(isaac_backend, isaac_world):
    from unienv_sim import DeformableSpec, PhysicsSpec, Rod, SceneSpec
    from unienv_sim.conformance.scenes import host, initialize

    n = 7
    rod = DeformableSpec("rod", "rod", Rod(.3, n), self_collision=True)
    world = initialize(isaac_world(SceneSpec(.004, physics=PhysicsSpec(gravity=(0., 0., 0.)), deformables=[rod]),
                                   physics=isaac_backend, num_envs=2))
    start = host(world.state()["rod"]["vertex_pos"]).copy()
    angles = np.linspace(0., .75, n-1)
    offsets = .05*np.stack([np.cos(angles), np.sin(angles), np.zeros_like(angles)], axis=1)
    bend = np.vstack([np.zeros(3), offsets.cumsum(axis=0)])[None]
    world.write_state({"rod": {"vertex_pos": bend}}, mask=[False, True])
    np.testing.assert_allclose(host(world.state()["rod"]["vertex_pos"]), np.concatenate([start[:1], bend]), atol=2e-6)


@pytest.mark.gpu
@pytest.mark.newton
def test_newton_multiple_nodal_deformables(isaac_backend, isaac_world):
    from unienv_sim import ClothGrid, DeformableSpec, Pose, SceneSpec, VolumeGrid
    from unienv_sim.conformance.scenes import host, initialize

    cloth = DeformableSpec("cloth", "cloth", ClothGrid((.2, .2), (3, 3)), pose=Pose((-.3, 0., 1.)), self_collision=True)
    volume = DeformableSpec("volume", "volume", VolumeGrid((.14, .12, .10), (3, 2, 2)),
                            pose=Pose((.3, 0., 1.)), self_collision=True)
    world = initialize(isaac_world(SceneSpec(.004, deformables=[cloth, volume]), physics=isaac_backend, num_envs=2))
    initial = {name: host(world.state()[name]["vertex_pos"]).copy() for name in ("volume", "cloth")}
    moved = initial["cloth"][1:].copy()
    moved[..., 0] -= .15
    world.write_state({"cloth": {"vertex_pos": moved}}, mask=[False, True])
    state = world.state()
    np.testing.assert_allclose(host(state["cloth"]["vertex_pos"]), np.concatenate([initial["cloth"][:1], moved]), atol=2.e-6)
    np.testing.assert_allclose(host(state["volume"]["vertex_pos"]), initial["volume"], atol=2.e-6)
    world.step()
    assert all(np.isfinite(host(world.state()[name]["vertex_pos"])).all() for name in ("cloth", "volume"))


@pytest.mark.gpu
@pytest.mark.kit
@pytest.mark.parametrize("kind", ["distant", "point", "spot", "rect", "disk"])
def test_rtx_lights_isolate_clones(tmp_path, isaac_backend, isaac_world, kind):
    from unienv_sim import Background, CameraSpec, DiskLight, DistantLight, Intrinsics, Lighting, PointLight, Pose, RectLight, SceneSpec, SpotLight
    from unienv_sim.conformance.scenes import grey_card, host, initialize

    fields = {"illuminance": 1800.} if kind == "distant" else {"power": 28000.}
    props = {"pose": Pose((0., 0., 2.)), "power": 0., "cast_shadows": False}
    light = {
        "distant": lambda: DistantLight("key", illuminance=0., angle=0., cast_shadows=False),
        "point": lambda: PointLight("key", **{**props, "pose": Pose((4., 0., 2.))}, radius=.09),
        "spot": lambda: SpotLight("key", **props, cone_angle=35.),
        "rect": lambda: RectLight("key", **props, size=(.22, .22)),
        "disk": lambda: DiskLight("key", **props, radius=.12),
    }[kind]()
    camera = CameraSpec("camera", (48, 48), Intrinsics(48, 48, 24, 24), pose=Pose((0, 0, 2.), (0, 1, 0, 0)),
                        outputs={"rgb": None})
    scene = SceneSpec(.02, objects=[grey_card(tmp_path / "card.urdf")], cameras=[camera],
                      lighting=Lighting(dome=None, lights=[light], background=Background(color=(0., 0., 0.))))
    world = isaac_world(scene, physics=isaac_backend, num_envs=2)
    initialize(world)
    pipe = world.render_pipeline
    def render():
        return host(pipe.render(["camera"])["camera"]["rgb"])[:, 20:28, 20:28].mean(axis=(1, 2, 3))

    dark = render()
    pipe.set_light("key", mask=[True, False], **fields)
    first = render()
    print(f"{kind} dark={dark}, row 0 lit={first}")
    assert first[0] > dark[0] + 5
    assert abs(first[1] - dark[1]) < 2
    stage = world.native.stage
    path = "/World/envs/env_0/UniEnvLights/light_6b6579"
    assert stage.GetPrimAtPath(path).GetAttribute("omni:scenePartition").Get() == "env_0"
    pipe.set_light("key", mask=[False, True], **fields)
    second = render()
    assert abs(second[0] - first[0]) < 2
    assert second[1] > dark[1] + 5
    if kind == "distant":
        assert not stage.GetPrimAtPath(path)
        assert stage.GetPrimAtPath("/World/UniEnvLights/light_6b6579")
    else:
        assert stage.GetPrimAtPath(path)


@pytest.mark.gpu
@pytest.mark.kit
@pytest.mark.parametrize(("num_envs", "layers", "expected_capacity"), [
    (16, 3, 2**21), (512, 1, 2**21), (1024, 3, 2**23), (2048, 1, 2**22),
], ids=["small", "512", "1024-three-cloths", "2048"])
def test_deformable_kit_clone_scale(isaac_backend, isaac_world, num_envs, layers, expected_capacity):
    import os
    import resource
    import time

    from unienv_sim import ClothGrid, DeformableMaterial, DeformableSpec, ObjectSpec, Pose
    from unienv_sim.conformance.scenes import arm_scene, asset, host, initialize

    if num_envs > 16 and not os.environ.get("UNIENV_ISAAC_CLONE_SCALE"):
        pytest.skip("large Kit scale case is opt-in; see the Isaac Lab validation guide")
    scene = arm_scene()
    scene.deformables = tuple(DeformableSpec(f"cloth{i}", "cloth", ClothGrid((.16, .16), (3, 3)),
                                            pose=Pose((.15, .32*i, 1.5)), material=DeformableMaterial(radius=.002))
                              for i in range(layers))
    # Give each patch an in-env support; accelerate just one row onto it.
    # The 1024×3 case must keep real cloth/rigid interactions, not only build a view.
    scene.objects = [ObjectSpec(f"support{i}", asset("box.urdf"), fixed=True,
                                pose=Pose((.15, .32*i, 1.299)), scale=2.2) for i in range(layers)]
    start = time.monotonic()
    world = initialize(isaac_world(scene, physics=isaac_backend, num_envs=num_envs, options={"env_spacing": 2.}))
    setup = time.monotonic() - start
    report = world.build_report()["native_options"]["physics"]["effective"]
    capacity = report["physx"]["gpu_found_lost_pairs_capacity"]
    assert capacity == expected_capacity
    resources = report["deformable_clone_resources"]
    assert resources["pair_capacity_source"] == "automatic"
    assert resources["open_files"]["required"] == 384 + 3 * num_envs * layers
    soft, _ = resource.getrlimit(resource.RLIMIT_NOFILE)
    assert soft == resource.RLIM_INFINITY or soft >= resources["open_files"]["required"]
    mask = np.arange(num_envs) == num_envs - 1
    velocity = np.zeros((1, 9, 3), dtype=np.float32)
    velocity[..., 2] = -2.
    world.write_state({f"cloth{i}": {"vertex_vel": velocity} for i in range(layers)}, mask=mask)
    for _ in range(5):
        world.step()
    state = world.state()
    for i in range(layers):
        positions = host(state[f"cloth{i}"]["vertex_pos"])
        assert positions.shape == (num_envs, 9, 3) and np.isfinite(positions).all()
        assert positions[-1, :, 2].min() >= 1.48  # support top is 1.497 m
    print(f"Kit cloth scale: environments={num_envs}; cloths per env={layers}; pairs={capacity}; "
          f"FDs={resources['open_files']}; setup={setup:.2f} s; peak RSS="
          f"{resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 2**20:.2f} GiB")



def test_native_state_public_restore(isaac_backend, tmp_path):
    """Compare the public checkpoint boundaries in fresh simulator processes."""
    import os
    from pathlib import Path

    probe = Path(__file__).with_name('_native_state_process.py')
    checkpoint = tmp_path / 'state.npz'
    upstream = {**os.environ, 'OMNI_KIT_ACCEPT_EULA': 'YES'}
    modes = ('capture', 'restore', 'ablate') if isaac_backend == 'isaaclab-newton' else ('capture', 'restore')
    for mode in modes:
        command = ('restore' if mode == 'ablate' else mode, isaac_backend, str(checkpoint))
        env = {**upstream, 'UNIENV_NEWTON_ABLATE_WARMSTART': '1'} if mode == 'ablate' else upstream
        proc = subprocess.run([sys.executable, str(probe), *command],
                              env=env, capture_output=True, text=True, timeout=240, check=False)
        assert proc.returncode == 0, proc.stdout + proc.stderr


def test_newton_native_masked_clone_translation(isaac_backend):
    """A transferred contact sample is exact, but translating float32 world state is not."""
    if isaac_backend != 'isaaclab-newton':
        pytest.skip('Newton solver checkpoint only')
    from dataclasses import replace

    from unienv_sim import make_env, make_world
    from unienv_sim.conformance.scenes import arm_scene, contact_scene, host
    from unienv_sim.plugins import resolve_component
    from unienv_sim.state import fields as f

    world = make_world(replace(contact_scene(), robots=arm_scene().robots), physics=isaac_backend, num_envs=2)
    touch = resolve_component(isaac_backend, 'Contact')(world, 'touch', 'box')
    env = make_env(world, [touch])
    source, target = [True, False], [False, True]
    try:
        env.reset()
        pose = host(world.state(source)['box'][f.ROOT_POSE]).copy()
        pose[:, 0] += .013281274
        world.write_state({'box': {f.ROOT_POSE: pose}}, source)
        for _ in range(60):
            world.step()
        before = host(world.state(source)['box'][f.ROOT_POSE]).copy()
        force = host(touch.get_observation(source)['net_force']).copy()
        assert force[0, 0, 2] > 0
        world.write_native_state(world.native_state(source), target)
        after = host(world.state(target)['box'][f.ROOT_POSE])
        assert 0 < np.max(np.abs(after[0, :3] - before[0, :3])) < 2e-6
        assert host(world.state(source)['box'][f.ROOT_POSE]).tobytes() == before.tobytes()
        assert host(touch.get_observation(target)['net_force']).tobytes() == force.tobytes()
        assert world.native_state_space.metadata['rung'] == 'approximated'
    finally:
        env.close()

@pytest.mark.gpu
@pytest.mark.physx
def test_physx_fixed_tendon_soft_limit(isaac_backend, isaac_world):
    from unienv_sim import ObjectSpec, Pose, SceneSpec
    from unienv_sim.assets import Tendon
    from unienv_sim.conformance.scenes import host, initialize

    limit = _scalar_joint_asset("limit", "prismatic", tendons=(Tendon("stop", (("joint", 1.),),
                                                                     damping=60., range=(-.02, .02)),))
    control = _scalar_joint_asset("bare", "prismatic")
    world = isaac_world(SceneSpec(.01, objects=[ObjectSpec("limit", limit, Pose((0., 0., 1.)), fixed=True),
                                                ObjectSpec("bare", control, Pose((1., 0., 1.)), fixed=True)]),
                        physics=isaac_backend, num_envs=2)
    initialize(world)
    world.write_state({name: {"joint_pos": [[.1], [-.1]]} for name in ("limit", "bare")})
    for _ in range(220):
        world.step()
    values = world.state()
    stopped = host(values["limit"]["joint_pos"])[:, 0]
    print(f"PhysX tendon limited={stopped}, unlimited={host(values['bare']['joint_pos'])[:, 0]}")
    np.testing.assert_allclose(stopped, [.02, -.02], atol=.005)
    np.testing.assert_allclose(host(values["bare"]["joint_pos"])[:, 0], [.1, -.1], atol=.002)
    assert any(row["rule_id"] == "physics.isaac.tendon.soft_limit" and row["category"] == "approximated"
               for row in world.build_report()["decisions"])


@pytest.mark.gpu
@pytest.mark.physx
@pytest.mark.parametrize("stiffness", [None, 5e3], ids=["default", "override"])
def test_physx_fixed_tendon_loaded_limit(isaac_backend, isaac_world, stiffness):
    from unienv_sim import ObjectSpec, PhysicsSpec, SceneSpec
    from unienv_sim.assets import Tendon
    from unienv_sim.conformance.scenes import host, initialize

    slider = _scalar_joint_asset("loaded", "prismatic", tendons=(Tendon(
        "stop", (("joint", 1.),), damping=60., range=(-.02, .02)),))
    world = initialize(isaac_world(SceneSpec(.005, objects=[ObjectSpec("loaded", slider, fixed=True)],
                                            physics=PhysicsSpec(gravity=(-9.81, 0., 0.))),
                                   physics=isaac_backend,
                                   options={} if stiffness is None else {"fixed_tendon_limit_stiffness": stiffness}))
    for _ in range(220):
        world.step()
    pos = float(host(world.state()["loaded"]["joint_pos"])[0, 0])
    gain = 5e5 if stiffness is None else stiffness
    print(f"1 kg tendon load: k={gain:g}, stop={pos:.8f} m, extension={-pos-.02:.8f} m")
    assert pos == pytest.approx(-.02 - 9.81 / gain, abs=.00016)
    assert world.build_report()["native_options"]["physics"]["effective"]["fixed_tendon_limit_stiffness"] == gain


@pytest.mark.gpu
@pytest.mark.kit
@pytest.mark.parametrize("channel", ["opacity_texture", "normal_texture"])
def test_rtx_textured_card_channels(tmp_path, isaac_backend, isaac_world, channel):
    from PIL import Image

    from unienv_sim import Asset, Background, CameraSpec, DistantLight, Intrinsics, Lighting, ObjectSpec, Pose, SceneSpec
    from unienv_sim.assets import AssetIR, Box, CollisionGeom, Link, PBRMaterial, TriangleMesh, VisualGeom
    from unienv_sim.conformance.scenes import host, initialize

    mesh = TriangleMesh(((-.40, -.6, .05), (.40, -.6, .05), (.40, .6, .05), (-.40, .6, .05)),
                        ((0, 1, 2), (0, 2, 3)),
                        texcoords=(((0, 0), (1, 0), (1, 1)), ((0, 0), (1, 1), (0, 1))))
    normal = channel == "normal_texture"
    colors = [(245, 128, 177), (10, 128, 177)] if normal else [255, 0]
    objects = []
    for i, color in enumerate(colors):
        file = tmp_path / f"texture{i}.png"
        Image.new("RGB" if normal else "L", (8, 8), color).save(file)
        material = PBRMaterial(base_color=(.45, .45, .45, 1), **{channel: str(file)},
                               alpha_mode="opaque" if normal else "mask")
        link = Link("card", visuals=(VisualGeom("surface", mesh, material=material),),
                    collisions=(CollisionGeom("base", Box((.4, .6, .02))),))
        objects.append(ObjectSpec(f"card{i}", Asset(AssetIR(f"card{i}", "card", (link,))),
                                  Pose(((-1 if not i else 1) * .53, 0, 0)), fixed=True))
    camera = CameraSpec("camera", (96, 96), Intrinsics(96, 96, 48, 48), pose=Pose((0, 0, 2.5), (0, 1, 0, 0)),
                        outputs={"rgb": None, "normals": None} if normal else {"rgb": None})
    lights = ([DistantLight("right", pose=Pose(quat=(.8660254, 0, .5, 0)), illuminance=2300., cast_shadows=False),
               DistantLight("left", pose=Pose(quat=(.8660254, 0, -.5, 0)), illuminance=0., cast_shadows=False)] if normal
              else [DistantLight("key", illuminance=1500., cast_shadows=False)])
    scene = SceneSpec(.02, objects=objects, cameras=[camera], lighting=Lighting(
        dome=None, lights=lights, background=Background(color=(0, 0, 0))))
    world = initialize(isaac_world(scene, physics=isaac_backend, num_envs=1))
    pipe = world.render_pipeline

    def render():
        rgb = host(pipe.render(["camera"])["camera"]["rgb"])
        return np.asarray([rgb[0, 43:53, x-5:x+5].mean() for x in (27, 69)])

    first = render()
    if normal:
        pipe.set_light("left", illuminance=2300.)
        pipe.set_light("right", illuminance=0.)
        second = render()
        normals = host(pipe.render(["camera"])["camera"]["normals"])
        np.testing.assert_allclose(normals[0, 48, [27, 69]], [[0., 0., -1.]] * 2, atol=.015)
        print(f"Normal map, opposite lights: {first}, {second}")
        assert abs(first[0] - first[1]) > 35
        assert abs(second[0] - second[1]) > 35
        assert np.sign(first[0] - first[1]) == -np.sign(second[0] - second[1])
        assert any(row["rule_id"] == "output.isaac.rtx_normal_texture" and row["category"] == "approximated"
                   for row in world.build_report()["isaac_parity"])
    else:
        print(f"Opacity mask, opaque vs transparent: {first}")
        assert max(first) > 50 and min(first) < 2
        rules = {row["rule_id"] for row in world.build_report()["isaac_parity"]}
        assert {"output.isaac.rtx_opacity_mask", "output.isaac.rtx_opacity_texture"} <= rules


@pytest.mark.gpu
@pytest.mark.newton
@pytest.mark.parametrize("source", ["geometry", "per_env", "runtime"])
def test_newton_solref_restitution_rebound(isaac_backend, isaac_world, source):
    from dataclasses import replace

    from unienv_sim import Asset, Choice, ObjectSpec, Pose, SceneSpec
    from unienv_sim.conformance.scenes import asset, contact_scene, host, initialize
    from unienv_sim_isaaclab.components import BodyProperties

    scene = contact_scene()
    box = asset("box.urdf")
    if source == "geometry":
        link = box.ir.links[0]
        geom = link.collisions[0]
        lively = Asset(replace(box.ir, links=(replace(link, collisions=(
            replace(geom, contact=replace(geom.contact, restitution=.9)),)),)))
        scene = SceneSpec(.005, objects=[scene.objects[0], ObjectSpec("box", lively, Pose((0, 0, .6))),
                                         ObjectSpec("control", box, Pose((.6, 0, .6)))])
    else:
        scene = SceneSpec(.005, objects=[scene.objects[0], ObjectSpec("box", box, Pose((0, 0, .6)),
                                                                      restitution=Choice((.0, .8)) if source == "per_env" else None)])
    world = initialize(isaac_world(scene, physics=isaac_backend, num_envs=2, seed=17))
    props = BodyProperties(world)
    if source == "per_env":
        np.testing.assert_allclose(host(props.get("box", "restitution"))[:, 0],
                                   world.sampled_scene().values["box"]["restitution"], atol=1e-6)
    if source != "geometry":
        if source == "runtime":
            device_input = world.backend.asarray([[.5], [.5]], device=world.device)
            props.set("box", "restitution", device_input)
            np.testing.assert_allclose(host(props.get("box", "restitution")), [[.5], [.5]], atol=1e-6)
        props.set("box", "restitution", [[0.], [0.]])
        props.set("box", "restitution", [[.9]], mask=[False, True])
        np.testing.assert_allclose(host(props.get("box", "restitution")), [[0.], [.9]], atol=1e-6)
    else:
        np.testing.assert_allclose(host(props.get("box", "restitution")), [[.9], [.9]], atol=1e-6)
    vz = []
    for _ in range(130):
        world.step()
        s = world.state()
        vz.append([host(s["box"]["root_twist"])[1, 2],
                   host(s["control" if source == "geometry" else "box"]["root_twist"])[0, 2]])
    # Measure the first impact, not the smallest speed in the settling tail.
    velocities = np.asarray(vz)
    impact = -velocities.min(axis=0)
    lively, soft = velocities.max(axis=0)
    coefficients = np.array([lively, soft]) / impact
    print(f"Newton {source}: impact={impact} m/s, rebound={[lively, soft]} m/s, effective e={coefficients}")
    assert lively > soft + .1 and .14 <= coefficients[0] <= .22
    assert coefficients[1] < .10
    report = world.build_report()
    assert any(item["rule_id"] == "physics.isaac.restitution.solref" and "absolute error" in item["detail"]
               for item in report["isaac_parity"])
    assert report["isaac_restitution_reference"]["coefficient_requested"] == .9


@pytest.fixture(params=["internal", "scene-base"])
def newton_floating_asset(request):
    from dataclasses import replace

    from unienv_sim import Asset
    from unienv_sim.assets import Inertial
    from unienv_sim.conformance.scenes import asset

    obj = asset("free_joint.xml")
    assert obj.ir.scene_base == "free"
    if request.param == "scene-base":
        return obj
    # Make the synthetic world a rigid articulation root. The same free
    # coordinate is now a true internal joint, not a native floating base.
    root, *links = obj.ir.links
    assert root.name == obj.ir.root
    root = replace(root, inertial=Inertial(1., inertia=(.01, .01, .01, 0., 0., 0.)))
    return Asset(replace(obj.ir, links=(root, *links), scene_base=None))


@pytest.mark.gpu
@pytest.mark.newton
def test_newton_floating_state(isaac_backend, isaac_world, newton_floating_asset):
    from unienv_sim import ObjectSpec, Pose, SceneSpec
    from unienv_sim.conformance.scenes import host, initialize
    from unienv_sim.state.kinematics import body_poses_from_joints

    obj = newton_floating_asset
    world = initialize(isaac_world(SceneSpec(.005, objects=[ObjectSpec("free", obj, Pose((2, 1, 3)), fixed=True)]),
                                   physics=isaac_backend, num_envs=2))
    # A compound rotation (q = qx * qy * qz) from an independent numerical reference.
    from scipy.spatial.transform import Rotation

    q = Rotation.from_euler("XYZ", [[.4, -.6, .85]]).as_quat(scalar_first=True)
    state = np.concatenate(([[.15, -.05, .21]], q), axis=1)
    v = np.array([[.1, -.2, .3, .4, .5, -.6]])
    world.write_state({"free": {"joint_pos": state, "joint_vel": v}}, mask=[False, True])
    before = world.state()["free"]
    np.testing.assert_allclose(host(before["joint_pos"])[1:], state, atol=1e-6)
    np.testing.assert_allclose(host(before["joint_vel"])[1:], v, atol=1e-6)
    np.testing.assert_allclose(host(world.body_poses("free")), body_poses_from_joints(
        obj.ir, host(before["root_pose"]), host(before["joint_pos"])), atol=1e-6)
    world.step()
    after = host(world.state()["free"]["joint_pos"])[1]
    expected = q[0] + .5 * world.world_timestep * np.concatenate((
        [-np.dot(q[0, 1:], v[0, 3:])], q[0, 0] * v[0, 3:] + np.cross(q[0, 1:], v[0, 3:])))
    np.testing.assert_allclose(after[3:], expected, atol=2e-4)
    ball_chain = any(item["rule_id"] == "physics.isaac.floating.ball_chain" for item in world.build_report()["isaac_parity"])
    assert ball_chain == (obj.ir.scene_base is None)
    second = Rotation.from_euler("XYZ", [[-.25, .3, -.5]]).as_quat(scalar_first=True)
    state[:, 3:] = second
    current = host(world.state(mask=[False, True])["free"]["joint_vel"]).copy()
    world.write_state({"free": {"joint_pos": state}}, mask=[False, True])
    np.testing.assert_allclose(host(world.state(mask=[False, True])["free"]["joint_vel"]), current, atol=1e-6)
    singular_pitch = np.array([[0, 0, 0, .5**.5, 0, .5**.5, 0]])
    world.write_state({"free": {"joint_pos": singular_pitch, "joint_vel": v}}, mask=[False, True])
    current = world.state(mask=[False, True])["free"]
    np.testing.assert_allclose(host(current["joint_pos"]), singular_pitch, atol=1e-6)
    np.testing.assert_allclose(host(current["joint_vel"]), v, atol=1e-6)
    world.write_state({"free": {"joint_pos": [[0, 0, 0, 0, 0, 1, 0]]}}, mask=[False, True])
    half_turn = host(world.state(mask=[False, True])["free"]["joint_pos"])[0, 3:]
    assert half_turn[0] >= 0. and abs(half_turn[2]) == pytest.approx(1., abs=1e-6)


@pytest.mark.parametrize("backend,sdk", [("ovphysx", "0.5.1.385782"), ("isaaclab-newton", "0.7.0.1794596436")])
def test_ovrtx_rgb_device_visibility(monkeypatch, backend, sdk):
    from unienv_sim.errors import UnsupportedError
    from unienv_sim_isaaclab import _ovrtx

    torch = pytest.importorskip("torch")
    card = "NVIDIA GeForce RTX 3080"
    other = "NVIDIA RTX PRO 6000 Blackwell Max-Q Workstation Edition"
    monkeypatch.setattr(_ovrtx.sys, "platform", "linux")
    monkeypatch.setattr(_ovrtx, "version", lambda name: sdk)
    monkeypatch.setattr(torch.cuda, "get_device_name", lambda device: device)
    # Simulate separate launches: never cache the mock NVML result in the test process.
    monkeypatch.setattr(_ovrtx, "_rtpt_conflicting_gpu", _ovrtx._rtpt_conflicting_gpu.__wrapped__)
    output = f"{card}, 595.99.02\n{other}, 595.99.02\n"
    monkeypatch.setattr(_ovrtx.subprocess, "check_output", lambda *a, **kw: output)
    with pytest.raises(UnsupportedError) as error:
        _ovrtx.require_rgb(card, backend)
    assert sdk in str(error.value)
    assert error.value.items[0].rule_id == "output.isaac.ovrtx_rgb_device"
    _ovrtx.require_rgb(other, backend)
    output = f"{card}, 595.99.02\n"
    _ovrtx.require_rgb(card, backend)


def test_ovrtx_missing_is_typed_and_warp_is_explicit(monkeypatch):
    from unienv_sim import CameraSpec, Intrinsics, SceneSpec, make_world
    from unienv_sim.errors import UnsupportedError
    from unienv_sim_isaaclab import _ovrtx

    monkeypatch.setattr(_ovrtx, "find_spec", lambda name: None)
    scene = SceneSpec(.02, cameras=[CameraSpec("cam", (32, 32), Intrinsics(32, 32, 16, 16), outputs={"rgb": None})])
    with pytest.raises(UnsupportedError, match='missing ovrtx, ovstage.*renderer="warp"') as error:
        make_world(scene, physics="isaaclab-newton").freeze_scene()
    assert error.value.items[0].consumer == "isaaclab-newton.ovrtx"
    # Test routing without requiring CUDA merely to compose the Warp branch.
    from unienv_sim.plugins import get_backend
    from unienv_sim.world._routes import plan_routes

    caps = {"isaaclab-newton": get_backend("isaaclab-newton").render.capabilities}
    assert plan_routes(scene, caps, "isaaclab-newton.warp", 1)["cam"]["rgb"] == ("isaaclab-newton", "warp")



def test_ovphysx_missing_ovrtx_reports_its_own_route(monkeypatch):
    from unienv_sim import CameraSpec, Intrinsics, SceneSpec, make_world
    from unienv_sim.errors import UnsupportedError
    from unienv_sim_isaaclab import _ovrtx

    monkeypatch.setattr(_ovrtx, "find_spec", lambda name: None)
    camera = CameraSpec("cam", (32, 32), Intrinsics(32, 32, 16, 16), outputs={"rgb": None})
    with pytest.raises(UnsupportedError, match=r"ovphysx\.ovrtx.*missing ovrtx, ovstage.*\[ovphysx\]") as error:
        make_world(SceneSpec(.02, cameras=[camera]), physics="ovphysx").freeze_scene()
    assert error.value.items[0].consumer == "ovphysx.ovrtx"
    assert 'renderer="warp"' not in str(error.value)


@pytest.mark.gpu
@pytest.mark.newton
def test_newton_floating_torque_free_energy(isaac_backend, isaac_world, newton_floating_asset):
    from unienv_sim import ObjectSpec, PhysicsSpec, SceneSpec
    from unienv_sim.conformance.scenes import host, initialize

    obj = newton_floating_asset
    world = initialize(isaac_world(SceneSpec(.001, physics=PhysicsSpec(gravity=(0., 0., 0.)),
                                              objects=[ObjectSpec("part", obj, fixed=True)]),
                                   physics=isaac_backend, num_envs=2))
    angles = np.array([1.5, np.pi / 2 - 1e-4])
    q = np.zeros((2, 7))
    q[:, 3], q[:, 5] = np.cos(angles / 2), np.sin(angles / 2)
    q[1, 3:] *= -1  # canonical readback must have nonnegative w
    v = np.tile([0., 0., 0., 2., 4., -3.], (2, 1))
    world.write_state({"part": {"joint_pos": q, "joint_vel": v}})
    assert (host(world.state()["part"]["joint_pos"])[:, 3] >= 0.).all()
    # Scene-base twists make a round trip through world space in float32.
    np.testing.assert_allclose(host(world.state()["part"]["joint_vel"]), v, atol=1e-6, rtol=5e-7)
    i = next(link.inertial.inertia for link in obj.ir.links if link.name == "carriage")
    tensor = np.array([[i[0], i[3], i[4]], [i[3], i[1], i[5]], [i[4], i[5], i[2]]])

    def energy():
        omega = host(world.state()["part"]["joint_vel"])[:, 3:]
        return .5 * np.einsum("bi,ij,bj->b", omega, tensor, omega)

    initial = energy()
    for _ in range(2000):
        world.step()
    change = energy() / initial - 1.
    print(f"2 s torque-free ball at pitch {angles}; energy drift={change}")
    np.testing.assert_allclose(change, 0., atol=.08)


@pytest.mark.gpu
@pytest.mark.newton
def test_warp_reports_dropped_cast_shadow(tmp_path, isaac_backend, isaac_world):
    from unienv_sim import DistantLight, Lighting, ObjectSpec, Pose, SceneSpec
    from unienv_sim.conformance.helpers import lighting_camera
    from unienv_sim.conformance.scenes import asset, grey_card, host, initialize

    card = grey_card(tmp_path / "shadow.urdf")
    block = ObjectSpec("block", asset("box.urdf"), Pose((.20, 0., .21)), fixed=True)
    camera = lighting_camera(f"{isaac_backend}.warp")
    patches = []
    for shadows in (False, True):
        light = DistantLight("sun", pose=Pose(quat=(np.cos(np.pi/8), 0., np.sin(np.pi/8), 0.)),
                             illuminance=1500., angle=0., cast_shadows=shadows)
        scene = SceneSpec(.02, objects=[card, block], cameras=[camera], lighting=Lighting(dome=None, lights=[light]))
        world = initialize(isaac_world(scene, physics=isaac_backend, num_envs=2))
        pipe = world.render_pipeline
        patches.append(host(pipe.render(["camera"])["camera"]["rgb"])[0, 30:35, 30:35].copy())
        assert any(row["rule_id"] == "lighting.shadows" and row["category"] == "dropped"
                   for row in pipe.output_metadata("camera", "rgb")["fallbacks"]) == shadows
        world.close()
    assert patches[0].mean() > 30.
    np.testing.assert_array_equal(*patches)


@pytest.mark.gpu
@pytest.mark.kit
def test_rtx_rgb_denoising_after_camera_teleport(tmp_path, isaac_backend, isaac_world):
    """A capture must denoise the new pose without advancing physics."""
    from unienv_sim import (
        CameraSpec,
        DistantLight,
        DomeLight,
        Intrinsics,
        Lighting,
        Pose,
        SceneSpec,
    )
    from unienv_sim.conformance.scenes import grey_card, host, initialize

    left = Pose((-.21, 0, 1.64), (0, 1, 0, 0))
    right = Pose((.21, 0, 1.64), (0, 1, 0, 0))
    camera = CameraSpec("cam", (360, 320), Intrinsics(370, 370, 179.5, 159.5), pose=left, runtime_control=True,
                        outputs=dict.fromkeys(("rgb", "depth", "seg_visual")))
    light = DistantLight("angled", pose=Pose(quat=(.9238795325, -.2705980501, .2705980501, 0)),
                         illuminance=1700., cast_shadows=False)
    scene = SceneSpec(.01, cameras=[camera], objects=[grey_card(tmp_path / "card.urdf")],
                      lighting=Lighting(lights=[light], dome=DomeLight(intensity=120.)))
    world = initialize(isaac_world(scene, physics=isaac_backend, num_envs=1))
    pipe = world.render_pipeline
    physics_steps = world.native.get_physics_step_count()

    def capture(pose):
        pipe.set_camera_pose("cam", pose)
        return {key: host(value)[0].copy() for key, value in pipe.render(["cam"])["cam"].items()}

    steady = capture(right)
    previous, moved = capture(left), capture(right)
    assert world.native.get_physics_step_count() == physics_steps
    # Inspect a non-edge patch of the card. A second difference removes broad
    # luminance gradients but detects sample-to-sample speckle (AA Off ~160).
    color = moved["rgb"][145:170, 107:150].astype(np.float32)
    np.testing.assert_allclose(moved["depth"][145:170, 107:150], 1.63, atol=1e-5)
    assert color.mean() > 60 and np.diff(color, n=2, axis=1).std() < 12
    # These pixels used to be on the card. Far from its new edges they should
    # match the converged sky, not retain the old bright silhouette.
    assert (previous["seg_visual"][145:170, 230:265] != 0).all()
    assert (moved["seg_visual"][145:170, 230:265] == 0).all()
    assert np.isinf(moved["depth"][145:170, 230:265]).all()
    np.testing.assert_array_equal(moved["seg_visual"], steady["seg_visual"])
    np.testing.assert_array_equal(moved["depth"], steady["depth"])
    world.reset()
    reset = capture(right)
    for actual in (moved, reset):
        ghost = actual["rgb"][145:170, 230:265].astype(float) - steady["rgb"][145:170, 230:265]
        assert np.max(np.abs(ghost)) <= 3
        assert np.abs(actual["rgb"].astype(float) - steady["rgb"]).mean() < 1.
    np.testing.assert_array_equal(reset["seg_visual"], steady["seg_visual"])
    np.testing.assert_array_equal(reset["depth"], steady["depth"])
    assert any(row["rule_id"] == "output.isaac.rtx_rgb_denoising" for row in world.build_report()["isaac_parity"])


def test_rtx_sampled_dome_refuses_per_clone_lights():
    from unienv_sim import CameraSpec, DistantLight, DomeLight, Intrinsics, Lighting, PointLight, SceneSpec, Uniform, make_world
    from unienv_sim.errors import SelectionError

    camera = CameraSpec("cam", (64, 64), Intrinsics(64, 64, 32, 32), outputs={"rgb": None})
    for mode in (0, 4):
        for light in (DistantLight("key", illuminance=Uniform(850., 1700.)), PointLight("key")):
            scene = SceneSpec(.02, cameras=[camera], lighting=Lighting(lights=[light], dome=DomeLight(intensity=0.)))
            world = make_world(scene, physics="isaaclab", num_envs=2,
                               render_options={"isaaclab": {"dome_light_upper_lower_strategy": mode}})
            try:
                with pytest.raises(SelectionError, match="light-sampled dome") as exc:
                    world.freeze_scene()
                assert exc.value.items[0].rule_id == "output.isaac.rtx_light_partition_with_dome"
            finally:
                world.close()


def test_ovrtx_batched_light_selection():
    from unienv_sim import CameraSpec, DistantLight, DomeLight, Intrinsics, Lighting, PointLight, SceneSpec, Uniform, make_world
    from unienv_sim.errors import SelectionError
    from unienv_sim_isaaclab._lighting import ovrtx_light_partitions

    camera = CameraSpec("cam", (64, 64), Intrinsics(64, 64, 32, 32), outputs={"rgb": None})
    for dome in (None, DomeLight(intensity=0.), DomeLight(intensity=120.)):
        for light in (DistantLight("key", illuminance=Uniform(850., 1700.)), PointLight("key")):
            scene = SceneSpec(.02, cameras=[camera], lighting=Lighting(lights=[light], dome=dome))
            world = make_world(scene, physics="isaaclab-newton", num_envs=2)
            try:
                if ovrtx_light_partitions():
                    world.freeze_scene()
                else:
                    with pytest.raises(SelectionError, match="shared distant light rig") as exc:
                        world.freeze_scene()
                    assert any(item.rule_id == "output.isaac.ovrtx_shared_lighting" for item in exc.value.items)
            finally:
                world.close()


@pytest.mark.gpu
@pytest.mark.kit
def test_rtx_limited_dome_keeps_clone_light_isolation(tmp_path, isaac_backend, isaac_world):
    from unienv_sim import CameraSpec, DistantLight, DomeLight, Intrinsics, Lighting, Pose, SceneSpec
    from unienv_sim.conformance.scenes import grey_card, host, initialize
    from unienv_sim.errors import UnsupportedError
    from unienv_sim.world.light_texture import srgb_to_linear

    camera = CameraSpec("cam", (64, 64), Intrinsics(64, 64, 32, 32), outputs={"rgb": None},
                        pose=Pose((0, 0, 2.), (0, 1, 0, 0)))
    light = DistantLight("key", illuminance=1700., angle=0., cast_shadows=False)
    scene = SceneSpec(.02, objects=[grey_card(tmp_path / "card.urdf")], cameras=[camera],
                      lighting=Lighting(lights=[light], dome=DomeLight(intensity=120.)))
    for mode in (0, 3):
        world = initialize(isaac_world(scene, physics=isaac_backend, num_envs=2,
                                       render_options={"isaaclab": {"dome_light_upper_lower_strategy": mode}}))
        try:
            pipe = world.render_pipeline

            def brightness():
                rgb = host(pipe.render(["cam"])["cam"]["rgb"])[:, 26:38, 26:38].astype(float) / 255.
                return srgb_to_linear(rgb).mean(axis=(1, 2, 3))

            before = brightness()
            edit = {"mask": [False, True], "illuminance": 850.}
            if mode == 0:
                with pytest.raises(UnsupportedError, match="light-sampled dome") as exc:
                    pipe.set_light("key", **edit)
                assert exc.value.items[0].rule_id == "output.isaac.rtx_light_partition_with_dome"
                np.testing.assert_allclose(pipe.light("key")["illuminance"], 1700.)
            else:
                pipe.set_light("key", **edit)
                np.testing.assert_allclose(brightness(), before * [1., .5], rtol=.1)
                [item] = [row for row in pipe.output_metadata("cam", "rgb")["fallbacks"]
                          if row["rule_id"] == "output.isaac.rtx_dome_diffuse"]
                assert item["category"] == "dropped" and item["opted_in"]
        finally:
            world.close()


@pytest.mark.gpu
@pytest.mark.kit
@pytest.mark.parametrize("kind", ["distant", "point"])
def test_rtx_light_brightness_across_batch_sizes(tmp_path, isaac_backend, isaac_world, kind):
    from unienv_sim import CameraSpec, DistantLight, DomeLight, Intrinsics, Lighting, PointLight, Pose, SceneSpec
    from unienv_sim.conformance.scenes import grey_card, host, initialize

    light = (DistantLight("key", illuminance=1700., cast_shadows=False) if kind == "distant" else
             PointLight("key", pose=Pose((0, 0, 2.)), power=28000., radius=.09, cast_shadows=False))
    camera = CameraSpec("camera", (64, 64), Intrinsics(64, 64, 32, 32), pose=Pose((0, 0, 2.), (0, 1, 0, 0)),
                        outputs={"rgb": None})
    lighting = Lighting(dome=DomeLight(intensity=120.) if kind == "distant" else None, lights=[light])
    scene = SceneSpec(.02, objects=[grey_card(tmp_path / "card.urdf")], cameras=[camera], lighting=lighting)
    measurements = []
    for batch in (1, 2, 4):
        world = initialize(isaac_world(scene, physics=isaac_backend, num_envs=batch))
        try:
            rgb = host(world.render_pipeline.render(["camera"])["camera"]["rgb"])[:, 26:38, 26:38].astype(float) / 255.
            linear = np.where(rgb <= .04045, rgb / 12.92, ((rgb + .055) / 1.055) ** 2.4)
            measurements.append(linear.mean(axis=(1, 2, 3)))
            rules = [row for row in world.build_report()["isaac_parity"]
                     if row["rule_id"] == "output.isaac.rtx_light_partition"]
            assert bool(rules) == (kind == "point" and batch > 1)
            if rules:
                assert rules[0]["category"] == "exact"
            if kind == "distant" and batch > 1:
                assert world.native.stage.GetPrimAtPath("/World/UniEnvLights/light_6b6579")
        finally:
            world.close()
    print(f"{kind}: linear grey-card brightness N=1,2,4: {measurements}")
    assert measurements[0][0] > .06
    for values in measurements[1:]:
        np.testing.assert_allclose(values, measurements[0][0], rtol=.1)


@pytest.mark.gpu
@pytest.mark.kit
@pytest.mark.parametrize("rgb_first", [True, False])
def test_rtx_mixed_rgb_and_depth_cameras(tmp_path, isaac_backend, isaac_world, rgb_first):
    from unienv_sim import CameraSpec, Intrinsics, Pose, SceneSpec
    from unienv_sim.conformance.scenes import grey_card, host, initialize

    pose = Pose((0, 0, 1.64), (0, 1, 0, 0))
    rgb = CameraSpec("colour", (64, 64), Intrinsics(70, 70, 32, 32), pose=pose, outputs={"rgb": None})
    depth = CameraSpec("range", (64, 64), Intrinsics(70, 70, 32, 32), pose=pose, outputs={"depth": None})
    scene = SceneSpec(.02, cameras=[rgb, depth] if rgb_first else [depth, rgb], objects=[grey_card(tmp_path / "card.urdf")])
    world = initialize(isaac_world(scene, physics=isaac_backend))
    pipe = world.render_pipeline
    depth_only = pipe.render(["range"])["range"]
    assert set(depth_only) == {"depth"}
    assert abs(host(depth_only["depth"])[0, 32, 32] - 1.63) < 1e-5
    frames = pipe.render(["colour", "range"])
    assert set(frames["colour"]) == {"rgb"} and set(frames["range"]) == {"depth"}
    assert host(frames["colour"]["rgb"])[0, 30:34, 30:34].mean() > 20
    np.testing.assert_array_equal(host(frames["range"]["depth"]), host(depth_only["depth"]))


@pytest.mark.gpu
@pytest.mark.kit
@pytest.mark.parametrize("num_envs, category", [(2, "dropped"), (4, "mapped")])
def test_rtx_dlaa_target_is_tiled_atlas(isaac_backend, isaac_world, num_envs, category):
    from unienv_sim import CameraSpec, Intrinsics, SceneSpec
    from unienv_sim.conformance.scenes import initialize

    camera = CameraSpec("cam", (32, 32), Intrinsics(32, 32, 16, 16), outputs={"rgb": None})
    world = initialize(isaac_world(SceneSpec(.02, cameras=[camera]), physics=isaac_backend, num_envs=num_envs))
    [decision] = [row for row in world.build_report()["isaac_parity"]
                  if row["rule_id"].startswith("output.isaac.rtx_rgb_denoising")]
    assert decision["category"] == category
    assert ("64×32" if num_envs == 2 else "64×64") in decision["detail"]


@pytest.mark.gpu
@pytest.mark.ovrtx
def test_ovrtx_async_latency(isaac_backend, isaac_world):
    from dataclasses import replace

    from unienv_sim import Pose
    from unienv_sim.conformance.helpers import projection_scene
    from unienv_sim.scene.spec import RenderSpec
    from unienv_sim.conformance.scenes import host, initialize

    scene = replace(projection_scene(None, ("depth",)),
                    render=RenderSpec(backends={isaac_backend: {"ovrtx": {"async_rendering": True}}}))
    world = isaac_world(scene, physics=isaac_backend, num_envs=2)
    initialize(world)
    pipe = world.render_pipeline

    def capture():
        return host(pipe.render(["camera"])["camera"]["depth"]).copy()

    first = capture()
    pipe.set_camera_pose("camera", Pose((.33, -.02, .25), scene.cameras[0].pose.quat))
    np.testing.assert_array_equal(capture(), first)
    world.step()
    assert not np.array_equal(capture(), first)
    world.reset(mask=[True, False])
    fresh = capture()
    np.testing.assert_array_equal(fresh[0], first[0])
    assert not np.array_equal(fresh[1], first[1])
    world.reset()
    np.testing.assert_array_equal(capture(), first)
    assert pipe.output_metadata("camera", "depth")["latency_frames"] == 1


def test_ovrtx_ovstage_override_refused(monkeypatch):
    from unienv_sim.errors import UnsupportedError
    from unienv_sim_isaaclab._ovrtx import renderer_cfg

    monkeypatch.setenv("ISAAC_LAB_OVRTX_USE_OVSTAGE", "1")
    with pytest.raises(UnsupportedError, match="unset ISAAC_LAB_OVRTX_USE_OVSTAGE"):
        renderer_cfg({})


def test_ovrtx_splats_points_to_warp():
    from unienv_sim import CameraSpec, Intrinsics, SceneSpec, SplatSpec
    from unienv_sim.errors import UnsupportedError
    from unienv_sim_isaaclab.spec import NEWTON
    from unienv_sim.world._routes import plan_routes

    scene = SceneSpec(.02, splats=[SplatSpec("cloud", "cloud.ply")], cameras=[
        CameraSpec("cam", (32, 32), Intrinsics(32, 32, 16, 16), outputs={"rgb": None}),
    ])
    caps = {NEWTON.name: NEWTON.render.capabilities}
    with pytest.raises(UnsupportedError, match=r"isaaclab-newton\.ovrtx.*select isaaclab-newton\.warp"):
        plan_routes(scene, caps, NEWTON.name, 1, fused=NEWTON.name)
    assert plan_routes(scene, caps, f"{NEWTON.name}.warp", 1, fused=NEWTON.name)["cam"]["rgb"] == (NEWTON.name, "warp")


@pytest.mark.gpu
@pytest.mark.parametrize("supplied", [False, True], ids=["part-usds", "composed-usd"])
def test_fr3_hand_usd_composition(isaac_backend, isaac_world, tmp_path, supplied):
    """Check the FR3 pilot's native GPU stage, not only the portable recipe."""
    from dataclasses import replace
    import os
    from pathlib import Path

    from unienv_sim import Asset, Pose, RobotSpec, SceneSpec
    from unienv_sim.assets import Frame
    from unienv_sim.assets.composition import Composition, Mount, PartInterface, eligible_pairs
    from unienv_sim.conformance.scenes import initialize, host

    directory = os.environ.get("UNIENV_SIM_LEGACY_GENESIS_ROBOTS")
    if not directory:
        pytest.skip("set UNIENV_SIM_LEGACY_GENESIS_ROBOTS to the e8d0530 collection assets/robots")
    pytest.importorskip("mujoco")
    root = Path(directory)
    arm = Asset.load(root / "franka_fr3_arm/fr3_arm.xml")
    hand = Asset.load(root / "eef/hand.xml")
    arm._interface = PartInterface("arm", {"flange": Frame(
        "flange", "fr3_link7", Pose((0, 0, .107), (.9238795325112867, 0, 0, -.3826834323650898)))})
    hand._interface = PartInterface("eef", {"mount": Frame("mount", "hand"),
                                           "tcp": Frame("tcp", "hand", Pose((0, 0, .1114)))})
    recipe = Composition("arm", {"arm": arm, "hand": hand}, (Mount("hand", "arm", "flange", prefix="g_"),))
    asset = Asset.compose(recipe, name="fr3_hand")
    # Kit must own the USD ABI before even the pilot's fixture export.
    if isaac_backend == "isaaclab":
        from unienv_sim_isaaclab._runtime import prepare_kit_assets

        prepare_kit_assets(device="cuda:0")
    else:
        from unienv_sim_isaaclab._runtime import prepare_newton_assets, prepare_ovphysx_assets

        prepare_newton_assets()
        if isaac_backend == "ovphysx":
            prepare_ovphysx_assets()
    if supplied:
        source = asset.export("usd", tmp_path / "supplied", role="physics").path
        asset = Asset.compose(replace(recipe, sources={f"{isaac_backend}:physics": source}), name=asset.name)
    else:
        # The hand is a real supplied USD with its own articulation API;
        # the arm is a generated per-part USD. Include a referenced root on
        # an active prim so the test can inspect the authored delete list-op.
        from pxr import Usd, UsdPhysics

        directory = tmp_path / "hand"
        source = hand.export("usd", directory, role="physics").path
        stage = Usd.Stage.Open(str(source))
        UsdPhysics.ArticulationRootAPI.Apply(stage.GetDefaultPrim())
        stage.GetRootLayer().Save()
        native_hand = Asset.load({"*": root / "eef/hand.xml", f"{isaac_backend}:physics": source})
        native_hand._interface = hand.interface
        recipe = replace(recipe, parts={**recipe.parts, "hand": native_hand})
        asset = Asset.compose(recipe, name=asset.name)
    world = initialize(isaac_world(SceneSpec(.02, robots=[RobotSpec("arm_hand", asset, fixed_base=True)]),
                                   physics=isaac_backend, device="cuda:0"))
    from pxr import Usd, UsdPhysics
    from unienv_sim.assets.importers.usd import read_stage
    from unienv_sim_isaaclab._usd import find_links

    handle = world.physics_assets["arm_hand"]
    assert handle.composition.realization == ("supplied" if supplied else "verbatim")
    assert handle.consistency_passed
    row = world.build_report()["assets"][f"{isaac_backend}:physics"]["arm_hand"]
    assert any(item["rule_id"] == f"asset.composition.{handle.composition.realization}" for item in row["decisions"])
    stage = world.native.stage
    base = stage.GetPrimAtPath("/World/envs/env_0/Entity0")
    roots = [prim for prim in Usd.PrimRange(base) if prim.HasAPI(UsdPhysics.ArticulationRootAPI)]
    assert len(roots) == 1
    if isaac_backend == "ovphysx":
        assert roots[0] == base
    model = base.GetChild("Asset")
    links = find_links(stage, model, handle)
    paths = {prim.GetPath(): name for name, prim in links.items()}
    mounted = [joint for prim in Usd.PrimRange(model) if (joint := UsdPhysics.FixedJoint(prim))
               and [paths.get(path) for path in joint.GetBody0Rel().GetTargets()] == ["fr3_link7"]
               and [paths.get(path) for path in joint.GetBody1Rel().GetTargets()] == ["g_world"]]
    assert len(mounted) == 1
    if not supplied:
        sources = [prim for prim in Usd.PrimRange(model) if prim.GetName() in {"Source0", "Source1"}]
        assert len(sources) == 2 and all(prim.HasAuthoredReferences() for prim in sources)
        authoring = [spec.GetInfo("apiSchemas") for p in Usd.PrimRange(model) for spec in p.GetPrimStack()
                     if spec.HasInfo("apiSchemas")]
        assert any("PhysicsArticulationRootAPI" in op.deletedItems for op in authoring)
    actual = read_stage(stage, root=links[handle.ir.root], subtree=model, articulation=True,
                        joint_collision=isaac_backend == "isaaclab-newton")
    assert eligible_pairs(actual) == eligible_pairs(handle.ir) and len(eligible_pairs(actual)) == 45
    world.step()
    assert np.isfinite(host(world.state()["arm_hand"]["joint_pos"])).all()


def test_deformable_contact_thickness_maps_to_full_vbd_interaction_distance():
    from dataclasses import replace
    from unienv_sim import ClothGrid, DeformableMaterial, DeformableSpec
    from unienv_sim.errors import UnsupportedError
    from unienv_sim_isaaclab._deformables import material_parameters, newton_contact_settings, physx_contact_radius

    cloth = DeformableSpec('sheet', 'cloth', ClothGrid((.1, .1), (3, 3)), self_collision=True,
                           material=DeformableMaterial(thickness=.001, contact_thickness=.008))
    params = material_parameters('isaaclab-newton', cloth)
    assert params['particle_radius'] == physx_contact_radius(cloth) == .004
    assert params['density'] == 1.
    assert newton_contact_settings([cloth]) == (None, .008)
    legacy = replace(cloth, name='old', material=DeformableMaterial(radius=.004))
    assert newton_contact_settings([legacy]) == (None, .004)
    with pytest.raises(UnsupportedError, match='uniform'):
        newton_contact_settings([cloth, legacy])
    with pytest.raises(UnsupportedError, match='particle_radius'):
        conflict = replace(cloth.material, overrides={'isaaclab-newton': {'particle_radius': .002}})
        material_parameters('isaaclab-newton', replace(cloth, material=conflict))


def test_newton_optix_missing_is_typed(monkeypatch):
    from unienv_sim.errors import UnsupportedError
    from unienv_sim_isaaclab._runtime import require_optix

    monkeypatch.setitem(sys.modules, "warp_optix", None)
    with pytest.raises(UnsupportedError, match=r"isaaclab\[optix\]") as error:
        require_optix("cuda:0")
    assert error.value.items[0].consumer == "isaaclab-newton.optix"


@pytest.mark.parametrize("geometry", ["cloth", "particles", "splats"])
def test_newton_optix_refuses_unsupported_geometry(geometry):
    from unienv_sim import ClothGrid, DeformableSpec, ParticleBlock, SplatSpec
    from unienv_sim.conformance.helpers import projection_scene
    from unienv_sim.errors import UnsupportedError
    from unienv_sim.plugins import get_backend
    from unienv_sim.world._routes import plan_routes

    scene = projection_scene("isaaclab-newton.optix", ["rgb"])
    if geometry == "splats":
        scene.splats = [SplatSpec("cloud", "unused.ply")]
    else:
        shape = ClothGrid((.5, .5), (4, 4)) if geometry == "cloth" else ParticleBlock((.1, .1, .1))
        scene.deformables = [DeformableSpec("soft", geometry, shape)]
    backend = "isaaclab-newton"
    with pytest.raises(UnsupportedError) as error:
        plan_routes(scene, {backend: get_backend(backend).render.capabilities}, backend, 1)
    assert error.value.items[0].consumer == "isaaclab-newton.optix"


@pytest.mark.gpu
@pytest.mark.kit
def test_kit_first_frame_tracks_fixed_fixture_joint(isaac_backend, isaac_world):
    from dataclasses import replace
    from unienv_sim import Asset, CameraSpec, Intrinsics, Pose, RobotSpec, SceneSpec
    from unienv_sim.assets.ir import Box, VisualGeom
    from unienv_sim.conformance.scenes import host, initialize

    ir = _scalar_joint_asset('fixture', 'prismatic').ir
    panel = VisualGeom('panel', Box((.16, .16, .1)))
    slider = Asset(replace(ir, links=(ir.links[0], replace(ir.links[1], visuals=(panel,)))))
    robot = RobotSpec('drawer', slider, initial_joint_positions={'joint': .25})
    camera = CameraSpec('view', (64, 64), Intrinsics(64, 64, 31.5, 31.5),
                        pose=Pose((0, 0, 1.3), (0, 1, 0, 0)), outputs={'depth': None})
    world = initialize(isaac_world(SceneSpec(.005, robots=[robot], cameras=[camera]), physics=isaac_backend))

    def check(col):
        depth = host(world.render_pipeline.render(['view'])['view']['depth'])[0]
        np.testing.assert_allclose(depth[32, col], .95, atol=.002)
        assert not np.isfinite(depth[32, 32])

    check(48)
    world.write_state({'drawer': {'joint_pos': [[-.25]]}})
    check(15)


@pytest.mark.gpu
@pytest.mark.physx
def test_remote_fixed_root_drop(isaac_backend):
    """G7 must sample the physical link on the OvPhysX host, not the client proxy."""
    if isaac_backend != "ovphysx":
        pytest.skip("requires OvPhysX")
    from pathlib import Path

    from unienv_sim import Asset, HostConfig
    from unienv_sim.assets._fixed_root_probe import fixed_root_drop

    path = Path(__file__).resolve().parents[2] / "unienv-sim/tests/fixtures/free_articulation.usda"
    result = fixed_root_drop(Asset.load(path), isaac_backend, device="cuda:0", host=HostConfig())
    assert result["status"] == "passed", result
    assert result["link"] == "Handle"
    assert not result["exposed_free_placement"]
    assert result["elapsed_s"] >= .25
    assert result["max_shift_m"] <= 1e-4
    assert result["max_rotation_rad"] <= 1e-3
