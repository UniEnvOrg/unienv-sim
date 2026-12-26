"""Split tiled cameras must retain cloned visuals on nonsequential seeks."""
from types import SimpleNamespace

import numpy as np
import pytest


def _table_episode(*, wide=False):
    from unienv_sim import Asset, CameraSpec, Intrinsics, ObjectSpec, Pose, SceneSpec
    from unienv_sim.assets.ir import AssetIR, Box, Link, VisualGeom

    camera = CameraSpec("cam", (192, 192), Intrinsics(320, 320, 95.5, 95.5),
                        pose=Pose((0., 0., 1.15), (0., 1., 0., 0.)), outputs={})
    top = VisualGeom("top", Box((1.2, .8, .04)), origin=Pose((0., 0., .73)))
    asset = Asset(AssetIR("table", "base", (Link("base", visuals=(top,)),)))
    objects = [ObjectSpec("table", asset, fixed=True)]
    if wide:
        # Neighbours are 4 m apart. A 12 m field of view includes all four
        # tabletops, and a room-sized floor expands every partition's bounds.
        camera = CameraSpec("cam", (192, 192), Intrinsics(96, 96, 95.5, 95.5),
                            pose=Pose((0., 0., 6.75), (0., 1., 0., 0.)), outputs={})
        ground = VisualGeom("ground", Box((14., 14., .01)))
        floor = Asset(AssetIR("floor", "base", (Link("base", visuals=(ground,)),)))
        objects.append(ObjectSpec("floor", floor, fixed=True))
    scene = SceneSpec(.01, objects=objects, cameras=[camera])
    pose = np.array([0., 0., 0., 1., 0., 0., 0.], dtype=np.float32)
    packet = {"physics": {obj.name: {"root_pose": pose, "body_pose": pose[None]} for obj in objects}}
    metadata = {"seed": {"world": 0}, "slot_modes": {}, "sampled_scene": {},
                "assets": {"physics": {}}, "backends": {"physics": "mjwarp"}}
    return SimpleNamespace(scene=lambda: scene, metadata=metadata, initial=packet)


@pytest.mark.ovrtx
@pytest.mark.gpu
@pytest.mark.parametrize("count", [2, 4])
def test_tiled_fixed_table(isaac_backend, count):
    from unienv_sim.conformance.scenes import host
    from unienv_sim.recording import EpisodeRenderer

    ovrtx = pytest.importorskip("ovrtx")
    source = _table_episode()
    outputs = {"cam": dict.fromkeys(("rgb", "seg_link", "depth"))}
    with EpisodeRenderer(source, isaac_backend + ".ovrtx", batch=[source]*count, outputs=outputs, local=True,
                         frame_packet=lambda row, index: row.initial) as replay:
        pipe = replay.world.render_pipeline
        world = pipe.renderer_for_route((isaac_backend, "ovrtx"))
        renderer = world._cameras.passes["ovrtx"].ovrtx_renderer
        # Check the detached stage, not Lab's USD stage (which always has the copies).
        meshes = list(renderer.query_prims(require_all=[(ovrtx.FilterKind.PRIM_TYPE, "Mesh")]))
        for row in range(count):
            assert sum(path.startswith(f"/World/envs/env_{row}/") for path in meshes) == 1
        ids = {v: k for k, v in pipe.segmentation_labels("cam", "link").items()}
        for i in (None, 2, 1, None):
            frame = replay.seek(i)["cam"]
            np.testing.assert_array_equal(host(frame["seg_link"])[:, 96, 96], ids["table/base"])
            np.testing.assert_allclose(host(frame["depth"])[:, 96, 96], .4, atol=.001)
            assert np.all(host(frame["rgb"])[:, 96, 96].mean(axis=1) > 0)


