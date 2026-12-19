"""Control-rate wiping, compact render state, hosted replay and per-lane rendering."""
from contextlib import closing
from importlib.util import find_spec

import numpy as np
import pytest
from unienv_sim import (Asset, CameraSpec, HostConfig, Intrinsics, ObjectSpec, Pose, SceneSpec,
                         UnsupportedError, make_env, make_world)
from unienv_sim.assets.ir import AssetIR, Box, CollisionGeom, Link, VisualGeom
from unienv_sim.conformance.scenes import host, initialize
from unienv_sim.nodes import RecordingNode
from unienv_sim.recording import Episode, EpisodeRenderer
from unienv_sim.scene.stains import StainGrid, atlas, texture, water_maps
from unienv_sim_collection.scenes import StainRecipe, Wiper, sample_stain_recipe, stain, table


def _camera(route):
    return CameraSpec("cam", (192, 192), Intrinsics(320, 320, 95.5, 95.5),
                      pose=Pose((0., 0., 1.15), (0., 1., 0., 0.)),
                      outputs=dict.fromkeys(("rgb", "seg_link"), route) if route else {})


def _add(world, recipe=StainRecipe(), **kwargs):
    return stain(world, "spot", table(world, "table").top, recipe, **kwargs)


def test_mask_snapshot_geometry_and_masked_reset():
    with closing(make_world(SceneSpec(.01), physics="mujoco", render=False, num_envs=3)) as w:
        spot = _add(w, StainRecipe(size=(.101, .06)), xy=(.1, .2), yaw=np.pi / 2)
        initialize(w)
        assert "spot" not in w.state()
        assert spot.stain_cells.shape == (12, 21)
        assert spot.stain_cells.dtype == bool and 0 < spot.stain_cells.sum() < 12 * 21
        np.testing.assert_allclose(spot.origin, (.13, .1475))
        packet = w.record_state()
        assert packet["render"]["spot"]["mask"].dtype == np.uint8
        assert w.record_state_space()["render"]["spot"]["mask"].dtype == np.uint8
        xy = np.array([[.1, .18], [.12, .18], [.12, .22], [.1, .22]])
        spot.wipe(w, np.stack((xy, xy - [.02, 0])), lanes=[0, 2])
        expected = np.full((3, 12, 21), 255, np.uint8)
        expected[0, 2:6, 6:15] = expected[2, 6:10, 6:15] = 0
        np.testing.assert_array_equal(spot.mask(w), expected)
        np.testing.assert_allclose(spot.removed_fraction(w), (expected[:, spot.stain_cells] == 0).mean(1))
        w.reset(mask=np.array([True, False, False]))
        expected[0] = 255
        np.testing.assert_array_equal(spot.mask(w), expected)
        w.write_record_state(packet)
        np.testing.assert_array_equal(spot.mask(w), 255)
        with pytest.raises(ValueError, match="uint8"):
            w.render_pipeline.write_render_state({"spot": {"mask": expected / 255}})


