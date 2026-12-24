"""Known camera geometry, metric depth and stable semantic segmentation labels."""

from dataclasses import replace
from importlib.util import find_spec
from itertools import combinations

import numpy as np
import pytest
from unienv_interface.remote import RemoteError

from unienv_sim import Asset, CameraSpec, Intrinsics, ObjectSlot, ObjectSpec, Pose, SceneSpec, SplatSpec, make_world
from unienv_sim.assets import AssetOverrides, LinkOverride
from unienv_sim.assets.ir import Joint
from unienv_sim.plugins import get_backend
from unienv_sim.world.graphics import GraphicsUnavailable

from .helpers import physics_for_render, renderer_for_pairing, write_gaussian_ply, projection_scene
from .render_probes import check_box_projection
from .parity_evidence import claim
from .pytest_plugin import probed_variants, requested_backends
from .scenes import asset, grey_card, host, initialize


def test_pinhole_miss_sentinels(sim_backend, graphics_path, tmp_path):
    """A sub-near off-axis surface is a miss, not an unrendered pixel."""
    if graphics_path is None or sim_backend not in ('mujoco', 'isaaclab-newton'):
        pytest.skip('MuJoCo and Newton pinhole clipping')
    variant, api, device, forced = graphics_path
    route = f'{sim_backend}.{variant}'
    camera = CameraSpec('camera', (256, 128), Intrinsics(128, 128, 128, 64), near=1., far=4.,
                        outputs={'depth': route, 'seg_link': route})
    card = grey_card(tmp_path / 'card.urdf')
    # At u=32, range exceeds one metre but optical Z is below the near plane.
    scene = SceneSpec(.01, cameras=[camera], objects=[
        replace(card, name='clipped', pose=Pose((-.675, 0., .9))),
        replace(card, name='visible', pose=Pose((.9, 0., 1.2))),
    ])
    try:
        world = make_world(scene, physics=sim_backend, render=sim_backend,
                           render_options={sim_backend: {'graphics': api, 'device': device}})
        try:
            initialize(world)
            pipeline = world.render_pipeline
            assert pipeline.output_metadata('camera', 'seg_link')['renderer'] == route
            images = pipeline.render(['camera'])['camera']
            seg = host(images['seg_link'])[0, 64]
            depth = host(images['depth'])[0, 64]
            assert seg[224] > 0 and np.isfinite(depth[224])
            for u in (32, 128):  # clipped and empty respectively
                assert seg[u] == 0 and np.isposinf(depth[u])
        finally:
            world.close()
    except GraphicsUnavailable as exc:
        if not forced:
            pytest.skip(str(exc))
        raise


def test_projection_metric_depth_and_labels(sim_backend, render_role, graphics_path, record_property):
    if graphics_path is None:
        pytest.skip("backend has no drawing paths")
    variant, api, device, forced = graphics_path
    caps = render_role.capabilities
    variant_caps = caps.for_variant(variant)
    settings = {"graphics": api, "device": device} if api is not None else {}
    report = {"renderer": f"{sim_backend}.{variant}", "render_api": api, "render_device": device, "render_gpu": None}
    record_property("graphics_path", report)
    provenance = []
    record_property("render_devices", provenance)
    pairings = ("default", "split") if get_backend(sim_backend).physics is not None else ("split",)
    for pairing in pairings:
        render = renderer_for_pairing(sim_backend, split=pairing == "split")
        outputs = variant_caps.outputs & {"rgb", "depth", "seg_link"}
        if not outputs:
            pytest.skip("no RGB, depth or segmentation outputs to probe")
        scene = projection_scene(f"{render}.{variant}", outputs)
        physics = physics_for_render(sim_backend, split=pairing == "split")
        try:
            world = make_world(scene, physics=physics, render=render, num_envs=2 if variant_caps.batched else 1,
                               render_options={render: settings})
            try:
                initialize(world)
            except BaseException:
                world.close()
                raise
        except GraphicsUnavailable as exc:
            if not forced:
                pytest.skip(str(exc))
            raise
        except RemoteError as exc:
            if not forced and exc.type == GraphicsUnavailable.__name__:
                pytest.skip(exc.message)
            raise
        try:
            # Render only the second row (when batched) and check its projection
            # moved with physics, not with row zero's pose.
            mask = np.arange(world.batch_size) == world.batch_size - 1
            marker_pose = np.array([[.18, .30, 1.8, *scene.objects[0].pose.quat]])
            world.write_state({"marker": {"root_pose": marker_pose}}, mask)
            frames = {k: host(v) for k, v in world.render_pipeline.render(["camera"], mask)["camera"].items()}
            empty = world.render_pipeline.render(["camera"], mask & False)["camera"]
            for key in outputs:
                assert empty[key].shape[0] == 0
            background = world.render_pipeline.output_metadata("camera", sorted(outputs)[0])
            if api is not None:
                assert background["render_api"] == api
                assert background["render_device"] == device
                assert "render_gpu" in background
                if device == "cpu":
                    assert background["render_gpu"] is None
            provenance.append({k: v for k, v in background.items() if k.startswith("render_") or k == "renderer"})
            if "rgb" in frames:
                assert frames["rgb"].shape == (1, 80, 112, 3) and frames["rgb"].dtype == np.uint8
            labels = world.render_pipeline.segmentation_labels("camera", "link") if "seg_link" in frames else {}
            if "seg_link" in frames:
                assert frames["seg_link"].dtype == np.int32
                assert set(np.unique(frames["seg_link"])) <= labels.keys()
                assert world.render_pipeline.output_metadata("camera", "seg_link")["labels"] == labels
            if "depth" in frames:
                assert frames["depth"].dtype == np.float32
            for name, (x, y, z) in [("marker", (.32, -.15, 1.55)), ("other", (-.26, .33, 1.85))]:
                evidence = check_box_projection(scene.cameras[0], frames, labels, name, (x, y, z),
                                                bounds_atol=1.6, depth_atol=5e-4)
                u, v = evidence["pixel"]
                if "rgb" in frames and variant_caps.pbr != "none":
                    color = frames["rgb"][0, v, u]
                    assert color[0] > color[1] and color[0] > color[2]  # the authored orange base color
        finally:
            world.close()