@pytest.mark.ovrtx
@pytest.mark.gpu
def test_tiled_room_isolation(isaac_backend):
    from unienv_sim.conformance.scenes import host
    from unienv_sim.recording import EpisodeRenderer

    pytest.importorskip("ovrtx")
    source = _table_episode(wide=True)
    outputs = {"cam": dict.fromkeys(("rgb", "seg_link", "depth"))}

    def render(count):
        with EpisodeRenderer(source, isaac_backend + ".ovrtx", batch=[source]*count, outputs=outputs, local=True,
                             frame_packet=lambda row, index: row.initial) as replay:
            seg = host(replay.seek(None)["cam"]["seg_link"]).copy()
            labels = replay.world.render_pipeline.segmentation_labels("cam", "link")
            assert labels[seg[0, 96, 96]] == "table/base"
            assert labels[seg[0, 0, 0]] == "floor/base"
            return seg

    single = render(1)[0]
    for tile in render(4):
        np.testing.assert_array_equal(tile, single)


@pytest.mark.ovrtx
@pytest.mark.gpu
def test_tiled_world_space_mesh_partitions(isaac_backend):
    """A neighbouring clone's active stain and two-sided cloth project onto sky."""
    from unienv_sim import CameraSpec, ClothGrid, DeformableSpec, Intrinsics, Pose, SceneSpec
    from unienv_sim.assets import rest_geometry
    from unienv_sim.assets.deformables import prepare_deformable_asset
    from unienv_sim.conformance.scenes import host
    from unienv_sim.recording import EpisodeRenderer
    from unienv_sim.scene.spec import StainSpec

    pytest.importorskip("ovrtx")
    # At 48 pixels/m the local meshes project to x=32, their neighbours to x=224.
    camera = CameraSpec("cam", (256, 128), Intrinsics(144, 144, 128, 64),
                        pose=Pose((2., 0., 3.), (0., 1., 0., 0.)), outputs={})
    stain = StainSpec("mark", Pose((0., -.5, 0.)), "water_spill", (.35, .35), 5, (1., 1., 1.))
    cloth = DeformableSpec("sheet", "cloth", ClothGrid((.35, .35), (3, 3)), pose=Pose((0., .5, 0.)))
    vertices = rest_geometry(prepare_deformable_asset(cloth).ir, "cloth").vertices + np.float32([0., .5, 0.])
    scene = SceneSpec(.01, cameras=[camera], stains=[stain], deformables=[cloth])
    metadata = {"seed": {"world": 0}, "slot_modes": {}, "sampled_scene": {},
                "assets": {"physics": {}}, "backends": {"physics": "mjwarp"}}
    source = SimpleNamespace(scene=lambda: scene, metadata=metadata,
                             initial={"physics": {"sheet": {"vertex_pos": vertices}}})
    outputs = {"cam": dict.fromkeys(("rgb", "seg_link", "depth"))}

    def render(count):
        with EpisodeRenderer(source, isaac_backend + ".ovrtx", batch=[source]*count, outputs=outputs, local=True,
                             frame_packet=lambda row, index: row.initial) as replay:
            pipe = replay.world.render_pipeline
            mask = np.zeros((count, *stain.shape), dtype=np.uint8)
            mask[1:] = 255
            pipe.write_render_state({"mark": {"mask": mask}})
            frame = {k: host(v).copy() for k, v in replay.seek(None)["cam"].items()}
            ids = {v: k for k, v in pipe.segmentation_labels("cam", "link").items()}
            assert np.all(frame["seg_link"][:, 40, 32] == ids["sheet/surface"])
            if count > 1:
                assert np.any(frame["seg_link"][1, :, :128] == ids["mark/surface"])
                world = pipe.renderer_for_route((isaac_backend, "ovrtx"))
                renderer = world._cameras.passes["ovrtx"].ovrtx_renderer
                paths = world._mirror.stains["mark"].paths + world._mirror.cloths["sheet"].paths
                roots = [f"/World/envs/env_{row}" for row in range(count)]
                attr = "primvars:omni:scenePartition"
                tokens = np.from_dlpack(renderer.read_attribute(attr, roots + paths)).copy()
                assert tokens[:2].all() and tokens[0] != tokens[1]
                # One stain and two cloth faces per env, on OVRTX's detached stage.
                np.testing.assert_array_equal(tokens[2:], tokens[[0, 1, 0, 0, 1, 1]])
            return {key: value[0] for key, value in frame.items()}

    serial, tiled = render(1), render(2)
    np.testing.assert_array_equal(tiled["seg_link"], serial["seg_link"])
    assert np.isinf(tiled["depth"][:, 128:]).all()
    np.testing.assert_allclose(tiled["depth"], serial["depth"], atol=1e-5)
    # Check RGB over both projected meshes, away from the outer tile seam.
    patch = np.s_[24:104, 192:248]
    np.testing.assert_allclose(tiled["rgb"][patch], serial["rgb"][patch], atol=2)