def test_recipe_and_visual_mask_determinism():
    recipe = sample_stain_recipe(np.random.default_rng(2), "sauce_smear")
    spec = recipe.spec("stain", Pose())
    grid = StainGrid(spec)
    mask = np.full(spec.shape, 255, dtype=np.uint8)
    assert not grid.removed(mask).any() and grid.removed(mask * 0).all()
    mask[:, :spec.shape[1] // 2] = 0
    changed = grid.removed(mask)
    np.testing.assert_array_equal(changed, StainGrid(spec).removed(mask))
    # A seeded edge can deviate about a centimetre in both directions
    # without disturbing a single logical cell.
    x = np.nonzero(grid.active)[1] - 2 * (spec.shape[1] // 2)
    assert -6 <= x[~changed].min() <= -3 and 2 <= x[changed].max() < 6
    np.testing.assert_array_equal(mask[:, :spec.shape[1] // 2], 0)
    np.testing.assert_array_equal(mask[:, spec.shape[1] // 2:], 255)
    vertices = grid.vertices.copy()
    grid.collapse(vertices, mask)
    another = grid.vertices.copy()
    StainGrid(spec).collapse(another, mask)
    np.testing.assert_array_equal(vertices, another)
    # Even a perfectly straight logical edge is feathered on surviving quads.
    quads = vertices[:grid.body_size].reshape(-1, 4, 3)
    assert np.any(quads[~changed] != grid.vertices[:grid.body_size].reshape(-1, 4, 3)[~changed])
    assert np.all(quads[changed] == quads[changed, :1])
    with pytest.raises(ValueError, match="size"):
        StainRecipe(size=(.405, .22))


def test_water_absorbs_without_tint_and_exterior_does_not_bleed():
    spec = StainRecipe("water_spill", strength=.8).spec("water", Pose())
    rgba = texture(spec)
    assert not rgba[..., :3].any()
    assert 21 <= np.median(rgba[..., 3][rgba[..., 3] > 0]) <= 30
    rgba = atlas(spec)
    normal, roughness = water_maps(spec)
    assert normal.shape == rgba[..., :3].shape and roughness.shape == rgba.shape[:2]
    assert 5 <= roughness.min() < 10 < roughness.max() <= 16
    assert normal[..., :2].std() > 1 and normal[..., 2].min() >= 250
    for a, b in zip((normal, roughness), water_maps(spec)):
        np.testing.assert_array_equal(a, b)
    grid = StainGrid(spec)
    # The intact rim follows the sub-cell alpha contour, not the square lattice.
    lattice = grid.uv[:grid.body_size] * np.array(rgba.shape[1::-1]) / 6
    assert np.max(np.abs(lattice - np.rint(lattice))) > .1
    assert grid.removed((~grid.footprint).astype(np.uint8) * 255).all()
    assert not grid.removed(grid.footprint.astype(np.uint8) * 255).any()


@pytest.mark.parametrize("kind", ["coffee_ring", "sauce_smear", "water_spill"])
def test_residue_is_local_and_disappears_with_the_stain(kind):
    spec = StainRecipe(kind, (.4, .4), seed=3).spec("spot", Pose())
    grid = StainGrid(spec)
    rgba = atlas(spec)
    assert max(rgba.shape[:2]) <= 1024
    strip = rgba[texture(spec).shape[0]:, :, 3]
    assert 0 < strip.max() < 128
    if kind != "water_spill":
        assert strip[:, 0].max() > strip[:, -1].max()
    mask = np.full(spec.shape, 255, dtype=np.uint8)
    for state in ("intact", "partial", "clean"):
        if state == "partial":
            mask[:, :spec.shape[1] // 2] = 0
        elif state == "clean":
            mask[grid.footprint] = 0  # exterior cells do not count
        vertices = grid.vertices.copy()
        grid.collapse(vertices, mask)
        marks = vertices[grid.body_size:].reshape(-1, 4, 3)
        live = marks[np.any(marks != marks[:, :1], axis=(1, 2))]
        if state == "partial":
            assert len(live) and np.max(np.abs(live[..., 0])) < .04
            lengths = np.linalg.norm(live[:, 0] - live[:, 1], axis=1)
            assert lengths.max() < (.005 if kind == "water_spill" else .025)
        else:
            assert not len(live)
        if state == "clean":
            cells = vertices.reshape(-1, 4, 3)
            assert (cells == cells[:, :1]).all()


def test_gl_per_row_coverage_and_segmentation():
    with closing(make_world(SceneSpec(.01, cameras=[_camera("mujoco.gl")]), physics="mujoco", num_envs=2)) as w:
        spot = _add(w)
        initialize(w)
        pipe = w.render_pipeline
        spot.clear(w, np.ones_like(spot.stain_cells), lanes=[False, True])
        for _ in range(2):  # alternate display lists even without a new edit
            frames = pipe.render(["cam"])["cam"]
            stained, clean = frames["rgb"]
            changed = (stained != clean).any(-1)
            assert changed[48:144, 48:144].sum() > 1000
            assert not (changed[:46].any() or changed[146:].any() or changed[:, :46].any() or changed[:, 146:].any())
            ids = {v: k for k, v in pipe.segmentation_labels("cam", "link").items()}
            a, b = frames["seg_link"]
            assert a[96, 96] == ids["spot/surface"]
            np.testing.assert_array_equal(b, ids["table/base"])

        # Project centres of the drag marks through the top-down camera:
        # a translucent stroke has the stain label, a fully wiped lane does not.
        spot.clear(w, np.indices(spot.stain_cells.shape)[1] < 12)
        grid = StainGrid(StainRecipe().spec("spot", Pose()))
        vertices = grid.vertices.copy()
        grid.collapse(vertices, spot.mask(w)[0])
        marks = vertices[grid.body_size:].reshape(-1, 4, 3)
        live = marks[np.any(marks != marks[:, :1], axis=(1, 2))]
        assert len(live)
        centres = live.mean(axis=1)[:, :2]
        u, v = np.rint(95.5 + centres * [320, -320] / (1.15 - .7506)).astype(int).T
        a, b = pipe.render(["cam"])["cam"]["seg_link"]
        np.testing.assert_array_equal(a[v, u], ids["spot/surface"])
        np.testing.assert_array_equal(b[v, u], ids["table/base"])


def test_stain_renderer_refusal():
    with closing(make_world(SceneSpec(.01, cameras=[_camera("mujoco.filament")]), physics="mujoco")) as w:
        _add(w)
        with pytest.raises(UnsupportedError, match="Wipeable stains") as caught:
            initialize(w)
        assert caught.value.items[0].rule_id == "world.stains.unsupported"


@pytest.mark.parametrize("hosted", [False, True])
def test_record_uint8_and_seek(tmp_path, hosted):
    world = make_world(SceneSpec(.01), physics="mujoco", render=False, seed=1)
    spot = _add(world)
    recorder = RecordingNode(world, directory=tmp_path)
    with make_env(world, [recorder]) as env:
        env.reset()
        half = np.indices(spot.stain_cells.shape)[1] < 12
        spot.clear(world, half)
        env.step(None)
        spot.clear(world, ~half)
        env.step(None)
    opts = {"render_host": HostConfig()} if hosted else {"local": True}
    with Episode(recorder.episodes[0]) as ep, EpisodeRenderer(
            ep, "mujoco.gl", fallback_camera=_camera("mujoco.gl"),
            outputs={"cam": {"rgb": None, "seg_link": None}}, **opts) as replay:
        assert ep.initial["render"]["spot"]["mask"].dtype == np.uint8
        mask = ep.frame(0)["state"]["render"]["spot"]["mask"]
        assert mask.dtype == np.uint8
        np.testing.assert_array_equal(mask == 0, half)
        labels = replay.world.render_pipeline.segmentation_labels("cam", "link")
        for index, expected in [(1, (False, False)), (0, (False, True)), (None, (True, True)), (1, (False, False))]:
            seg = replay.seek(index)["cam"]["seg_link"][0]
            assert tuple(labels[seg[96, x]] == "spot/surface" for x in (76, 116)) == expected


def _path(backend):
    box = Box((.04, .04, .04))
    link = Link("base", collisions=(CollisionGeom("pad", box),), visuals=(VisualGeom("pad", box),))
    obj = ObjectSpec("sponge", Asset(AssetIR("sponge", "base", (link,))), pose=Pose((-.03, 0, .85)), mass=.3)
    world = make_world(SceneSpec(.01, objects=[obj]), physics=backend, render=False, num_envs=2)
    spot = _add(world)
    node = Wiper(world, spot, "sponge", (.04, .04), "table")
    with make_env(world, [node]) as env:
        env.reset()
        env.step(None)
        np.testing.assert_array_equal(host(spot.mask(world)), 255)
        history = []
        for x in (.01, .03):
            poses = [[x, 0., z, 1., 0., 0., 0.] for z in (.7699, .85)]
            xp = world.backend
            world.write_state({"sponge": {"root_pose": xp.asarray(poses, device=world.device),
                                          "root_twist": xp.zeros((2, 6), device=world.device)}})
            env.step(None)
            history.append(host(spot.mask(world)).copy())
        return np.stack(history)


def test_swept_rectangle_force_gate():
    history = _path("mujoco")
    expected = np.full_like(history, 255)
    expected[0, 0, 8:16, 2:18] = expected[1, 0, 8:16, 2:22] = 0
    np.testing.assert_array_equal(history, expected)


def test_swept_rectangle_mjwarp_parity():
    if not pytest.importorskip("torch").cuda.is_available() or find_spec("mujoco_warp") is None:
        pytest.skip("requires MJWarp and CUDA")
    np.testing.assert_array_equal(_path("mjwarp"), _path("mujoco"))


def test_tiled_stains_shared_lighting():
    """N=4 uniform light restore is atomic; masks are still per episode."""
    import os
    from types import SimpleNamespace

    from unienv_sim_collection.scenes.table import TableRecipe, _table_spec

    backend = os.environ.get("UNIENV_ISAAC_BACKEND")
    if backend not in ("isaaclab-newton", "ovphysx"):
        pytest.skip("requires a Kit-less OVRTX runtime selected by UNIENV_ISAAC_BACKEND")
    pytest.importorskip("ovrtx")
    spec = StainRecipe().spec("spot", Pose((0., 0., .7506)))
    scene = SceneSpec(.01, objects=[_table_spec("table", TableRecipe(), Pose())],
                      stains=[spec], cameras=[_camera(None)])
    pose = np.array([0., 0., 0., 1., 0., 0., 0.], dtype=np.float32)
    physics = {"table": {"root_pose": pose, "body_pose": pose[None]}}
    metadata = {"seed": {"world": 0}, "slot_modes": {}, "sampled_scene": {},
                "assets": {"physics": {}}, "backends": {"physics": "mujoco"}}
    rows = [SimpleNamespace(scene=lambda: scene, metadata=metadata, lane=i) for i in range(4)]

    def packet(row, index):
        light = np.array(775. if index != 2 or not row.lane else 825.)
        mask = np.full(spec.shape, 255 if (row.lane + (index or 0)) % 2 else 0, dtype=np.uint8)
        render = {"options": {"0": {"lights": {"key": {"illuminance": light}}}}, "spot": {"mask": mask}}
        return {"physics": physics, "render": render}

    outputs = {"cam": dict.fromkeys(("rgb", "seg_link", "depth"))}
    with EpisodeRenderer(rows[0], backend + ".ovrtx", batch=rows, outputs=outputs, local=True,
                         frame_packet=packet) as replay:
        pipe = replay.world.render_pipeline
        labels = pipe.segmentation_labels("cam", "link")
        for i in (None, 1, 0):
            frame = replay.seek(i)["cam"]
            masks = pipe.render_state()["spot"]["mask"]
            for row, seg in zip(rows, host(frame["seg_link"])):
                expected = packet(row, i)["render"]["spot"]["mask"]
                np.testing.assert_array_equal(masks[row.lane], expected)
                assert labels[seg[96, 96]] == ("spot/surface" if expected.any() else "table/base")
            rgb = host(frame["rgb"])
            assert np.abs(rgb[0].astype(float) - rgb[1])[55:135, 55:135].mean() > 4
        from unienv_sim.plugins import get_backend

        caps = get_backend(backend).render.capabilities.for_variant("ovrtx")
        if "lights" in caps.lighting.per_env:
            replay.prepare(2)
            np.testing.assert_array_equal(pipe.light("key")["illuminance"], [775., 825., 825., 825.])
        else:
            with pytest.raises(UnsupportedError, match="shared distant light"):
                replay.prepare(2)