def test_debug_pass_does_not_contaminate_rgb(sim_backend, render_role, record_property):
    caps = render_role.capabilities
    if not any(caps.for_variant(v).debug_draw_separate_pass for v in probed_variants(caps)):
        pytest.skip("separate debug pass not declared")
    verified = []
    for variant in probed_variants(caps):
        if not caps.variants.get(variant, caps).debug_draw_separate_pass:
            continue
        scene = projection_scene(f"{sim_backend}.{variant}", ("rgb", "rgb_debug"))
        name = physics_for_render(sim_backend)
        world = initialize(make_world(scene, physics=name, render=sim_backend, num_envs=2 if caps.batched else 1))
        try:
            pipeline = world.render_pipeline
            clean = {key: host(value) for key, value in pipeline.render(["camera"])["camera"].items()}
            np.testing.assert_array_equal(clean["rgb"], clean["rgb_debug"])
            mask = np.arange(world.batch_size) == world.batch_size - 1
            assert world.viz.enabled
            assert pipeline.output_metadata("camera", "rgb_debug")["renderer"] == f"{sim_backend}.{variant}"
            world.viz.sphere((.03, -.02, 1.), .08, color=(1, 0, 0, 1), mask=mask)
            drawn = {key: host(value) for key, value in pipeline.render(["camera"])["camera"].items()}
            np.testing.assert_array_equal(clean["rgb"], drawn["rgb"])
            np.testing.assert_array_equal(clean["rgb"][~mask], drawn["rgb_debug"][~mask])
            assert np.any(drawn["rgb_debug"][mask] != clean["rgb"][mask])
            world.viz.end_frame()
            np.testing.assert_array_equal(host(pipeline.render(["camera"])["camera"]["rgb_debug"]), clean["rgb"])
            verified.append(claim(f"{sim_backend}.{variant}", "debug.separate_pass", "native"))
        finally:
            world.close()
    record_property("parity", verified)


def test_depth_tested_debug_overlay(sim_backend, render_role):
    caps = render_role.capabilities
    variants = [variant for variant in probed_variants(caps) if {"rgb", "depth"} <= caps.for_variant(variant).outputs]
    if not variants:
        pytest.skip("overlay probe requires a variant with both RGB and optical-axis depth")
    for variant in variants:
        route = f"{sim_backend}.{variant}"
        camera = CameraSpec("camera", (96, 72), Intrinsics(80, 80, 48, 36), near=.04, far=5,
                            outputs={"rgb": route, "depth": route, "rgb_debug": "overlay"})
        scene = SceneSpec(.02, cameras=[camera], objects=[
            ObjectSpec("block", asset("box.urdf"), fixed=True, pose=Pose((0, 0, 1.4)))])
        physics = physics_for_render(sim_backend)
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