@pytest.mark.ovrtx
@pytest.mark.gpu
def test_hidden_from_camera_tiled_replay(isaac_backend):
    """Only primary RGB hits disappear; a room-sized floor still labels every tile."""
    from unienv_sim.conformance.scenes import host
    from unienv_sim.recording import EpisodeRenderer

    pytest.importorskip("ovrtx")
    outputs = {"cam": dict.fromkeys(("rgb", "seg_link", "depth"))}

    def render(count, visibility):
        source = _table_episode(wide=True)
        source.scene().objects[1].render_visibility = visibility
        with EpisodeRenderer(source, isaac_backend + ".ovrtx", batch=[source]*count, outputs=outputs, local=True,
                             frame_packet=lambda row, index: row.initial) as replay:
            frame = replay.seek(None)["cam"]
            labels = replay.world.render_pipeline.segmentation_labels("cam", "link")
            assert labels[host(frame["seg_link"])[0, 0, 0]] == "floor/base"
            return [host(frame[k]).copy() for k in outputs["cam"]]

    visible, seg, depth = render(4, "normal")
    hidden, labels, z = render(4, "hidden_from_camera")
    np.testing.assert_array_equal(labels, seg)
    np.testing.assert_array_equal(z, depth)
    rgb1, labels1, z1 = render(1, "hidden_from_camera")
    for i in range(4):
        # A large patch of floor changes, while foreground and tile isolation remain intact.
        assert np.abs(hidden[i, :40].astype(float) - visible[i, :40]).mean() > 10
        assert np.abs(hidden[i].astype(float) - rgb1[0]).mean() < 3
        np.testing.assert_array_equal(labels[i], labels1[0])
        np.testing.assert_allclose(z[i], z1[0], atol=1e-4)


@pytest.mark.ovrtx
@pytest.mark.gpu
def test_hidden_from_camera_fused(isaac_backend, isaac_world):
    from unienv_sim import Asset, CameraSpec, Intrinsics, ObjectSpec, Pose, SceneSpec
    from unienv_sim.assets.ir import AssetIR, Box, Inertial, Link, VisualGeom
    from unienv_sim.conformance.scenes import host, initialize

    pytest.importorskip("ovrtx")
    camera = CameraSpec("cam", (192, 96), Intrinsics(96, 96, 96, 48),
                        outputs=dict.fromkeys(("rgb", "depth", "seg_link"), isaac_backend + ".ovrtx"))
    body = Link("base", Inertial(.1, inertia=(.001, .001, .001, 0., 0., 0.)),
                visuals=(VisualGeom("card", Box((.5, .5, .01))),))
    asset = Asset(AssetIR("card", "base", (body,)))
    cards = [ObjectSpec("left", asset, pose=Pose((-.5, 0., 1.)), fixed=True, render_visibility="hidden_from_camera"),
             ObjectSpec("right", asset, pose=Pose((.5, 0., 1.)), fixed=True)]
    world = isaac_world(SceneSpec(.01, cameras=[camera], objects=cards), physics=isaac_backend, render=isaac_backend)
    initialize(world)
    frame = world.render_pipeline.render(["cam"])["cam"]
    rgb = host(frame["rgb"])[0, 48].astype(float)
    assert np.abs(rgb[48] - rgb[96]).max() < 3  # background in RGB alone
    assert np.abs(rgb[144] - rgb[96]).max() > 10
    assert np.isfinite(host(frame["depth"])[0, 48, [48, 144]]).all()
    labels = world.render_pipeline.segmentation_labels("cam", "link")
    assert [labels[i] for i in host(frame["seg_link"])[0, 48, [48, 144]]] == ["left/base", "right/base"]


