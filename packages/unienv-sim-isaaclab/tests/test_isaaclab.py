"""Plugin-specific checks; set UNIENV_ISAAC_BACKEND for a live GPU test."""
import os
import subprocess
import sys

import numpy as np
import pytest


def test_discovery_without_simulator():
    code = """
import sys
from unienv_sim.plugins import get_backend
before = set(sys.modules)
for name, variant in [('isaaclab', 'rtx'), ('isaaclab-newton', 'warp')]:
    spec = get_backend(name)
    assert spec.families == ('isaac',)
    assert spec.hosting.python == '==3.12.*'
    assert spec.render.capabilities.renderers == (variant,)
    assert spec.render.capabilities.output_devices == ('cuda',)
    path, = spec.render.capabilities.graphics
    assert path.api == variant
    assert path.verified == (('nvidia:rtx',) if variant == 'rtx' else ('nvidia:cuda',))
    assert spec.physics.capabilities.slot_modes == frozenset({'park', 'reload'})
    assert spec.physics.capabilities.seeding == 'none'
    assert spec.physics.capabilities.worlds_per_process == 1
assert not ({'isaaclab', 'omni', 'torch', 'newton', 'pxr'}.intersection(sys.modules) - before)
"""
    subprocess.run([sys.executable, "-c", code], check=True)


def test_ball_rotation_vector_roundtrip():
    torch = pytest.importorskip("torch")
    from unienv_sim_isaaclab._binding import quaternion, rotation_vector

    vectors = torch.tensor([[0., 0., 0.], [1.e-8, 0., 0.], [.7, -.11, .6]])
    q = quaternion(vectors)
    torch.testing.assert_close(rotation_vector(q), vectors)
    torch.testing.assert_close(rotation_vector(-q), vectors)


def test_normal_in_camera_frame():
    backend = os.getenv("UNIENV_ISAAC_BACKEND")
    if not backend:
        pytest.skip("set UNIENV_ISAAC_BACKEND in an installed Isaac Lab environment")
    from unienv_sim import CameraSpec, Intrinsics, ObjectSpec, Pose, SceneSpec, make_world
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
    world = make_world(scene, physics=backend, num_envs=2)
    try:
        initialize(world)
        images = world.render_pipeline.render(["camera"], mask=[False, True])["camera"]
        normal = host(images["normals"])
        assert normal.dtype == np.float32 and normal.shape == (1, 64, 64, 3)
        np.testing.assert_allclose(normal[0, 32, 32], [0, 0, -1], atol=.015)
        assert np.isnan(normal[0, 0, 0]).all()
        np.testing.assert_allclose(host(images["depth"])[0, 32, 32], .91, atol=.001)
    finally:
        world.close()


@pytest.mark.parametrize("split", [False, True])
def test_camera_mounted_on_moved_body(split):
    backend = os.getenv("UNIENV_ISAAC_BACKEND")
    if not backend:
        pytest.skip("set UNIENV_ISAAC_BACKEND in an installed Isaac Lab environment")
    from unienv_sim import CameraSpec, Intrinsics, ObjectSpec, Pose, SceneSpec, make_world
    from unienv_sim.conformance.scenes import asset, host, initialize

    box = asset("box.urdf")
    scene = SceneSpec(.02, objects=[ObjectSpec("mount", box, fixed=True),
                                  ObjectSpec("target", box, fixed=True, pose=Pose((0, 0, 2.)))],
                      cameras=[CameraSpec("mounted", (64, 64), Intrinsics(80, 80, 31.5, 31.5),
                                          mount=("mount", "box"), pose=Pose((0, 0, .5)),
                                          outputs={"depth": None})])
    world = make_world(scene, physics="reference" if split else backend, render=backend, num_envs=3)
    try:
        initialize(world)
        mask = np.array([True, False, True])
        world.write_state({"mount": {"root_pose": np.array([[0, 0, .2, 1, 0, 0, 0],
                                                          [0, 0, .3, 1, 0, 0, 0]])}}, mask=mask)
        depth = host(world.render_pipeline.render(["mounted"], mask)["mounted"]["depth"])
        np.testing.assert_allclose(depth[:, 32, 32], [1.21, 1.11], atol=.001)
    finally:
        world.close()


def test_overlapping_clones_do_not_collide():
    backend = os.getenv("UNIENV_ISAAC_BACKEND")
    if not backend:
        pytest.skip("set UNIENV_ISAAC_BACKEND in an installed Isaac Lab environment")
    from unienv_sim import ObjectSpec, SceneSpec, make_world
    from unienv_sim.conformance.scenes import asset, host, initialize

    # Two boxes straddle the common env boundary, deliberately interpenetrating
    # in world coordinates. Collision filtering must isolate the clones.
    world = make_world(SceneSpec(.02, objects=[ObjectSpec("box", asset("box.urdf"))]),
                       physics=backend, num_envs=2, options={"env_spacing": .05})
    try:
        initialize(world)
        for _ in range(5):
            world.step()
        np.testing.assert_allclose(host(world.state()["box"]["root_twist"])[:, :2], 0., atol=1.e-5)
    finally:
        world.close()


