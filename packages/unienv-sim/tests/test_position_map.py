"""Portable contracts for depth-derived camera position."""
from dataclasses import replace

import numpy as np
import pytest

from unienv_sim import CameraSpec, Intrinsics, Pose, SceneSpec, make_env, make_world
from unienv_sim.errors import UnsupportedError
from unienv_sim.nodes import CameraNode
from unienv_sim.plugins import RenderCapabilities
from unienv_sim.world._routes import plan_routes
from unienv_sim.world.image_passes import position_from_depth


def test_position_unprojects_batch_with_off_center_intrinsics_and_invalid_depth():
    cam = CameraSpec("cam", (3, 2), Intrinsics(4., 2., 1., .5), near=.25, far=4.)
    depth = np.array([[[2., .25, 4.], [np.inf, 1., 0.]],
                      [[2., np.nan, -1.], [.1, 1., 4.]]])
    a = 2**-.5
    poses = [[1., 2., 3., 1., 0., 0., 0.], [-2., -1., 1., a, 0., 0., a]]
    position = position_from_depth(depth, cam, poses)
    assert position.shape == (2, 2, 3, 3) and position.dtype == np.float32
    np.testing.assert_allclose(position[0, 0, :2], [[.5, 1.5, 5.], [1., 1.9375, 3.25]])
    np.testing.assert_allclose(position[1, (0, 1), (0, 1)], [[-1.5, -1.5, 3.], [-2.25, -1., 2.]])
    np.testing.assert_array_equal(np.isnan(position).all(-1),
                                  [[[False, False, True], [True, False, True]],
                                   [[False, True, True], [True, False, True]]])


def test_position_requires_optical_depth_and_inherits_depth_route():
    cam = CameraSpec("cam", (3, 2), Intrinsics(1, 1, 1, .5), outputs={"position": None, "depth": "other"})
    color = RenderCapabilities(renderers=("rgb",), outputs=frozenset({"rgb"}))
    depth = RenderCapabilities(renderers=("geometry",), outputs=frozenset({"depth"}))
    caps = {"color": color, "other": depth}
    assert plan_routes(SceneSpec(.02, cameras=[cam]), caps, "color", 1)["cam"] == {
        "position": ("other", "geometry"), "depth": ("other", "geometry")}
    with pytest.raises(UnsupportedError, match="position requires optical depth"):
        plan_routes(SceneSpec(.02, cameras=[replace(cam, outputs={"position": None})]), caps, "color", 1)
    with pytest.raises(UnsupportedError, match="invalid intrinsics"):
        plan_routes(SceneSpec(.02, cameras=[replace(cam, intrinsics=Intrinsics(0, 1, 1, .5))]), caps, "color", 1)


def test_camera_node_position_only_sparse_runtime_update():
    from unienv_sim.conformance.helpers import projection_scene

    scene = projection_scene("reference-camera", ("position",))
    scene.cameras[0].runtime_control = True
    world = make_world(scene, physics="reference", render="reference-camera", num_envs=3,
                       render_mask=np.array([True, False, True]))
    node = CameraNode(world, "camera", "camera")
    env = make_env(world, [node])
    try:
        env.reset()
        before, = node.get_observation().values()
        assert before.shape == (3, 80, 112, 3)
        assert np.isfinite(before[0]).any() and np.isnan(before[1]).all()
        meta = node.observation_space["position"].metadata
        assert (meta["frame"], meta["units"], meta["layout"]) == ("world", "m", "HWC")
        mask = np.array([False, False, True])
        pose = scene.cameras[0].pose
        world.render_pipeline.set_camera_pose("camera", Pose((.08, -.02, .25), pose.quat), mask)
        node.after_reset(mask=mask)
        after = node.get_observation()["position"]
        np.testing.assert_array_equal(after[:2], before[:2])
        assert not np.array_equal(after[2], before[2], equal_nan=True)
        assert np.isfinite(after[2]).any()
    finally:
        env.close()