@pytest.mark.ovrtx
@pytest.mark.gpu
@pytest.mark.parametrize("kind", ["rect", "point", "spot", "disk", "distant"])
def test_tiled_analytic_lights(isaac_backend, kind):
    """A single lit row must not illuminate its neighbours, including after a masked edit."""
    from unienv_sim import CameraSpec, DiskLight, DistantLight, Intrinsics, Lighting, PointLight, Pose, RectLight, SpotLight
    from unienv_sim.conformance.scenes import host
    from unienv_sim.recording import EpisodeRenderer
    # Deliberately overlap the 14 m floors and put the light off-axis.
    # A shared light, or a missing clone offset, fails this.
    source = _table_episode(wide=True)
    scene = source.scene()
    scene.cameras = [CameraSpec("cam", (192, 192), Intrinsics(192, 192, 95.5, 95.5),
                                pose=Pose((0., 0., 2.), (0., 1., 0., 0.)), outputs={})]
    lamp = {"rect": RectLight("key", size=(.15, .15)), "point": PointLight("key", radius=.025),
            "spot": SpotLight("key", radius=.025, cone_angle=70.), "disk": DiskLight("key", radius=.1),
            "distant": DistantLight("key")}[kind]
    lamp.pose = Pose((-.9, 0., 1.5), (np.cos(.25), 0., -np.sin(.25), 0.))
    scene.lighting = Lighting(lights=[lamp], dome=None, exposure_ev100=8.)
    key = "illuminance" if kind == "distant" else "power"
    value = {"distant": 800., "point": 6500.}.get(kind, 2400.)
    rows = []
    for color in np.vstack((np.eye(3), np.ones(3))):
        lights = {"key": {"color": color.tolist(), key: value}}
        meta = dict(source.metadata, sampled_scene={"_lighting": {"options": {"0": {"lights": lights}}}})
        rows.append(SimpleNamespace(scene=source.scene, initial=source.initial, metadata=meta))
    with EpisodeRenderer(rows[0], isaac_backend + ".ovrtx", batch=rows, outputs={"cam": {"rgb": None}},
                         local=True, frame_packet=lambda row, index: row.initial) as replay:
        pipe = replay.world.render_pipeline
        rgb = host(replay.seek(None)["cam"]["rgb"])
        means = rgb.mean(axis=(1, 2))
        assert np.all(means[:3].diagonal() > 20)
        off_channel = rgb[:3].max(axis=(1, 2))[~np.eye(3, dtype=bool)]
        assert off_channel.max() <= 1
        assert np.all(means[3] > 20)
        # Each lit channel should match its counterpart on the white row.
        np.testing.assert_allclose(means[:3].diagonal(), means[3], atol=2.)
        pipe.set_light("key", mask=[True, True, True, False], **{key: 0.})
        only_last = host(replay.seek(None)["cam"]["rgb"])
        assert not np.any(only_last[:3])
        assert only_last[3].mean() > 20