def test_geometric_normals(sim_backend, render_role):
    caps = render_role.capabilities
    if "normals" not in caps.outputs:
        pytest.skip("camera-space normals not advertised")
    theta = .45
    quat = (np.cos(theta/2), 0., np.sin(theta/2), 0.)
    k = Intrinsics(145., 113., 47.5, 39.5)
    physics = physics_for_render(sim_backend)
    for variant in probed_variants(caps):
        if "normals" not in caps.for_variant(variant).outputs:
            continue
        scene = SceneSpec(.02, objects=[ObjectSpec("tilted", asset("box.urdf"), fixed=True, pose=Pose((0,0,1), quat))],
                          cameras=[CameraSpec("camera", (96, 80), k, outputs={"normals": f"{sim_backend}.{variant}"})])
        world = initialize(make_world(scene, physics=physics, render=sim_backend))
        try:
            normals = host(world.render_pipeline.render(["camera"])["camera"]["normals"])
            assert normals.shape == (1, 80, 96, 3) and normals.dtype == np.float32
            n = [-np.sin(theta), 0., -np.cos(theta)]
            np.testing.assert_allclose(normals[0, 40, round(k.cx - k.fx*.09*np.sin(theta)/(1 - .09*np.cos(theta)))], n, atol=.01)
            if world.render_pipeline.output_metadata("camera", "normals").get("invalid") == "nan":
                assert np.isnan(normals[0, 0, 0]).all()
        finally:
            world.close()


def test_env_map_illuminates_geometry(sim_backend, render_role, tmp_path):
    from PIL import Image
    from unienv_sim import DomeLight, Lighting

    caps = render_role.capabilities
    variants = {v: caps.for_variant(v).lighting for v in probed_variants(caps)
                if "texture" in caps.for_variant(v).lighting.dome}
    if not variants:
        pytest.skip("image-based lighting not advertised")
    physics = physics_for_render(sim_backend)
    # The sky is red in the world's upper hemisphere and blue in the lower
    # one. Check the card itself, not just the sky, from both sides.
    path = tmp_path / "hemispheres.png"
    image = np.zeros((32, 64, 3), np.uint8)
    image[:16, :, 0], image[16:, :, 2] = 255, 255
    Image.fromarray(image).save(path)
    card = grey_card(tmp_path / "env-card.urdf")
    for variant, lighting_caps in variants.items():
        cameras = [CameraSpec(name, (48, 48), Intrinsics(48, 48, 24, 24), pose=pose,
                              outputs={"rgb": f"{sim_backend}.{variant}"})
                   for name, pose in (("above", Pose((0, 0, 2), (0, 1, 0, 0))), ("below", Pose((0, 0, -2))))]
        scene = SceneSpec(.02, objects=[card], cameras=cameras,
                          lighting=Lighting(dome=DomeLight(texture=str(path), intensity=250.,
                                            cast_shadows=lighting_caps.texture_dome_shadows != "never"), lights=()))
        world = make_world(scene, physics=physics, render=sim_backend)
        try:
            initialize(world)
            frames = world.render_pipeline.render(["above", "below"])
            above, below = (host(frames[n]["rgb"])[0] for n in ("above", "below"))
            red, blue = (frame[22:26, 22:26].mean(axis=(0, 1)) for frame in (above, below))
            assert red[0] > red[2] + 10 and blue[2] > blue[0] + 10, (variant, red, blue)
            # The rays that miss geometry point into the opposite hemisphere.
            assert above[1, 1, 2] > above[1, 1, 0] and below[1, 1, 0] > below[1, 1, 2]
        finally:
            world.close()


