import numpy as np
import pytest

from unienv_sim import (Asset, AssetIR, CameraSpec, Intrinsics, ObjectSpec, Pose, RobotSpec, SceneSpec,
                        make_env, make_world)
from unienv_sim.assets.ir import Box, Frame, Joint, Link, VisualGeom
from unienv_sim.nodes import CameraNode
from unienv_sim.viz import Viz
from unienv_sim.viz.overlay import composite


class NoConversion:
    def __array__(self, *args, **kwargs):
        raise AssertionError("disabled viz touched a drawing argument")


def test_viz_opt_in_and_lifetime():
    world = make_world(SceneSpec(.1), physics="reference", num_envs=3)
    viz = world.viz
    bomb = NoConversion()
    viz.arrow(bomb, bomb, mask=bomb)
    viz.frame(bomb, mask=bomb)
    viz.points(bomb, mask=bomb)
    viz.lines(bomb, mask=bomb)
    viz.sphere(bomb, bomb, mask=bomb)
    viz.mesh(bomb, bomb, mask=bomb)
    viz.text(bomb, bomb, mask=bomb)
    assert not viz.enabled and not viz.primitives()
    off_a, off_b = viz.subscribe(), viz.subscribe()
    full = np.arange(9).reshape(3, 3)
    viz.arrow(full, [0, 0, 1], mask=[False, True, True], persistent=True, name="target")
    viz.frame([0, 0, 1, 1, 0, 0, 0], name="transient")
    full[:] = 500
    arrow, frame = viz.primitives()
    assert arrow.for_env(0) is None
    np.testing.assert_array_equal(arrow.for_env(2)["start"], [6, 7, 8])
    assert not arrow.for_env(2)["start"].flags.writeable
    assert frame.for_env(0) is not None
    off_a()
    assert viz.enabled
    viz.end_frame()
    assert viz.primitives() == (arrow,)
    viz.clear("target")
    assert not viz.primitives()
    off_b()
    assert not viz.enabled


def _camera(outputs=None, **kw):
    return CameraSpec("front", (48, 32), Intrinsics(40, 40, 24, 16),
                      outputs=outputs or {"rgb": None, "depth": None, "rgb_debug": "overlay"}, **kw)


def _composite(viz, camera, depth, rgb=None, device=None):
    ids = np.arange(len(depth))
    poses = np.tile([0, 0, 0, 1, 0, 0, 0], (len(ids), 1))
    if rgb is None:
        rgb = np.full((*depth.shape, 3), 30, np.uint8)
    return composite(camera, poses, rgb, depth, viz.primitives(), ids, device=device)


@pytest.mark.parametrize("primitive", ["arrow", "frame", "points", "lines", "sphere", "mesh", "text"])
def test_every_primitive_is_depth_tested_and_masked(primitive):
    viz = Viz(2, camera_debug=True)
    args = {"arrow": ((-.3, 0, 2), (.3, 0, 2)), "frame": (Pose((-.1, 0, 2)),), "points": ([[0, 0, 2]],),
            "lines": ([[[-.2, -.1, 2], [.4, .1, 2]]],), "sphere": ((0, 0, 2), .15),
            "mesh": ([[-.5, -.1, 2], [0, -.3, 2], [.3, .2, 2]], [[0, 1, 2]]), "text": ((0, 0, 2), "depth")}
    opts = {"arrow": {"width": .08}, "lines": {"width": .08}, "frame": {"scale": .8}, "points": {"size": .15}}
    getattr(viz, primitive)(*args[primitive], mask=[False, True], **opts.get(primitive, {}))
    depth = np.ones((2, 32, 48), np.float32)
    rgb = np.full((*depth.shape, 3), 30, np.uint8)
    camera = _camera()
    np.testing.assert_array_equal(_composite(viz, camera, depth, rgb), rgb)
    depth[:, :, 24:] = np.inf
    visible = _composite(viz, camera, depth, rgb)
    np.testing.assert_array_equal(visible[0], rgb[0])
    np.testing.assert_array_equal(visible[1, :, :24], rgb[1, :, :24])
    assert np.any(visible[1, :, 24:] != 30)
    assert np.all(rgb == 30)
    assert np.all(depth[:, :, :24] == 1)