@pytest.mark.ovrtx
@pytest.mark.gpu
@pytest.mark.parametrize("backdrop", [False, True])
def test_tiled_table_fused(isaac_backend, isaac_world, backdrop):
    """The detached clone plan must retain both fixed and simulated geometry."""
    from unienv_sim import Asset, CameraSpec, DistantLight, Intrinsics, Lighting, ObjectSpec, Pose, SceneSpec
    from unienv_sim.assets.ir import AssetIR, Box, Inertial, Link, VisualGeom
    from unienv_sim.conformance.scenes import asset, host, initialize

    def fixed(name, size, z):
        body = Link("base", Inertial(.1, inertia=(.001, .001, .001, 0., 0., 0.)),
                    visuals=(VisualGeom(name, Box(size)),))
        return ObjectSpec(name, Asset(AssetIR(name, "base", (body,))), pose=Pose((0., 0., z)), fixed=True)

    def render(count):
        outputs = dict.fromkeys(("rgb", "depth", "seg_link"), isaac_backend + ".ovrtx")
        cam = CameraSpec("cam", (192, 192), Intrinsics(192, 192, 95.5, 95.5),
                         pose=Pose((0., 0., 2.), (0., 1., 0., 0.)), outputs=outputs)
        lamp = DistantLight("key", illuminance=800., pose=Pose((0., 0., 0.), (np.cos(.25), 0., -np.sin(.25), 0.)))
        objects = [fixed("floor", (14., 14., .01), 0.), fixed("table", (1.2, .8, .04), .73),
                   ObjectSpec("box", asset("box.urdf"), pose=Pose((.1, 0., .95)))]
        scene = SceneSpec(.01, cameras=[cam], objects=objects,
                          lighting=Lighting(lights=[lamp], dome=None, exposure_ev100=8.))
        if backdrop:
            from unienv_sim import Alternative, Alternatives, MeshBackdrop

            table = objects.pop(1)
            scene.backdrop = Alternatives(Alternative(0, MeshBackdrop(table.asset, table.pose, semantic="surface")))
        world = isaac_world(scene, physics=isaac_backend, render=isaac_backend, num_envs=count)
        initialize(world)
        for _ in range(3):
            world.step()
        frame = world.render_pipeline.render(["cam"])["cam"]
        if backdrop:
            labels = world.render_pipeline.segmentation_labels("cam", "link")
            assert labels[host(frame["seg_link"])[0, 96, 96]] == "surface/base"
        images = [host(frame[k]).copy() for k in outputs]
        world.close()
        return images

    rgb, depth, seg = render(1)
    assert rgb.mean() > 20 and np.unique(seg).size == 3
    tiled, z, labels = render(4)
    for i in range(4):
        assert np.abs(tiled[i].astype(float) - rgb[0]).mean() < 3
        np.testing.assert_array_equal(labels[i], seg[0])
        np.testing.assert_allclose(z[i], depth[0], atol=1e-4)


@pytest.mark.ovrtx
@pytest.mark.gpu
def test_tiled_large_partition_shading(isaac_backend):
    """The same white boxes under a uniform dome should not darken in tile zero."""
    from unienv_sim import Asset, CameraSpec, DomeLight, Intrinsics, Lighting, ObjectSpec, Pose, SceneSpec
    from unienv_sim.assets.ir import AssetIR, Box, Link, PBRMaterial, Plane, VisualGeom
    from unienv_sim.conformance.scenes import host
    from unienv_sim.recording import EpisodeRenderer

    pytest.importorskip("ovrtx")
    objects, poses = [], {}

    def add(name, shape, position, color, roughness):
        material = PBRMaterial(base_color=(color, color, color, 1.), roughness=roughness)
        visual = VisualGeom("vis", shape, material=material)
        asset = Asset(AssetIR(name, "base", (Link("base", visuals=(visual,)),)))
        objects.append(ObjectSpec(name, asset, fixed=True, pose=Pose(position),
                                  render_visibility="hidden_from_camera" if name == "floor" else "normal"))
        pose = np.array([*position, 1., 0., 0., 0.], dtype=np.float32)
        poses[name] = {"root_pose": pose, "body_pose": pose[None]}

    add("left", Box((.15, .15, .52)), (0., .18, 0.), .89, .285)
    add("right", Box((.15, .15, .52)), (0., -.18, 0.), .89, .285)
    add("floor", Plane((18., 18.)), (0., 0., -1.), .5, .8)
    # Look along +X, pitched down 20 degrees.
    pose = Pose((-.25, 0., 0.), (.40557978767, -.57922796534, .57922796534, -.40557978767))
    camera = CameraSpec("cam", (640, 360), Intrinsics(300., 300., 320., 180.), pose=pose, outputs={}, near=.01, far=20.)
    scene = SceneSpec(.02, objects=objects, cameras=[camera],
                      lighting=Lighting(dome=DomeLight(intensity=350.), lights=(), exposure_ev100=9.))
    metadata = {"seed": {"world": 0}, "slot_modes": {}, "sampled_scene": {},
                "assets": {"physics": {}}, "backends": {"physics": "mjwarp"}}
    source = SimpleNamespace(scene=lambda: scene, metadata=metadata, initial={"physics": poses})
    with EpisodeRenderer(source, isaac_backend + ".ovrtx", batch=[source]*2, outputs={"cam": {"rgb": None}},
                         local=True, frame_packet=lambda row, index: row.initial) as replay:
        a, b = host(replay.seek(None)["cam"]["rgb"]).astype(float)
        assert a.std() > 10 and b.std() > 10
        assert np.abs(a - b).mean() < 2