@pytest.mark.parametrize("pass_kind", ["native", "overlay"])
def test_debug_arrow_projection(sim_backend, render_role, pass_kind):
    caps = render_role.capabilities
    variants = []
    for variant in probed_variants(caps):
        variant_caps = caps.for_variant(variant)
        if (pass_kind == "native" and variant_caps.debug_draw_separate_pass or
                pass_kind == "overlay" and {"rgb", "depth"} <= variant_caps.outputs):
            variants.append(variant)
    if not variants:
        pytest.skip(f"no renderer supports the {pass_kind} debug pass")
    physics = physics_for_render(sim_backend)
    for variant in variants:
        route = f"{sim_backend}.{variant}"
        outputs = ({"rgb_debug": route} if pass_kind == "native" else
                   {"rgb": route, "depth": route, "rgb_debug": "overlay"})
        k = Intrinsics(120, 120, 64, 48)
        camera = CameraSpec("camera", (128, 96), k, outputs=outputs)
        scene = SceneSpec(.02, cameras=[camera], objects=[
            ObjectSpec("block", asset("box.urdf"), fixed=True, pose=Pose((0, .28, 1.4)))])
        world = make_world(scene, physics=physics, render=sim_backend)
        try:
            initialize(world)
            pipeline = world.render_pipeline
            clean = host(pipeline.render(["camera"])["camera"]["rgb_debug"])[0].copy()
            start, end = (-.2, 0, 1.), (.2, 0, 1.)
            expected = [k.cx + k.fx * p[0] / p[2] for p in (start, end)]
            for primitive in ("arrow", "frame"):
                world.viz.end_frame()
                if primitive == "arrow":
                    world.viz.arrow(start, end, width=.015, color=(0, 1, 0, 1))
                else:
                    # The red axis of this frame should project to the same endpoints.
                    world.viz.frame(Pose(start), scale=end[0] - start[0])
                drawn = host(pipeline.render(["camera"])["camera"]["rgb_debug"])[0]
                # Ignore small antialiasing/shading differences. Allow pixel rounding,
                # stroke thickness and perspective on the visible surface of the arrow.
                _, xx = np.nonzero(np.max(np.abs(drawn.astype(int) - clean), axis=-1) > 20)
                assert len(xx), (route, pass_kind, primitive)
                np.testing.assert_allclose([xx.min(), xx.max()], expected, atol=4,
                                           err_msg=f"{route} {pass_kind}: {primitive}")
        finally:
            world.close()


_SEG_LABELS = {
    "entity": {0: "background", 1: "marker", 2: "other"},
    "link": {0: "background", 1: "marker/box", 2: "marker/tip", 3: "other/box"},
    "visual": {0: "background", 1: "marker/box/box_visual_1", 2: "marker/box/detail",
               3: "marker/tip/tip", 4: "other/box/box_visual_1"},
    "class": {0: "background", 1: "gripper", 2: "robot"},
}


def _segmentation_scene(variant, levels, *, singles=False):
    outputs = [f"seg_{level}" for level in levels]
    scene = projection_scene(variant, outputs)
    marker = scene.objects[0]
    ir = marker.asset.ir
    base = ir.links[0]
    box, = base.visuals
    detail = replace(box, name="detail", origin=Pose((0, .24, 0)))
    tip = replace(base, name="tip", visuals=(replace(box, name="tip"),), collisions=())
    body = replace(base, visuals=(box, detail))
    tip_joint = Joint("tip_fixed", "fixed", base.name, tip.name, Pose((.26, 0, 0)))
    marker.asset = Asset(replace(ir, links=(body, tip), joints=(tip_joint,)))
    marker.semantic = "robot"
    marker.overrides = AssetOverrides(links={"tip": LinkOverride(semantic="gripper")})
    if singles:
        scene.cameras = [*scene.cameras, *(replace(scene.cameras[0], name=level, outputs={f"seg_{level}": variant})
                                            for level in levels)]
    return scene


def _seg_levels(caps):
    return (*sorted(caps.seg_levels), *(("class",) if caps.seg_levels & {"link", "visual"} else ()))


def _check_segmentation(world, levels, *, native_singles=False):
    pipeline = world.render_pipeline
    masks = {cam: {k[4:]: host(value) for k, value in frames.items()}
             for cam, frames in pipeline.render([c.name for c in world.scene.cameras]).items()}
    k = world.scene.cameras[0].intrinsics
    # Optical-axis depths and camera-plane offsets of known faces in the same
    # off-axis projection scene used for metric depth. Extra visuals distinguish
    # visual vs link, and the tip distinguishes inherited vs overridden classes.
    centers = ((.29, -.15, 1.46), (.29, .09, 1.46), (.55, -.15, 1.46), (-.26, .33, 1.76))
    expected_ids = {"entity": (1, 1, 1, 2), "link": (1, 1, 2, 3),
                    "visual": (1, 2, 3, 4), "class": (2, 2, 1, 0)}
    for level in levels:
        image = masks["camera"][level]
        assert image.dtype == np.int32
        assert image.shape == (world.batch_size, 80, 112)
        assert pipeline.segmentation_labels("camera", level) == _SEG_LABELS[level]
        assert pipeline.output_metadata("camera", f"seg_{level}")["labels"] == _SEG_LABELS[level]
        assert set(np.unique(image)) == _SEG_LABELS[level].keys()
        assert not image[:, 0, 0].any()
        for (x, y, z), label in zip(centers, expected_ids[level], strict=True):
            u, v = round(k.fx * x / z + k.cx), round(k.fy * y / z + k.cy)
            assert (image[:, v, u] == label).all(), (level, label, u, v)
        if level in masks:
            np.testing.assert_array_equal(image, masks[level][level], err_msg=f"derived vs single {level}")
        if native_singles:
            native = host(pipeline.render([level])[level][f"seg_{level}"])
            np.testing.assert_array_equal(image, native, err_msg=f"mixed batch vs single native {level}")
    return masks["camera"]


