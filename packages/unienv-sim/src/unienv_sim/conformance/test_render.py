"""Known camera geometry, metric depth and stable semantic segmentation labels."""

import numpy as np
import pytest

from unienv_sim import CameraSpec, Intrinsics, ObjectSpec, Pose, SceneSpec, make_world
from unienv_sim.plugins import get_backend

from .scenes import asset, host, initialize


@pytest.fixture
def render_role(sim_backend):
    role = get_backend(sim_backend).render
    if role is None:
        pytest.skip("backend has no renderer")
    return role


def _projection_scene(variant, outputs):
    # Camera turned +90 degrees about Z: world Y becomes camera horizontal,
    # world -X vertical. Both test points are off-axis so radial depth is wrong.
    quat = (np.sqrt(.5), 0., 0., np.sqrt(.5))
    objects = [ObjectSpec("marker", asset("box.urdf"), fixed=True, pose=Pose((.18, .27, 1.8), quat)),
               ObjectSpec("other", asset("box.urdf"), fixed=True, pose=Pose((-.3, -.28, 2.1), quat))]
    return SceneSpec(.02, objects=objects, cameras=[CameraSpec("camera", (112, 80), Intrinsics(132, 81, 42, 34),
        pose=Pose((.03, -.02, .25), quat), outputs=dict.fromkeys(outputs, variant), near=.04, far=7.)])


@pytest.mark.parametrize("pairing", ["default", "split"])
def test_projection_metric_depth_and_labels(sim_backend, render_role, pairing):
    caps = render_role.capabilities
    if pairing == "split" and sim_backend in {"reference", "reference-camera"}:
        pytest.skip("reference-camera is the split reference renderer")
    for variant in caps.renderers:
        variant_caps = caps.variants.get(variant, caps)
        outputs = variant_caps.outputs & {"rgb", "depth", "seg"}
        if not outputs:
            pytest.skip("no RGB, depth or segmentation outputs to probe")
        scene = _projection_scene(f"{sim_backend}.{variant}", outputs)
        physics = sim_backend if get_backend(sim_backend).physics and pairing == "default" else "reference"
        world = make_world(scene, physics=physics, render=sim_backend, num_envs=2 if variant_caps.batched else 1)
        try:
            initialize(world)
            # Render only the second row (when batched) and check its projection
            # moved with physics, not with row zero's pose.
            mask = np.arange(world.batch_size) == world.batch_size - 1
            marker_pose = np.array([[.18, .30, 1.8, *scene.objects[0].pose.quat]])
            world.write_state({"marker": {"root_pose": marker_pose}}, mask)
            frames = {k: host(v) for k, v in world.render_pipeline.render(["camera"], mask)["camera"].items()}
            empty = world.render_pipeline.render(["camera"], mask & False)["camera"]
            for key in outputs:
                assert empty[key].shape[0] == 0
            if "rgb" in frames:
                assert frames["rgb"].shape == (1, 80, 112, 3) and frames["rgb"].dtype == np.uint8
            k = scene.cameras[0].intrinsics
            labels = world.render_pipeline.renderers[sim_backend].segmentation_labels() if "seg" in frames else {}
            if "seg" in frames:
                assert frames["seg"].dtype == np.int32
                assert set(np.unique(frames["seg"])) <= labels.keys()
            for name, (x, y, z) in [("marker", (.32, -.15, 1.55)), ("other", (-.26, .33, 1.85))]:
                front = z - .09  # camera z of the front face (not range from the optical center)
                u, v = k.fx*x/front + k.cx, k.fy*y/front + k.cy
                if "seg" in frames:
                    seg = frames["seg"][0]
                    assert labels[seg[round(v), round(u)]] in (name, f"{name}/box")
                    yy, xx = np.nonzero(seg == seg[round(v), round(u)])
                    # Independent projected silhouette bounds, including the back face.
                    corners = [(k.fx * (x+dx)/(z+dz) + k.cx, k.fy * (y+dy)/(z+dz) + k.cy)
                               for dx in (-.04, .04) for dy in (-.07, .07) for dz in (-.09, .09)]
                    lo, hi = np.min(corners, axis=0), np.max(corners, axis=0)
                    np.testing.assert_allclose([xx.min(), yy.min()], lo, atol=1.6)
                    np.testing.assert_allclose([xx.max(), yy.max()], hi, atol=1.6)
                if "rgb" in frames and variant_caps.pbr != "none":
                    color = frames["rgb"][0, round(v), round(u)]
                    assert color[0] > color[1] and color[0] > color[2]  # the authored orange base color
                if "depth" in frames:
                    assert frames["depth"].shape == (1, 80, 112) and frames["depth"].dtype == np.float32
                    assert frames["depth"][0, round(v), round(u)] == pytest.approx(front, abs=5e-4)
        finally:
            world.close()