@pytest.mark.ovrtx
@pytest.mark.gpu
def test_ovrtx_glass_insert(isaac_backend, tmp_path):
    """A secondary ray must not step past a paper insert 8 µm behind glass."""
    from PIL import Image
    from unienv_sim import Asset, CameraSpec, DomeLight, Intrinsics, Lighting, ObjectSpec, Pose, SceneSpec
    from unienv_sim.assets.ir import AssetIR, Box, Link, PBRMaterial, TriangleMesh, VisualGeom
    from unienv_sim.conformance.scenes import host
    from unienv_sim.recording import EpisodeRenderer

    pytest.importorskip("ovrtx")
    path = tmp_path / "print.png"
    image = Image.new("RGB", (32, 16), "red")
    image.paste("blue", (16, 0, 32, 16))
    image.save(path)
    card = TriangleMesh(((-.05, -.05, 0.), (.05, -.05, 0.), (.05, .05, 0.), (-.05, .05, 0.)),
                        ((0, 1, 2), (0, 2, 3)), texcoords=(((0, 0), (1, 0), (1, 1)), ((0, 0), (1, 1), (0, 1))))
    printed = VisualGeom("print", card, material=PBRMaterial(base_color_texture=str(path)))
    glass = VisualGeom("glass", Box((.1, .1, .002)), origin=Pose((0., 0., .001008)),
                       material=PBRMaterial(transmission=1., roughness=.03))
    asset = Asset(AssetIR("case", "base", (Link("base", visuals=(glass, printed)),)))
    camera = CameraSpec("cam", (96, 96), Intrinsics(160., 160., 47.5, 47.5),
                        pose=Pose((0., 0., .2), (0., 1., 0., 0.)), outputs={})
    scene = SceneSpec(.02, objects=[ObjectSpec("case", asset, fixed=True)], cameras=[camera],
                      lighting=Lighting(dome=DomeLight(intensity=350.), lights=(), exposure_ev100=9.))
    pose = np.array([0., 0., 0., 1., 0., 0., 0.], dtype=np.float32)
    packet = {"physics": {"case": {"root_pose": pose, "body_pose": pose[None]}}}
    metadata = {"seed": {"world": 0}, "slot_modes": {}, "sampled_scene": {},
                "assets": {"physics": {}}, "backends": {"physics": "mjwarp"}}
    source = SimpleNamespace(scene=lambda: scene, metadata=metadata, initial=packet)
    with EpisodeRenderer(source, isaac_backend + ".ovrtx", outputs={"cam": {"rgb": None}}, local=True,
                         frame_packet=lambda row, index: row.initial) as replay:
        rgb = host(replay.seek(None)["cam"]["rgb"])[0]
        left, right = (rgb[32:64, x:x + 16].mean((0, 1)) for x in (20, 60))
        assert left[0] > left[2] + 25 and right[2] > right[0] + 25, (left, right)


