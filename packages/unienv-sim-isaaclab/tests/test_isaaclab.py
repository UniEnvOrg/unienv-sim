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
    assert spec.physics.capabilities.slot_modes == frozenset({'reload'})
    assert spec.physics.capabilities.seeding == 'none'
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