def test_fixed_box_teleport_moves_collision():
    backend = os.getenv("UNIENV_ISAAC_BACKEND")
    if not backend:
        pytest.skip("set UNIENV_ISAAC_BACKEND in an installed Isaac Lab environment")
    from unienv_sim import ObjectSpec, Pose, SceneSpec, make_world
    from unienv_sim.conformance.scenes import asset, host, initialize

    box = asset("box.urdf")
    world = make_world(SceneSpec(.02, objects=[ObjectSpec("support", box, fixed=True),
                                               ObjectSpec("drop", box, pose=Pose((0, 0, .5)))]),
                       physics=backend, num_envs=2)
    try:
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
    finally:
        world.close()


def test_fixed_robot_teleport_survives_step():
    backend = os.getenv("UNIENV_ISAAC_BACKEND")
    if not backend:
        pytest.skip("set UNIENV_ISAAC_BACKEND in an installed Isaac Lab environment")
    from unienv_sim import make_world
    from unienv_sim.conformance.scenes import arm_scene, host, initialize

    world = make_world(arm_scene(), physics=backend, num_envs=2)
    try:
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
    finally:
        world.close()


def test_newton_planar_native_kinematics():
    backend = os.getenv("UNIENV_ISAAC_BACKEND")
    if backend != "isaaclab-newton":
        pytest.skip("Newton/MJWarp D6 planar path")
    from unienv_sim import Asset, Fixed, Pose, RobotSpec, SceneSpec, make_world
    from unienv_sim.assets import AssetIR, Inertial, Joint, Link
    from unienv_sim.conformance.scenes import host, initialize
    from unienv_sim_isaaclab._binding import wxyz

    ir = AssetIR("planar", "base", (Link("base"), Link("child", Inertial(.5, inertia=(.1, .1, .1, 0, 0, 0)))),
                 (Joint("plane", "planar", "base", "child", axis=(.6, 0., .8), pivot=(.03, .02, .1)),))
    scene = SceneSpec(.02, robots=[RobotSpec("robot", Asset(ir), base_pose=Pose((0, 0, 1)),
                                            initial_joint_positions={"plane": Fixed((.07, .13, .6))})])
    world = make_world(scene, physics=backend, num_envs=2)
    try:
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
    finally:
        world.close()


@pytest.mark.parametrize("kind, offset, height", [("plane", 0., .09), ("weld", .4, .18)])
def test_masked_fixed_plane_and_welded_support(kind, offset, height):
    backend = os.getenv("UNIENV_ISAAC_BACKEND")
    if not backend:
        pytest.skip("set UNIENV_ISAAC_BACKEND in an installed Isaac Lab environment")
    from dataclasses import replace

    from unienv_sim import Asset, ObjectSpec, Pose, SceneSpec, make_world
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
    world = make_world(scene, physics=backend, num_envs=2)
    try:
        initialize(world)
        world.write_state({"support": {"root_pose": [[0., 0., .4, 1., 0., 0., 0.]]}}, mask=[False, True])
        if kind == "weld":
            np.testing.assert_allclose(host(world.body_poses("support"))[:, 1, :3], [[offset, 0., 0.], [offset, 0., .4]])
        for _ in range(160):
            world.step()
        np.testing.assert_allclose(host(world.state()["drop"]["root_pose"])[:, 2], [height, height + .4], atol=.02)
    finally:
        world.close()


@pytest.mark.parametrize("split", [False, True])
def test_masked_slot_switch_changes_segmentation(split):
    backend = os.getenv("UNIENV_ISAAC_BACKEND")
    if not backend:
        pytest.skip("set UNIENV_ISAAC_BACKEND in an installed Isaac Lab environment")
    from unienv_sim import CameraSpec, Intrinsics, ObjectSlot, ObjectSpec, Pose, SceneSpec, make_world
    from unienv_sim.conformance.scenes import asset, host, initialize

    box = asset("box.urdf")
    scene = SceneSpec(.02, slots=[ObjectSlot("slot", [
        ObjectSpec("front", box, fixed=True, pose=Pose((0., 0., 1.5))),
        ObjectSpec("back", box, fixed=True, pose=Pose((0., 0., 2.))),
    ], mode="park", p=[1, 0])], cameras=[CameraSpec("view", (48, 48), Intrinsics(52., 52., 24., 24.),
                                                   outputs={"seg_visual": None, "depth": None})])
    world = make_world(scene, physics="reference" if split else backend, render=backend, num_envs=2)
    try:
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
    finally:
        world.close()