@pytest.mark.parametrize("pairing", ["default", "split"])
def test_segmentation_native_and_derived(sim_backend, render_role, pairing, record_property):
    caps = render_role.capabilities
    if not any(caps.for_variant(v).seg_levels for v in probed_variants(caps)):
        pytest.skip("renderer declares no segmentation levels")
    render = renderer_for_pairing(sim_backend, split=pairing == "split")
    physics = physics_for_render(sim_backend, split=pairing == "split")
    claims = []
    for variant in probed_variants(caps):
        vcaps = caps.for_variant(variant)
        levels = _seg_levels(vcaps)
        if not levels:
            continue
        scene = _segmentation_scene(f"{render}.{variant}", levels, singles=True)
        world = make_world(scene, physics=physics, render=render, num_envs=2 if vcaps.batched else 1)
        try:
            initialize(world)
            before = _check_segmentation(world, levels, native_singles=True)
            initialize(world)
            after = _check_segmentation(world, levels)
            for level in levels:
                np.testing.assert_array_equal(before[level], after[level])
            for level in levels:
                data = world.render_pipeline.output_metadata("camera", f"seg_{level}")
                derived = "derived_from" in data
                if derived:
                    assert any(item["rule_id"] == "output.segmentation.derive" for item in data["fallbacks"])
                claims.append(claim(f"{render}.{variant}", f"segmentation.{level}", "exact" if derived else "native"))
                single = world.render_pipeline.output_metadata(level, f"seg_{level}")
                claims.append(claim(f"{render}.{variant}", f"segmentation.single.{level}",
                                    "exact" if "derived_from" in single else "native"))
        finally:
            world.close()
    record_property("parity", claims)


def _edges(image):
    """Mark one-pixel boundary neighborhoods (both sides of each transition)."""
    edge = np.zeros_like(image, dtype=bool)
    for axis in (-2, -1):
        pixels = np.moveaxis(image, axis, -1)
        change = pixels[..., 1:] != pixels[..., :-1]
        out = np.moveaxis(edge, axis, -1)
        out[..., 1:] |= change
        out[..., :-1] |= change
    return edge


def test_segmentation_agrees_across_renderers(pytestconfig):
    images = {}
    for backend in requested_backends(pytestconfig):
        role = get_backend(backend).render
        if role is None:
            continue
        for variant in probed_variants(role.capabilities):
            caps = role.capabilities.for_variant(variant)
            levels = _seg_levels(caps)
            if not levels:
                continue
            key = f"{backend}.{variant}"
            scene = _segmentation_scene(key, levels)
            world = make_world(scene, physics="reference", render=backend)
            try:
                initialize(world)
                images[key] = _check_segmentation(world, levels)
            finally:
                world.close()
    if len(images) < 2:
        pytest.skip("cross-renderer comparison needs at least two segmentation renderers")
    for (a, first), (b, second) in combinations(images.items(), 2):
        for level in first.keys() & second.keys():
            u, v = first[level], second[level]
            interior = ~(_edges(u) | _edges(v))
            np.testing.assert_array_equal(u[interior], v[interior], err_msg=f"{a} vs {b}: {level}")


@pytest.mark.parametrize("bad", ["bad.name", "bad/name"])
@pytest.mark.parametrize("field", ["entity", "slot", "choice", "camera", "output"])
def test_segmentation_scene_key_validation(bad, field):
    scene = projection_scene("reference.points", ("seg_link",))
    if field == "entity":
        scene.objects[0].name = bad
    elif field in {"slot", "choice"}:
        scene.slots = [ObjectSlot(bad if field == "slot" else "slot",
                                  [ObjectSpec(bad if field == "choice" else "choice", asset("box.urdf"))])]
    elif field == "camera":
        scene.cameras[0].name = bad
    else:
        scene.cameras[0].outputs = {bad: None}
    with pytest.raises(ValueError, match="Invalid .* key") as error:
        make_world(scene, physics="reference").freeze_scene()
    assert repr(bad) in str(error.value)