def test_overlay_debug_self_depth_and_blending():
    viz = Viz(camera_debug=True)
    viz.mesh([[-1, -1, 1], [1, -1, 1], [0, 1, 1]], [[0, 1, 2]], color=(1, 0, 0, .5))
    viz.mesh([[-1, -1, 2], [1, -1, 2], [0, 1, 2]], [[0, 1, 2]], color=(0, 1, 0, 1))
    viz.mesh([[-1, -1, -1], [1, -1, -1], [0, 1, -1]], [[0, 1, 2]], color=(1, 1, 1, 1))
    depth = np.full((1, 32, 48), np.inf, np.float32)
    depth[0, 16, 25] = 1  # equal depth is not nearer
    image = _composite(viz, _camera(), depth)
    assert tuple(image[0, 16, 24]) == (143, 15, 15)
    assert tuple(image[0, 16, 25]) == (30, 30, 30)


def test_overlay_near_clipping_and_perspective():
    camera = _camera(near=.5, far=5)
    viz = Viz(camera_debug=True)
    viz.mesh([[-.1, -.1, .2], [1, -.2, 2], [0, 1, 2]], [[0, 1, 2]], color=(1, 0, 0, 1))
    rgb = _composite(viz, camera, np.ones((1, 32, 48), np.float32))
    assert np.any(rgb[..., 0] == 255) and np.any(rgb[..., 0] == 30)


def _box():
    return Asset(AssetIR("box", "base", (Link("base", visuals=(VisualGeom("box", Box((.2, .2, .2))),)),)))


@pytest.mark.parametrize("split_depth", [False, True])
def test_reference_overlay_keeps_rgb_clean_and_uses_renderer_depth(split_depth):
    camera = _camera({"rgb": None, "depth": "reference-camera" if split_depth else None, "rgb_debug": None})
    w = make_world(SceneSpec(.1, objects=[ObjectSpec("block", _box(), Pose((0, 0, 1)))], cameras=[camera]),
                   physics="reference", num_envs=3, render_mask=[True, False, True])
    env = make_env(w, [CameraNode(w, "debug", "front", outputs=["rgb_debug"])])
    env.reset()
    pipeline = w.render_pipeline
    clean = pipeline.render(["front"])["front"]["rgb"].copy()
    assert w.viz.enabled
    w.viz.arrow([-.24, 0, 2], [.24, 0, 2], width=.08, mask=[False, False, True])
    rendered = pipeline.render(["front"])["front"]
    np.testing.assert_array_equal(rendered["rgb"], clean)
    selected = [0, 2] if split_depth else [0, 1, 2]
    np.testing.assert_array_equal(rendered["rgb_debug"][0], clean[0])
    np.testing.assert_array_equal(rendered["rgb_debug"][-1, 16, 24], clean[2, 16, 24])
    assert np.any(rendered["rgb_debug"][-1] != clean[2])
    assert pipeline.output_metadata("front", "rgb_debug")["renderer"] == "overlay"
    if split_depth:
        assert pipeline.output_metadata("front", "rgb_debug")["render_env_ids"] == [0, 2]
    # Requesting only rgb_debug still batches the dependencies once.
    before = w.render_calls
    pipeline.schedule("front", ["rgb_debug"])
    packed = pipeline.observation("front", ["rgb_debug"])["rgb_debug"]
    assert w.render_calls == before + 1
    np.testing.assert_array_equal(packed[selected], rendered["rgb_debug"])
    # A transient drawing expires before the next control step.
    env.step(None)
    assert w.viz.primitives() == ()
    np.testing.assert_array_equal(pipeline.render(["front"])["front"]["rgb_debug"], clean[selected])
    env.close()


def test_overlay_mount_uses_local_named_frame():
    ir = AssetIR("base", "link", (Link("link"),), frames=(Frame("mount", "link", Pose((.2, 0, 0))),))
    scene = SceneSpec(.1, robots=[RobotSpec("base", Asset(ir), base_pose=Pose((1., 0, 0)))],
                      cameras=[_camera(mount=("base", "mount"), pose=Pose((.1, 0, 0)))])
    w = make_world(scene, physics="reference")
    env = make_env(w, [])
    env.reset()
    w.viz.sphere((1.3, 0, 2), .06, color=(1, 0, 0, 1))
    result = w.render_pipeline.render(["front"])["front"]["rgb_debug"]
    assert result[0, 16, 24, 0] == 255
    env.close()


def test_overlay_configuration_requires_dependencies():
    with pytest.raises(ValueError, match="requires both rgb and depth"):
        make_world(SceneSpec(.1, cameras=[_camera({"rgb": None, "rgb_debug": "overlay"})]), physics="reference").freeze_scene()


def test_cuda_overlay_matches_cpu():
    warp = pytest.importorskip("warp")
    if not warp.is_cuda_available():
        pytest.skip("no Warp CUDA device")
    v = Viz(2, camera_debug=True)
    v.arrow((-.4, .015, 2), (.3, .014, 2), width=.08, mask=[True, False])
    v.text((.01, -.12, 2), "depth")
    depth = np.full((2, 32, 48), np.inf, np.float32)
    depth[:, :, :23] = 1
    np.testing.assert_array_equal(_composite(v, _camera(), depth, device="cuda:0"), _composite(v, _camera(), depth))