def test_debug_pass_does_not_contaminate_rgb(sim_backend, render_role):
    caps = render_role.capabilities
    if not caps.debug_draw_separate_pass:
        pytest.skip("separate debug pass not declared")
    assert {"rgb", "rgb_debug"} <= caps.outputs
    for variant in caps.renderers:
        scene = _projection_scene(f"{sim_backend}.{variant}", ("rgb", "rgb_debug"))
        name = sim_backend if get_backend(sim_backend).physics else "reference"
        world = initialize(make_world(scene, physics=name, render=sim_backend, num_envs=2 if caps.batched else 1))
        try:
            pipeline = world.render_pipeline
            clean = pipeline.render(["camera"])["camera"]
            np.testing.assert_array_equal(clean["rgb"], clean["rgb_debug"])
            mask = np.arange(world.batch_size) == world.batch_size - 1
            assert world.viz.enabled
            assert pipeline.output_metadata("camera", "rgb_debug")["renderer"] == f"{sim_backend}.{variant}"
            world.viz.sphere((.03, -.02, 1.), .08, color=(1, 0, 0, 1), mask=mask)
            drawn = pipeline.render(["camera"])["camera"]
            np.testing.assert_array_equal(clean["rgb"], drawn["rgb"])
            np.testing.assert_array_equal(clean["rgb"][~mask], drawn["rgb_debug"][~mask])
            assert np.any(drawn["rgb_debug"][mask] != clean["rgb"][mask])
            world.viz.end_frame()
            np.testing.assert_array_equal(pipeline.render(["camera"])["camera"]["rgb_debug"], clean["rgb"])
        finally:
            world.close()


def test_depth_tested_debug_overlay(sim_backend, render_role):
    caps = render_role.capabilities
    variants = [variant for variant in caps.renderers if {"rgb", "depth"} <= caps.variants.get(variant, caps).outputs]
    if not variants:
        pytest.skip("overlay probe requires a variant with both RGB and optical-axis depth")
    for variant in variants:
        route = f"{sim_backend}.{variant}"
        camera = CameraSpec("camera", (96, 72), Intrinsics(80, 80, 48, 36), near=.04, far=5,
                            outputs={"rgb": route, "depth": route, "rgb_debug": "overlay"})
        scene = SceneSpec(.02, cameras=[camera], objects=[
            ObjectSpec("block", asset("box.urdf"), fixed=True, pose=Pose((0, 0, 1.4)))])
        physics = sim_backend if get_backend(sim_backend).physics else "reference"
        world = initialize(make_world(scene, physics=physics, render=sim_backend, num_envs=2 if caps.batched else 1))
        try:
            pipeline = world.render_pipeline
            clean = {key: host(value) for key, value in pipeline.render(["camera"])["camera"].items()}
            n = world.batch_size
            mask = np.arange(n) == n - 1
            assert world.viz.enabled
            assert pipeline.output_metadata("camera", "rgb_debug")["renderer"] == "overlay"
            assert 1.2 < clean["depth"][-1, 36, 48] < 1.5
            np.testing.assert_array_equal(clean["rgb"], clean["rgb_debug"])
            world.viz.arrow((-.6, 0, 2), (.6, 0, 2), width=.045, mask=mask, name="behind")
            behind = {key: host(value) for key, value in pipeline.render(["camera"])["camera"].items()}
            np.testing.assert_array_equal(behind["rgb"], clean["rgb"])
            np.testing.assert_array_equal(behind["rgb_debug"][~mask], clean["rgb"][~mask])
            np.testing.assert_array_equal(behind["rgb_debug"][-1, 36, 48], clean["rgb"][-1, 36, 48])
            assert np.any(behind["rgb_debug"][-1] != clean["rgb"][-1])
            world.viz.clear("behind")
            world.viz.arrow((-.25, 0, 1), (.25, 0, 1), width=.045, mask=mask, color=(0, 1, 0, 1))
            front = {key: host(value) for key, value in pipeline.render(["camera"])["camera"].items()}
            np.testing.assert_array_equal(front["rgb"], clean["rgb"])
            np.testing.assert_array_equal(front["rgb_debug"][-1, 36, 48], [0, 255, 0])
        finally:
            world.close()
