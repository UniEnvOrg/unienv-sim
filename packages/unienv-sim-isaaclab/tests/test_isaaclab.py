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