def test_native_route_passes_drawings_and_only_for_debug(monkeypatch):
    from dataclasses import replace

    from unienv_sim._reference import spec
    from unienv_sim._reference.backend import ReferenceWorld

    caps = spec.BACKEND.render.capabilities
    monkeypatch.setattr(spec, "BACKEND", replace(spec.BACKEND, render=replace(spec.BACKEND.render,
                        capabilities=replace(caps, outputs=caps.outputs | {"rgb_debug"}, debug_draw_separate_pass=True))))
    draw_calls, renders = [], []

    def draw(self, primitives, mask=None):
        draw_calls.append((primitives, mask))

    def render(self, requests, mask=None):
        renders.append(requests)
        rgb = np.zeros((len(self.env_ids(mask)), 32, 48, 3), np.uint8)
        return {"front": {key: rgb if key == "rgb" else np.full_like(rgb, bool(draw_calls[-1][0]))
                          for key in requests["front"]}}

    monkeypatch.setattr(ReferenceWorld, "render", render)
    monkeypatch.setattr(ReferenceWorld, "draw_debug", draw)
    scene = SceneSpec(.1, cameras=[_camera({"rgb": None, "rgb_debug": None})])
    w = make_world(scene, physics="reference", num_envs=2)
    env = make_env(w, [])
    env.reset()
    pipeline = w.render_pipeline
    w.viz.frame(Pose(), mask=[False, True])
    mask = np.array([False, True])
    pipeline._render({"front": ("rgb",)}, mask)
    assert not draw_calls
    output = pipeline.render(["front"], mask)["front"]
    assert len(draw_calls) == 1 and draw_calls[0][0][0].for_env(0) is None and draw_calls[0][1] is mask
    assert renders[-1] == {"front": {"rgb": "points", "rgb_debug": "points"}}
    assert not output["rgb"].any() and output["rgb_debug"].all()
    w.viz.end_frame()
    assert not pipeline.render(["front"])["front"]["rgb_debug"].any()
    assert draw_calls[-1][0] == ()
    env.close()


def test_tiled_cpu_overlay_matches_numpy_for_large_draws(monkeypatch):
    pytest.importorskip("warp")
    from unienv_sim.viz import overlay

    camera = _camera(near=.5, far=5)
    viz = Viz(2, camera_debug=True)
    rng = np.random.default_rng(21)
    starts = rng.uniform([-.6, -.5, .6], [.6, .5, 3.2], (32, 3))
    ends = starts + np.array([.5, .25, -.3])  # includes near-plane clipping
    viz.lines(np.stack((starts, ends), axis=1), width=.023, color=(.7, .5, .2, .65), mask=[False, True])
    viz.text((.1, -.1, 2), "depth", color=(1, 0, 0, .5))
    depth = np.full((2, 32, 48), np.inf, np.float32)
    depth[:, :, :23] = 1
    rasterize = overlay._cpu_rasterizer()
    calls = []

    def measured(*args):
        calls.append(args[-1])
        return rasterize(*args)

    monkeypatch.setattr(overlay, "_cpu_rasterizer", lambda: measured)
    tiled = _composite(viz, camera, depth)
    assert calls == ["cpu"]
    monkeypatch.setenv("UNIENV_SIM_DISABLE_CPU_WARP_OVERLAY", "1")
    np.testing.assert_array_equal(tiled, _composite(viz, camera, depth))
    assert calls == ["cpu"]


def test_env_layout_selects_global_ids_and_compacts_grid_or_row():
    from unienv_sim.viz import env_layout

    mask = np.array([False, True, False, True, True, True])
    assert env_layout(mask, spacing=3., max_envs=3) == {
        1: (0., 0., 0.), 3: (3., 0., 0.), 4: (0., 3., 0.),
    }
    assert env_layout(mask, layout='row', spacing=.5)[5] == (1.5, 0., 0.)
    assert env_layout(mask, layout={1: (5, 6, 7)}, max_envs=1) == {1: (5., 6., 7.)}
    assert env_layout([False]) == {}
    assert env_layout(np.ones(16, dtype=bool))[15] == (6., 6., 0.)
    with pytest.raises(ValueError, match='boolean'):
        env_layout([1, 0])
    with pytest.raises(ValueError, match='no offset for env 3'):
        env_layout(mask, {1: (0, 0, 0)})
    with pytest.raises(ValueError, match='finite XYZ'):
        env_layout([True], {0: (0, 0, np.inf)})