def test_recordable_native_wrench_and_ray_caster():
    backend = os.getenv("UNIENV_ISAAC_BACKEND")
    if not backend:
        pytest.skip("set UNIENV_ISAAC_BACKEND in an installed Isaac Lab environment")
    from unienv_sim import Asset, AssetIR, NativeElement, ObjectSpec, Pose, SceneSpec, make_world
    from unienv_sim.assets.ir import CollisionGeom, Inertial, Link, TriangleMesh
    from unienv_sim.conformance.scenes import host, initialize
    from unienv_sim.conformance.test_sensors import sensor_case

    import trimesh

    # Use a closed, thick mesh: the MJWarp solver rejects planar trimeshes.
    mesh = trimesh.creation.box(extents=(8., .1, 4.))
    wall_shape = TriangleMesh(tuple(map(tuple, mesh.vertices)), tuple(map(tuple, mesh.faces)))
    wall = Asset(AssetIR("wall", "wall", (Link("wall", Inertial(1.), collisions=(
        CollisionGeom("surface", wall_shape, mesh_approximation="convex_hull"),)),)))
    scene, _ = sensor_case("JointTorque")
    scene.objects = (ObjectSpec("wall", wall, Pose((0., 2.05, .5)), fixed=True),)
    world = make_world(scene, physics=backend, num_envs=2)
    caster = {"type": "range", "mount": ["rig", "base"], "position": [0., 0., .5],
              "directions": [[0., 1., 0.], [0., -1., 0.]], "max_range": 5.}

    world.scene.add_native_element(NativeElement("load_cell", backend, "sensor",
                                                {"type": "joint_wrench", "mount": ["rig", "load"]}))
    if backend == "isaaclab":
        # The explicit USD target is part of Kit's native (nonportable) API.
        caster["mesh_prim_path"] = "/World/envs/env_0/Entity1/Asset/Asset/L0_wall/C0_surface"
    world.scene.add_native_element(NativeElement("rays", backend, "sensor", caster))
    try:
        initialize(world)
        for _ in range(12):
            world.step()
        wrench = world.native_element("load_cell")
        assert len(wrench.body_names) >= 1
        force = host(wrench.data.force.torch)
        assert force.shape[0] == 2 and np.max(np.linalg.norm(force, axis=-1)) > 1.
        ray = world.native_element("rays")
        if backend == "isaaclab":
            # Upstream Kit's mesh raycaster returns world hit points.
            depth = np.linalg.norm(host(ray.data.ray_hits_w.torch) - host(ray.data.pos_w.torch)[:, None], axis=-1)
        else:
            depth = host(ray.data.ray_distances.torch)
        np.testing.assert_allclose(depth[:, 0], 2., atol=.01)
        assert np.isposinf(depth[:, 1]).all()
        assert all(row["status"] == "built" for row in world.build_report()["native_elements"].values())
        if backend == "isaaclab-newton":
            world.write_state({"wall": {"root_pose": [[0., 3.05, .5, 1., 0., 0., 0.]]}}, mask=[False, True])
            ray.update(0., force_recompute=True)
            np.testing.assert_allclose(host(ray.data.ray_distances.torch)[:, 0], [2., 3.], atol=.01)
    finally:
        world.close()


@pytest.mark.parametrize("source", ["object", "distribution", "geometry", "runtime"])
def test_newton_restitution_refuses_without_a_simulator(source):
    from dataclasses import replace
    from types import SimpleNamespace

    from unienv_sim import Asset, ObjectSpec, SceneSpec, Uniform, make_world
    from unienv_sim.conformance.scenes import asset
    from unienv_sim_isaaclab.components import BodyProperties

    if source == "runtime":
        # No initialized world, indexing or conversion is needed for refusal.
        with pytest.raises(NotImplementedError, match="isaaclab-newton.*restitution"):
            BodyProperties(SimpleNamespace(physx=False)).set("box", "restitution", [[.8]])
        return
    box = asset("box.urdf")
    if source == "geometry":
        link = box.ir.links[0]
        geom = link.collisions[0]
        box = Asset(replace(box.ir, links=(replace(link, collisions=(
            replace(geom, contact=replace(geom.contact, restitution=.8)),)),)))
    authored = {"geometry": None, "object": .8, "distribution": Uniform(0., .8)}[source]
    world = make_world(SceneSpec(.02, objects=[ObjectSpec("box", box, restitution=authored)]),
                       physics="isaaclab-newton")
    with pytest.raises(ValueError, match="isaaclab-newton.*restitution"):
        world.freeze_scene()