def test_gaussian_splats(sim_backend, render_role, tmp_path, record_property):
    """A non-symmetric local cloud under a known rigid transform, not merely a nonempty RGB image."""
    from unienv_sim.scene import Lighting

    caps = render_role.capabilities
    variants = [name for name in probed_variants(caps) if caps.for_variant(name).splat_outputs != frozenset()]
    if not variants:
        pytest.skip("Gaussian splats not claimed")
    if sim_backend == "isaaclab-newton" and find_spec("open3d") is None:
        pytest.skip("Gaussian PLY unavailable: install unienv-sim-isaaclab[splats] for Open3D")
    path = tmp_path / "asymmetric.ply"
    columns = ["x", "y", "z", "nx", "ny", "nz", "f_dc_0", "f_dc_1", "f_dc_2", "opacity",
               "scale_0", "scale_1", "scale_2", "rot_0", "rot_1", "rot_2", "rot_3"]
    points = np.array([[.30, .04, .0], [-.10, -.26, .12], [-.17, .26, -.16]])
    vertices = np.c_[points, np.zeros((3, 3)), np.eye(3) * 3.54 - 1.77, np.full(3, 8.),
                     np.tile([-2.7, -2.4, -3.5, 1., 0., 0., 0.], (3, 1))].astype("<f4")
    write_gaussian_ply(path, columns, vertices)
    # Apply a quarter-turn about Z and a translation that is not on the optical axis.
    pose = Pose((.10, -.12, 2.5), (np.sqrt(.5), 0., 0., np.sqrt(.5)))
    x, y, z = points.T
    expected = np.c_[96 + 120 * (.10 - y)/(2.5 + z), 72 + 120 * (-.12 + x)/(2.5 + z)]
    evidence = []
    for variant in variants:
        variant_caps = caps.for_variant(variant)
        n = 2 if variant_caps.batched else 1
        cam = CameraSpec("front", (192, 144), Intrinsics(120., 120., 96., 72.),
                         outputs={"rgb": f"{sim_backend}.{variant}"})
        scene = SceneSpec(.02, cameras=[cam], splats=[SplatSpec("cloud", str(path), pose)],
                          lighting=Lighting(lights=(), dome=None))
        physics = physics_for_render(sim_backend)
        world = make_world(scene, physics=physics, render=sim_backend, num_envs=n)
        try:
            initialize(world)
            assert "cloud" not in world.state()
            assert world.render_pipeline.output_metadata("front", "rgb")["includes_splats"]
            for row in range(n):
                mask = np.arange(n) == row
                rgb = host(world.render_pipeline.render(["front"], mask)["front"]["rgb"])
                assert rgb.shape == (1, 144, 192, 3) and rgb.dtype == np.uint8
                pixel = rgb[0].astype(np.float32)
                for c, uv in enumerate(expected):
                    dominance = pixel[..., c] - pixel[..., [(c + 1) % 3, (c + 2) % 3]].max(axis=-1)
                    peak = dominance.max()
                    assert peak > 20, (variant, row, c, peak)
                    rows, cols = np.nonzero(dominance > peak * .6)
                    np.testing.assert_allclose([cols.mean(), rows.mean()], uv, atol=2.)
            evidence.append(claim(f"{sim_backend}.{variant}", "splats.rgb", "native"))
        finally:
            world.close()
    record_property("parity", evidence)

def test_position_map_reprojects_depth(sim_backend, render_role, graphics_path):
    if graphics_path is None:
        pytest.skip("backend has no drawing paths")
    variant, api, device, forced = graphics_path
    caps = render_role.capabilities.for_variant(variant)
    if "depth" not in caps.outputs:
        pytest.skip("position requires a depth renderer")
    settings = {"graphics": api, "device": device} if api is not None else {}
    renderer = renderer_for_pairing(sim_backend)
    scene = projection_scene(f"{renderer}.{variant}", ("depth", "position"))
    try:
        world = make_world(scene, physics=physics_for_render(sim_backend), render=renderer,
                           num_envs=2 if caps.batched else 1, render_options={renderer: settings})
        try:
            initialize(world)
            mask = np.arange(world.batch_size) == world.batch_size - 1
            frames = {k: host(v).copy() for k, v in world.render_pipeline.render(["camera"], mask)["camera"].items()}
        finally:
            world.close()
    except GraphicsUnavailable as exc:
        if not forced:
            pytest.skip(str(exc))
        raise
    except RemoteError as exc:
        if not forced and exc.type == GraphicsUnavailable.__name__:
            pytest.skip(exc.message)
        raise
    depth = frames["depth"][0]
    position = frames["position"]
    cam = scene.cameras[0]
    w, h = cam.resolution
    assert position.shape == (1, h, w, 3) and position.dtype == np.float32
    hit = np.isfinite(depth) & (depth >= cam.near) & (depth < cam.far)
    assert hit.any() and np.isnan(position[0, ~hit]).all()
    xw, yw, zw = (position[0, hit] - np.array(cam.pose.position)).T
    # Invert the authored +90 degree Z rotation, independently of the implementation.
    np.testing.assert_allclose(zw, depth[hit], atol=2e-6, rtol=0)
    v, u = hit.nonzero()
    k = cam.intrinsics
    np.testing.assert_allclose(k.fx * yw / zw + k.cx, u, atol=2e-5, rtol=0)
    np.testing.assert_allclose(-k.fy * xw / zw + k.cy, v, atol=2e-5, rtol=0)
    # The front of the marker is 0.09 m nearer than its centre at world z=1.8.
    u, v = round(k.fx * .29 / 1.46 + k.cx), round(-k.fy * .15 / 1.46 + k.cy)
    np.testing.assert_allclose(position[0, v, u, 2], 1.71, atol=5e-4, rtol=0)