def test_ray_offset_safety_margin():
    from unienv_sim_isaaclab._ovrtx import ray_offset

    assert ray_offset(0.) == ray_offset(16.) == 5e-6
    assert ray_offset(16.01) == ray_offset(100.) == 3e-5


@pytest.mark.parametrize("extent", [1., 100.])
def test_ray_offset_requires_readback_per_product(extent):
    ovrtx = pytest.importorskip("ovrtx")
    from unienv_sim_isaaclab._ovrtx import ray_offset, set_ray_offset

    key = "omni:rtx:geometry:rayOffset"
    products = {"/first": np.zeros(1, dtype=np.float32)}

    def write(paths, name, value, *, prim_mode):
        path, = paths
        assert name == key
        assert prim_mode == (ovrtx.PrimMode.MUST_EXIST if path in products else ovrtx.PrimMode.CREATE_NEW)
        products[path] = value.copy()

    renderer = SimpleNamespace(query_prims=lambda **kw: list(products), write_attribute=write,
                               read_attribute=lambda name, paths: products[paths[0]])
    set_ray_offset(renderer, ["/first", "/second"], extent)
    np.testing.assert_array_equal(products["/first"], [np.float32(ray_offset(extent))])
    np.testing.assert_array_equal(products["/second"], products["/first"])
    renderer.write_attribute = lambda *args, **kwargs: None
    products["/second"].fill(0.)
    with pytest.raises(RuntimeError, match="rayOffset on /second"):
        set_ray_offset(renderer, ["/first", "/second"], extent)


def test_ovrtx_glass_bounces():
    from unienv_sim_isaaclab._ovrtx import product_settings

    assert product_settings(0.)["omni:rtx:rtpt:extraSpecularAndTransmissiveBounces"] == ("UInt", 2)


@pytest.mark.parametrize("key", ["omni:rtx:geometry:rayOffset", "omni:rtx:rt:ambientLight:intensity",
                                 "omni:rtx:rtpt:extraSpecularAndTransmissiveBounces"])
def test_ovrtx_requires_readback_per_product(key):
    from unienv_sim_isaaclab._ovrtx import check_products, product_settings

    settings = product_settings(0.)
    products = {path: {k: np.array([value], dtype=np.float32) for k, (_, value) in settings.items()}
                for path in ("/first", "/second")}
    renderer = SimpleNamespace(read_attribute=lambda name, paths: products[paths[0]][name])
    check_products(renderer, products, settings)
    products["/second"][key].fill(1.)
    with pytest.raises(RuntimeError, match=f"{key} on /second"):
        check_products(renderer, products, settings)


@pytest.mark.gpu
@pytest.mark.ovrtx
@pytest.mark.parametrize("x, offset", [(0., 5e-6), (13., 3e-5)])
def test_ovrtx_product_settings_after_reload(isaac_backend, isaac_world, x, offset):
    from ovrtx import FilterKind
    from unienv_sim import CameraSpec, Intrinsics, ObjectSpec, Pose, SceneSpec
    from unienv_sim.conformance.scenes import asset, initialize

    cameras = [CameraSpec("mounted", (64, 64), Intrinsics(80, 80, 31.5, 31.5),
                          mount=("mount", "box"), pose=Pose((0, 0, .5)), outputs={"depth": None}),
               CameraSpec("fixed", (96, 80), Intrinsics(96, 96, 47.5, 39.5), outputs={"rgb": None})]
    scene = SceneSpec(.02, objects=[ObjectSpec("mount", asset("box.urdf"), fixed=True, pose=Pose((x, 0., 0.)))], cameras=cameras)
    world = isaac_world(scene, physics=isaac_backend, renderer="ovrtx", num_envs=2)
    for _ in range(2):
        initialize(world)
        world.render_pipeline.render(["mounted", "fixed"])
        renderer = world._cameras.passes["ovrtx"].ovrtx_renderer
        paths = list(renderer.query_prims(require_all=[(FilterKind.PRIM_TYPE, "RenderProduct")]))
        assert len(paths) >= 2
        for path in paths:
            for key, expected in (("omni:rtx:geometry:rayOffset", offset), ("omni:rtx:rt:ambientLight:intensity", 0.),
                                  ("omni:rtx:rtpt:extraSpecularAndTransmissiveBounces", 2)):
                value = np.from_dlpack(renderer.read_attribute(key, [path]))
                np.testing.assert_array_equal(value, np.array([expected], dtype=np.float32))


