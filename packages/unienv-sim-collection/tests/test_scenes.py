"""S1 acceptance: pose bounds, legacy ZED calibration, and the built tabletop image."""

from contextlib import closing
from math import cos, radians, sin, tan
from pathlib import Path

import numpy as np
import pytest
from unienv_sim import (
    Asset,
    CameraSpec,
    Intrinsics,
    ObjectSpec,
    Pose,
    SceneSpec,
    make_env,
    make_world,
)
from unienv_sim.assets.ir import (
    AssetIR,
    Box,
    CollisionGeom,
    Link,
    PBRMaterial,
    VisualGeom,
)
from unienv_sim.conformance.scenes import host, initialize
from unienv_sim.plugins import backends
from unienv_sim.scene import SceneSampler
from unienv_sim.scene.intrinsics import resolve_intrinsics_presets
from unienv_sim_collection.scenes import (
    Region,
    TableRecipe,
    TabletopRecipe,
    hdri_lighting,
    table,
    zed_camera,
)


def test_region_samples_within_inset():
    heading = 0.6
    region = Region(Pose((1, -2, 0.7), (cos(heading / 2), 0, 0, sin(heading / 2))), (1.2, 0.8), 0.05)
    safe = region.inset(0.1)
    dist = safe.pose_dist(z=0.02)
    camera = CameraSpec("cam", (8, 8), Intrinsics(2, 2, 4, 4), pose=dist)
    scene = SceneSpec(0.02, cameras=[camera])
    scene = SceneSpec.from_dict(scene.to_dict())
    assert scene.cameras[0].pose == dist
    n = 4096
    draws = SceneSampler(scene, n, seed=92).sample("reset").values["cam"]["pose"]
    np.testing.assert_array_equal(draws, SceneSampler(scene, n, seed=92).sample("reset").values["cam"]["pose"])
    dx, dy = (draws[:, :2] - [1, -2]).T
    local = (cos(heading) * dx + sin(heading) * dy, -sin(heading) * dx + cos(heading) * dy)
    for axis, half in zip(local, (0.5, 0.3)):
        assert np.max(np.abs(axis)) <= half
        assert axis.min() < -0.99 * half and axis.max() > 0.99 * half
    np.testing.assert_allclose(draws[:, 2], 0.77)
    np.testing.assert_allclose(np.linalg.norm(draws[:, 3:], axis=-1), 1.0)
    fixed = region.pose_dist(yaw=0).sample(np.random.default_rng(92), 3)
    np.testing.assert_allclose(fixed[:, 3:], np.broadcast_to(region.pose.quat, (3, 4)))


def test_zed_intrinsics_equal_legacy():
    # From unienv_genesis_collection/sensors/cameras/zed.py and CameraSensorNode's
    # legacy vertical-FOV conversion: no crop, scale or half-pixel correction.
    modes = (("HD2K", 2208, 1242), ("HD1080", 1920, 1080), ("HD720", 1280, 720), ("WVGA", 672, 376))
    expected = {"zed_mini": (20, (46, 40, 52, 54)), "zed2i_wide": (20, (61, 54, 68, 71)),
                "zed2i_narrow": (35, (36, 31, 41, 43))}
    with closing(make_world(SceneSpec(0.02), physics="reference")) as world:
        cameras = []
        for model, (far, fovs) in expected.items():
            for (mode, w, h), fov in zip(modes, fovs):
                spec = zed_camera(world, f"{model}_{mode}", model, resolution=mode)
                cameras.append(spec)
                assert (spec.resolution, spec.near, spec.far) == ((w, h), 0.01, far)
                resolved = resolve_intrinsics_presets(SceneSpec(0.02, cameras=[spec])).cameras[0]
                k = h / (2 * tan(radians(fov) / 2))
                assert resolved.intrinsics == Intrinsics(k, k, w / 2, h / 2)
        assert len(cameras) == 12


def _hdr_fixture(path):
    # Valid uncompressed RGBE lat-long texture. A bright overhead patch and
    # contrasting lower hemisphere exercise both the sky and the illumination.
    pixels = bytes([144, 176, 208, 127] * 2 + [212, 181, 150, 129] * 2 + [75, 91, 122, 126] * 4)
    path.write_bytes(b"#?RADIANCE\nFORMAT=32-bit_rle_rgbe\n\n-Y 2 +X 4\n" + pixels)
    return path


_ROUTES = {"mujoco": "mujoco.filament", "mjwarp": "mjwarp.raytrace", "mjx": "mujoco.filament",
           "genesis": "genesis.raster", "isaaclab": "isaaclab.rtx", "isaaclab-newton": "isaaclab-newton.warp",
           "ovphysx": "ovphysx.ovrtx"}