def test_mounted_camera_position_only_tracks_physics(sim_backend, create_world):
    """A physical camera mount, row-local motion, and no published depth plane."""
    if sim_backend != "mujoco":
        pytest.skip("uses the MuJoCo GL path and its rigid fixture")
    from unienv_sim import make_env
    from unienv_sim.nodes import CameraNode

    box = asset("box.urdf")
    camera = CameraSpec("cam", (64, 48), Intrinsics(80, 73, 32, 24),
                        mount=("head", "box"), pose=Pose((0, 0, .15)), outputs={"position": None})
    scene = SceneSpec(.02, cameras=[camera], objects=[ObjectSpec("head", box, fixed=True),
                    ObjectSpec("target", box, pose=Pose((0, 0, 1.2)), fixed=True)])
    world = create_world(scene, num_envs=2)
    node = CameraNode(world, "image", "cam")
    env = make_env(world, [node])
    try:
        env.reset()
        first = host(node.get_observation()["position"]).copy()
        np.testing.assert_allclose(first[:, 24, 32], [[0., 0., 1.11]] * 2, atol=5e-4, rtol=0)
        mask = np.array([False, True])
        world.write_state({"head": {"root_pose": np.array([[.025, 0., .2, 1., 0., 0., 0.]])}}, mask)
        node.after_reset(mask=mask)
        packet = node.get_observation()
        assert set(packet) == {"position"}
        after = host(packet["position"])
        np.testing.assert_array_equal(after[0], first[0])
        np.testing.assert_allclose(after[1, 24, 32], [.025, 0., 1.11], atol=5e-4, rtol=0)
    finally:
        env.close()


def test_optix_sibling_parity(sim_backend, render_role):
    """Compare the same camera, including a non-contiguous row selection."""
    caps = render_role.capabilities
    if "optix" not in probed_variants(caps):
        pytest.skip("requires an OptiX runtime")
    sibling = "raytrace" if sim_backend == "mjwarp" else "warp"
    mask = np.array([True, False, False, True, True, False])
    pairs = []
    for variant in (sibling, "optix"):
        route = f"{sim_backend}.{variant}"
        scene = projection_scene(route, ("rgb", "depth", "seg_visual"))
        # Keep silhouettes off pixel centres. In the unshifted projection fixture
        # the left edge of the second box is exactly at u=19.5, a traversal tie.
        camera, = scene.cameras
        scene.cameras = [replace(camera, intrinsics=replace(camera.intrinsics, cx=42.2, cy=34.1))]
        world = make_world(scene, physics=sim_backend, render=sim_backend, num_envs=len(mask))
        try:
            initialize(world, seed=42)
            poses = np.array([[.18, y, 1.8, *scene.objects[0].pose.quat] for y in (.1, .2, .3)])
            world.write_state({"marker": {"root_pose": poses}}, mask)
            pipeline = world.render_pipeline
            assert pipeline.output_metadata("camera", "rgb")["renderer"] == route
            frames = pipeline.render(["camera"], mask)["camera"]
            pairs.append({key: host(value).copy() for key, value in frames.items()})
        finally:
            world.close()
    first, second = pairs
    assert first["seg_visual"].shape == (3, 80, 112)
    assert len(np.unique(first["seg_visual"])) == 3
    np.testing.assert_array_equal(first["seg_visual"], second["seg_visual"])
    np.testing.assert_allclose(first["depth"], second["depth"], atol=.001, rtol=0)
    np.testing.assert_allclose(first["rgb"], second["rgb"], atol=2, rtol=0)