@pytest.mark.gpu
@pytest.mark.ovrtx
def test_ovrtx_cloned_semantics_and_camera_origin_range(isaac_backend, isaac_world, tmp_path):
    """A pre-authored prototype must survive cloning; near clips but never shifts range."""
    from unienv_sim import CameraSpec, Intrinsics, Pose, SceneSpec
    from unienv_sim.conformance.scenes import grey_card, host, initialize

    cameras = [CameraSpec(name, (64, 64), Intrinsics(64., 64., 31.5, 31.5),
                          pose=Pose((0, 0, 1), (0, 1, 0, 0)), near=near,
                          outputs=dict.fromkeys(("depth", "range", "seg_entity", "seg_visual")))
               for name, near in (("a", .01), ("b", .04))]
    scene = SceneSpec(.02, objects=[grey_card(tmp_path / "card.urdf")], cameras=cameras)
    world = initialize(isaac_world(scene, physics=isaac_backend, renderer="ovrtx", num_envs=2))
    frames = world.render_pipeline.render(["a", "b"])
    # At the card, optical Z is constant. Off axis, range includes the full oblique ray.
    y, x = np.mgrid[20:44, 20:44]
    expected = .99 * np.sqrt(1 + ((x - 31.5)**2 + (y - 31.5)**2) / 64**2)
    for frame in frames.values():
        for key in ("seg_entity", "seg_visual"):
            ids = host(frame[key])[:, y, x]
            assert ids.min() == ids.max() != 0
        np.testing.assert_allclose(host(frame["depth"])[:, y, x], .99, atol=1e-5)
        for image in host(frame["range"]):
            np.testing.assert_allclose(image[y, x], expected, atol=5e-4)


@pytest.mark.gpu
@pytest.mark.ovrtx
@pytest.mark.parametrize("kind", ["cloth", "volume"])
def test_double_digit_deformable_rows(isaac_backend, isaac_world, kind):
    """Row 10 sorts before row 2 lexically. Physics, writes and cameras must use the same numeric order."""
    from unienv_sim import CameraSpec, ClothGrid, DeformableSpec, Intrinsics, Pose, SceneSpec, VolumeGrid
    from unienv_sim.conformance.scenes import host, initialize

    rest = ClothGrid((.2, .2), (3, 3)) if kind == "cloth" else VolumeGrid((.2, .2, .12), (3, 3, 3))
    soft = DeformableSpec("soft", kind, rest, pose=Pose((0., 0., 1.)))
    cam = CameraSpec("cam", (64, 60), Intrinsics(60, 60, 32, 30), outputs={"depth": None})
    scene = SceneSpec(.01, deformables=[soft], cameras=[cam])
    world = initialize(isaac_world(scene, physics=isaac_backend, renderer="ovrtx", num_envs=11))
    original = host(world.state()["soft"]["vertex_pos"]).copy()
    np.testing.assert_allclose(original, np.broadcast_to(original[0], original.shape), atol=1e-5)
    mask = np.isin(np.arange(11), [2, 10])
    expected = original.copy()
    expected[2, :, 0] -= .35
    expected[10, :, 0] += .35
    world.write_state({"soft": {"vertex_pos": expected[mask]}}, mask=mask)
    np.testing.assert_allclose(host(world.state()["soft"]["vertex_pos"]), expected, atol=1e-5)
    depth = host(world.render_pipeline.render(["cam"])["cam"]["depth"])
    columns = np.full(11, 32)
    columns[mask] = [11, 53]
    assert np.all(depth[np.arange(11), 30, columns] < 1.1)
    assert np.all(depth[mask, 30, 32] >= cam.far)