@pytest.mark.b7
def test_table_builds_and_renders(collection_backend, pytestconfig, tmp_path, record_property):
    if collection_backend == "ovphysx" and collection_backend not in backends():
        pytest.skip("OvPhysX route not merged")
    hdr = pytestconfig.getoption("--scene-hdri") or _hdr_fixture(tmp_path / "room.hdr")
    # The same small free object on all backends makes this a manipulation scene
    # and gives MJX a DoF (MJX JAX cannot step a static-only model).
    block = Box((0.08, 0.08, 0.08))
    mat = PBRMaterial(base_color=(0.08, 0.25, 0.68, 1.0))
    link = Link("base", visuals=(VisualGeom("block", block, material=mat),),
                collisions=(CollisionGeom("block", block),))
    prop = ObjectSpec("block", Asset(AssetIR("block", "base", (link,))), pose=Pose((-0.2, 0, 0.80)))
    recipe = TabletopRecipe(objects=[prop], lighting=hdri_lighting([hdr], intensity=350.0, rotation=0.0))
    route = pytestconfig.getoption("--scene-renderer") or _ROUTES[collection_backend]
    # Nyx currently supplies RGB only; draw depth and IDs with the backend's raster route.
    aux = "genesis.raster" if route == "genesis.nyx" else route
    outputs = {"rgb": route, "depth": aux, "seg_entity": aux}
    world = make_world(SceneSpec(0.02), physics=collection_backend, seed=51)
    with closing(world):
        handles = recipe.build(world, resolution="WVGA", outputs=outputs)
        initialize(world)
        world.step()
        camera, = handles.cameras
        pipeline = world.render_pipeline
        data = pipeline.render([camera])[camera]
        rgb, depth, ids = (host(data[k])[0] for k in outputs)
        labels = {v: k for k, v in pipeline.segmentation_labels(camera, "entity").items()}
        table_pixels = ids == labels[handles.table.entity]
        floor_pixels = ids == labels[handles.floor]
        assert rgb.shape == (376, 672, 3)
        assert floor_pixels.sum() > 100 and table_pixels.sum() > 100
        assert np.isfinite(depth[table_pixels]).all() and (depth[table_pixels] > 0).all()
        assert np.median(depth[table_pixels]) < np.median(depth[floor_pixels])
        assert rgb[table_pixels].max() > 0
        assert (ids == labels["block"]).sum() > 20
        # Both front legs must be visible in RGB, not just in the auxiliary
        # depth/label pass. Compare the fixture's projected leg bands to the
        # adjoining floor at the same image heights.
        luma = rgb.mean(axis=-1)
        for leg, floor in ((slice(244, 267), slice(268, 278)), (slice(405, 428), slice(394, 404))):
            visible = table_pixels[245:280, leg]
            assert visible.sum() > 100
            assert luma[245:280, floor].mean() - luma[245:280, leg][visible].mean() > 8
        record_property("table_pixels", int(table_pixels.sum()))
        record_property("floor_pixels", int(floor_pixels.sum()))
        path = pytestconfig.getoption("--scene-frames")
        if path:
            from PIL import Image

            out = Path(path)
            out.mkdir(parents=True, exist_ok=True)
            stem = out / f"{collection_backend}--{route}"
            Image.fromarray(rgb).save(out / f"{stem.name}-rgb.png")
            depth_image = np.zeros(depth.shape, dtype=np.uint8)
            foreground = ids != 0
            depth_image[foreground] = np.clip((8.0 - depth[foreground]) * (255 / 8), 0, 255).astype(np.uint8)
            Image.fromarray(depth_image).save(out / f"{stem.name}-depth.png")
            np.savez_compressed(out / f"{stem.name}.npz", rgb=rgb, depth=depth, ids=ids)
        record_property("lighting", pipeline.output_metadata(camera, "rgb").get("lighting"))


def test_l0_table_and_scaled_primitive_replay(tmp_path):
    pytest.importorskip("unienv_data.replay_buffer")
    pytest.importorskip("h5py")
    pytest.importorskip("mujoco")
    from unienv_sim.nodes import RecordingNode
    from unienv_sim.recording import Episode, EpisodeRenderer

    shape = Box((0.1, 0.1, 0.1))
    link = Link("base", visuals=(VisualGeom("cube", shape),), collisions=(CollisionGeom("cube", shape),))
    cube = ObjectSpec("cube", Asset(AssetIR("cube", "base", (link,))), pose=Pose((0, 0, 0.85)), scale=1.5)
    camera = CameraSpec("above", (64, 48), Intrinsics(48, 48, 32, 24),
                        Pose((0, 0, 2), (0, 1, 0, 0)), outputs={})
    world = make_world(SceneSpec(0.02, objects=[cube], cameras=[camera]), physics="mujoco")
    table(world, "table", TableRecipe())
    record = RecordingNode(world, directory=tmp_path, level="L0")
    with make_env(world, [record], render_mode=None) as env:
        env.reset()
        env.step(None)
    with Episode(record.episodes[0]) as episode:
        assert all(obj.asset.ir.links[0].inertial is None for obj in episode.scene().objects)
        for route in ("mujoco.filament", "mujoco.gl"):
            with EpisodeRenderer(episode, route, outputs={"above": {"depth": None}}) as renderer:
                depth = host(renderer.seek(0)["above"]["depth"])[0]
                assert depth[24, 32] < depth[24, 44] == pytest.approx(1.25, abs=0.01)
                for name in ("table", "cube"):
                    assert renderer.world.asset_ir(name).links[0].inertial.source == "computed"
                np.testing.assert_allclose(renderer.world.asset_ir("cube").links[0].visuals[0].geometry.size,
                                           [0.15] * 3)