@pytest.mark.parametrize('n', [1, 3])
def test_native_slot_render_switch(sim_backend, tmp_path, n):
    if sim_backend != 'mjwarp':
        pytest.skip('MJWarp per-world raytrace materials')
    choices = []
    for i, color in enumerate(('1 0 0', '0 1 0')):
        path = tmp_path / f'color{i}.xml'
        path.write_text(f'''<mujoco><asset><material name="paint" rgba="{color} 1"/></asset>
            <worldbody><body name="link{i}"><geom name="geom{i}" material="paint"
            type="box" size=".2 .2 {0.1 + .1 * i}"/></body></worldbody></mujoco>''')
        choices.append(ObjectSpec(f'color{i}', Asset.load(path)))
    slot = ObjectSlot('item', choices, mode='native', allow_empty=True, pose=Pose((0., 0., 1.)))
    camera = CameraSpec('cam', (32, 32), Intrinsics(32, 32, 16, 16), near=.05, far=3,
                        outputs={k: 'mjwarp.raytrace' for k in ('rgb', 'depth', 'seg_link')})
    scene = SceneSpec(.02, cameras=[camera], slots=[slot])
    w = initialize(make_world(scene, physics=sim_backend, render=sim_backend, num_envs=n))
    try:
        labels = {}
        for ids in ([0, 1, -1], [1, -1, 0], [-1, 0, 1]):
            w.write_state({'item': {'choice': ids[:n]}})
            images = w.render_pipeline.render(['cam'])['cam']
            mask = np.arange(n) == n - 1
            selected = w.render_pipeline.render(['cam'], mask)['cam']
            for key in ('rgb', 'depth', 'seg_link'):
                np.testing.assert_array_equal(host(selected[key]), host(images[key])[mask])
            for row, i in enumerate(ids[:n]):
                label = int(host(images['seg_link'])[row, 16, 16])
                if i == -1:
                    assert label == 0
                    continue
                assert label > 0 and labels.setdefault(i, label) == label
                rgb = host(images['rgb'])[row, 16, 16]
                assert rgb[i] > rgb[1-i]
                assert host(images['depth'])[row, 16, 16] == pytest.approx(.9 - .1*i, abs=1e-5)
        assert labels[0] != labels[1]
    finally:
        w.close()


def test_park_slot_camera_centre(sim_backend, physics, render_role, graphics_path):
    """Inactive choices must not degrade projection in *any* clone."""
    if 'park' not in physics.capabilities.slot_modes or graphics_path is None:
        pytest.skip('requires park slots and a camera')
    variant, api, device, forced = graphics_path
    caps = render_role.capabilities.for_variant(variant)
    if not caps.batched or not {'depth', 'seg_link'} <= caps.outputs:
        pytest.skip('requires batched depth and link IDs')
    route = f'{sim_backend}.{variant}'
    settings = {'graphics': api, 'device': device} if api else {}
    box = asset('box.urdf')
    # 1 mm per pixel at the front face; every edge falls between pixels.
    xyz = (.017, .023, 1.513)
    slot = ObjectSlot('item', [ObjectSpec(name, box) for name in ('a', 'b')],
                      pose=Pose(xyz), mode='park', p=[1, 0])
    camera = CameraSpec('cam', (128, 192), Intrinsics(1423., 1423., 63.5, 95.5),
                        outputs={'depth': route, 'seg_link': route})
    try:
        w = make_world(SceneSpec(.02, cameras=[camera], slots=[slot]), num_envs=4,
                       physics=sim_backend, render=sim_backend, render_options={sim_backend: settings})
        try:
            initialize(w)
            for choice in (None, 1, 0):
                if choice is not None:
                    w.write_state({'item': {'choice': [choice, choice]}}, mask=[True, False, False, True])
                pose = host(w.state()['item']['root_pose'])
                np.testing.assert_allclose(pose[:, :3], [xyz] * 4, atol=1e-6)
                images = w.render_pipeline.render(['cam'])['cam']
                for depth, labels in zip(host(images['depth']), host(images['seg_link']), strict=True):
                    y, x = np.nonzero(labels > 0)
                    np.testing.assert_allclose([x.mean(), y.mean()], [80.5, 118.5], atol=.1)
                    np.testing.assert_allclose(np.median(depth[y, x]), 1.423, atol=1e-4)
        finally:
            w.close()
    except GraphicsUnavailable as exc:
        if not forced:
            pytest.skip(str(exc))
        raise
