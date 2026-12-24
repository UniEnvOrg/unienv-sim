from dataclasses import replace

import numpy as np
import pytest
from unienv_interface.space import DictSpace
from unienv_sim import CameraSpec, Intrinsics, SceneSpec
from unienv_sim.world import (
    PhysicsCapabilities,
    RenderCapabilities,
    RenderPipeline,
    SimWorld,
)
from unienv_sim.world.segmentation import SEG_OUTPUTS


class EmptyWorld(SimWorld):
    capabilities = PhysicsCapabilities(devices=("cpu",), masked_reload=True)

    def __init__(self, scene, mode="none"):
        self.capabilities = replace(self.capabilities, seeding=mode)
        super().__init__(scene, num_envs=3, seed=7)
        self.events = []
        self.state_space = DictSpace(self.backend, {})

    def seed_rng(self, seeds, mask=None):
        self.events.append((seeds, mask))

    def build(self, scene, sample, physics_assets, visual_assets, roles):
        self.events.append("build")

    def prepare(self, mask=None):
        self.events.append("prepare")

    def compile(self):
        self.events.append("compile")

    def reload_envs(self, sample, mask):
        self.events.append("reload_envs")

    def reset_envs(self, mask=None):
        self.events.append("reset_envs")

    def step(self):
        return self.world_timestep

    @property
    def state_space(self):
        return self._state_space

    @state_space.setter
    def state_space(self, space):
        self._state_space = space

    index = {}
    native = None

    def state(self, mask=None):
        return {}

    def write_state(self, fields, mask=None):
        assert fields == {}

    def set_actuator_targets(self, entity, kind, values, actuator_ids=None, mask=None):
        raise AssertionError("no actuators")


@pytest.mark.parametrize("mode", ["none", "global", "per_env"])
def test_native_seeding_only_at_declared_granularity(mode):
    world = EmptyWorld(SceneSpec(.1), mode)
    world.reload()
    world.reload_stage2()
    world.after_reload()
    mask = np.array([True, False, True])
    world.reset(mask=mask)
    world.reset(seed=33, mask=mask)
    world.reload(seed=45, mask=mask)
    world.reload_stage2(mask=mask)
    world.after_reload(mask=mask)
    assert [x for x in world.events if isinstance(x, str)] == [
        "build", "prepare", "compile", "reset_envs", "reset_envs", "reload_envs", "prepare",
    ]
    calls = [x for x in world.events if isinstance(x, tuple)]
    if mode == "none":
        assert not calls
    elif mode == "global":
        assert calls == [(world.sampler.global_seed, None)]
    else:
        assert len(calls) == 3
        assert calls[0][0].shape == (3,) and calls[0][1] is None
        np.testing.assert_array_equal(calls[-1][0], world.sampler.env_seeds([0, 2]))
        assert all(rows is mask for _, rows in calls[1:])
        assert calls[0][0][1] == world.sampler.env_seed(1)


class Recorder:
    capabilities = RenderCapabilities(renderers=("near", "far"), output_devices=("cpu",))

    def __init__(self):
        self.calls = []
        self.syncs = []

    def sync(self, state, mask=None):
        self.syncs.append(mask)

    def render(self, requests, mask=None):
        self.calls.append(requests)
        n = int(mask.sum()) if mask is not None else 3
        return {name: {key: np.zeros((n, 4, 6, 3), np.uint8) if key == "rgb" else
                             np.zeros((n, 4, 6), np.float32) for key in keys}
                for name, keys in requests.items()}


def test_forwarding_duck_renderer_accepts_render_plan_and_syncs_masked_rows(monkeypatch):
    import sys

    from unienv_sim import make_world
    from unienv_sim._reference.backend import ReferenceRenderer
    from unienv_sim.conformance.helpers import projection_scene
    from unienv_sim.conformance.scenes import initialize
    from unienv_sim.plugins import registry

    calls = []

    class Forwarder:
        def __init__(self, **kwargs):
            object.__setattr__(self, "_inner", ReferenceRenderer(**kwargs))

        def __getattr__(self, name):
            if name == "render_synced":
                raise AttributeError(name)
            return getattr(self._inner, name)

        def __setattr__(self, name, value):
            setattr(self._inner, name, value)

        def sync(self, state, mask=None):
            calls.append("sync")
            self._inner.sync(state, mask=mask)

        def render(self, requests, mask=None):
            calls.append("render")
            return self._inner.render(requests, mask=mask)

    def backends():
        statuses = original()
        status = statuses["reference-camera"]
        statuses["reference-camera"] = replace(status, spec=replace(
            status.spec, render=replace(status.spec.render, renderer=f"{__name__}:Forwarder")))
        return statuses

    original = registry.backends
    monkeypatch.setattr(registry, "backends", backends)
    monkeypatch.setattr(sys.modules[__name__], "Forwarder", Forwarder, raising=False)
    scene = projection_scene("reference-camera", ("rgb", "depth", "seg_link"))
    world = make_world(scene, physics="reference", render="reference-camera", num_envs=3)
    try:
        initialize(world)
        full = world.render_pipeline.render(["camera"])["camera"]
        masked = world.render_pipeline.render(["camera"], np.array([False, True, True]))["camera"]
        assert calls == ["sync", "render", "sync", "render"]
        for key in full:
            np.testing.assert_array_equal(masked[key], full[key][1:])
        assert "reference-camera.points" in world.build_report()["lighting"]
    finally:
        world.close()


def test_render_requests_group_by_backend_and_select_renderer_per_output():
    scene = SceneSpec(.1, cameras=[
        CameraSpec("front", (6, 4), Intrinsics(3, 3, 2, 2), outputs={"rgb": "first.far", "depth": "second.near"}),
        CameraSpec("side", (6, 4), Intrinsics(3, 3, 2, 2), outputs={"depth": "first.near"}),
    ])
    world = EmptyWorld(scene)
    first, second = Recorder(), Recorder()
    pipeline = RenderPipeline(world, {"first": first, "second": second}, render_mask=np.array([True, False, True]))
    result = pipeline.render(["front", "side"])
    assert first.calls == [{"front": {"rgb": "far"}, "side": {"depth": "near"}}]
    assert second.calls == [{"front": {"depth": "near"}}]
    assert len(first.syncs) == len(second.syncs) == 1
    assert pipeline.routed_variants("first") == {"near", "far"}
    assert pipeline.routed_variants("missing") == set()
    assert pipeline.renderer_for_route(("second", "near")) is second
    assert result["front"]["rgb"].shape == (2, 4, 6, 3)
    assert pipeline.output_metadata("front", "depth") == {"renderer": "second.near", "render_env_ids": [0, 2], "render_api": None,
                                                         "render_device": None, "render_gpu": None, "fallbacks": []}


def test_camera_observations_preserve_due_masks_and_batch_identical_rows():
    class Rows(Recorder):
        def render(self, requests, mask=None):
            self.calls.append((requests, mask.tolist()))
            return {name: {key: np.full((mask.sum(), 4, 6, 3) if key == "rgb" else (mask.sum(), 4, 6),
                                        len(self.calls), np.uint8 if key == "rgb" else np.float32)
                           for key in outputs} for name, outputs in requests.items()}

    world = EmptyWorld(SceneSpec(.1, cameras=[
        CameraSpec("front", (6, 4), Intrinsics(3, 3, 2, 2), outputs={"rgb": "split.near", "depth": "split.near"}),
        CameraSpec("side", (6, 4), Intrinsics(3, 3, 2, 2), outputs={"rgb": "split.near"}),
    ]))
    r = Rows()
    pipe = RenderPipeline(world, {"split": r}, render_mask=np.array([True, False, True]))
    first, second = (np.array(mask) for mask in ([True, False, False], [False, True, True]))
    pipe.schedule("front", ["rgb"], first)
    pipe.schedule("front", ["depth"], second)
    pipe.schedule("side", ["rgb"], first)
    frame = pipe.observation("front", ["rgb", "depth"])
    assert r.calls == [({"front": {"rgb": "near", "depth": "near"}}, [True, False, True]),
                       ({"side": {"rgb": "near"}}, [True, False, False])]
    np.testing.assert_array_equal(frame["rgb"][:, 0, 0, 0], (1, 0, 0))
    np.testing.assert_array_equal(frame["depth"][:, 0, 0], (np.nan, np.nan, 1))
    pipe.schedule("front", ["rgb"], second)
    np.testing.assert_array_equal(pipe.observation("front", ["rgb"])["rgb"][:, 0, 0, 0], (1, 0, 3))
    np.testing.assert_array_equal(frame["rgb"][:, 0, 0, 0], (1, 0, 0))


@pytest.mark.parametrize('rgb, depth', [([0, 1], [1, 2]), ([0, 1, 2], [0]), ([0, 1, 2], [0, 1, 2])])
def test_camera_passes_share_draws_over_overlapping_masks(rgb, depth):
    draws = []

    class CountingRenderer(Recorder):
        def render(self, requests, mask=None):
            rows = np.arange(3) if mask is None else np.flatnonzero(mask)
            for name, outputs in requests.items():
                draws.extend((name, variant, row) for variant in set(outputs.values()) for row in rows)
            return {name: {key: np.full((len(rows), 4, 6, 3) if key == 'rgb' else (len(rows), 4, 6),
                                        1, np.uint8 if key == 'rgb' else np.float32)
                           for key in outputs} for name, outputs in requests.items()}

    def cam(name):
        return CameraSpec(name, (6, 4), Intrinsics(3, 3, 2, 2), outputs={'rgb': 'split.near', 'depth': 'split.near'})

    world = EmptyWorld(SceneSpec(.02, cameras=[cam('front'), cam('side')]))
    r = CountingRenderer()
    pipe = RenderPipeline(world, {'split': r})
    pipe.schedule('front', ['rgb'], np.isin(np.arange(3), rgb))
    pipe.schedule('front', ['depth'], np.isin(np.arange(3), depth))
    pipe.schedule('side', ['rgb'], np.array([False, True, False]))
    frame = pipe.observation('front', ['rgb', 'depth'])
    assert sorted(draws) == [('front', 'near', i) for i in sorted(set(rgb + depth))] + [('side', 'near', 1)]
    np.testing.assert_array_equal(frame['rgb'][:, 0, 0, 0], np.isin(np.arange(3), rgb))
    np.testing.assert_array_equal(np.isfinite(frame['depth'][:, 0, 0]), np.isin(np.arange(3), depth))


@pytest.mark.parametrize("mask", [[True, False, True], [False, False, False]])
def test_dense_render_mask_rows_have_distinct_sentinels(mask):
    class MaskedRenderer(Recorder):
        capabilities = RenderCapabilities(outputs=frozenset({"rgb", "depth", "normals"}) | SEG_OUTPUTS,
                                          seg_levels=frozenset({"entity", "link", "visual"}))

        def render(self, requests, mask=None):
            assert mask.any()
            assert requests["camera"].keys() & SEG_OUTPUTS == {"seg_visual"}
            n = int(mask.sum())
            return {"camera": {"rgb": np.full((n, 4, 6, 3), 42, np.uint8),
                               "depth": np.full((n, 4, 6), np.inf, np.float32),
                               "normals": np.ones((n, 4, 6, 3), np.float32),
                               "seg_visual": np.zeros((n, 4, 6), np.int32)}}

    outputs = dict.fromkeys(("rgb", "depth", "normals", *sorted(SEG_OUTPUTS), "rgb_debug"))
    outputs["rgb_debug"] = "overlay"
    world = EmptyWorld(SceneSpec(.1, cameras=[CameraSpec("camera", (6, 4), Intrinsics(3, 3, 2, 2), outputs=outputs)]))
    world._compiled = True
    pipeline = RenderPipeline(world, {"split": MaskedRenderer()}, render_mask=mask)
    pipeline.schedule("camera", outputs)
    frames = pipeline.observation("camera", outputs)
    mask = np.asarray(mask)
    assert np.all(frames["rgb"][mask] == 42) and np.all(frames["rgb"][~mask] == 0)
    assert np.all(frames["rgb_debug"][mask] == 42) and np.all(frames["rgb_debug"][~mask] == 0)
    assert np.isposinf(frames["depth"][mask]).all() and np.isnan(frames["depth"][~mask]).all()
    assert np.all(frames["normals"][mask] == 1) and np.isnan(frames["normals"][~mask]).all()
    for output in SEG_OUTPUTS:
        assert frames[output].dtype == np.int32
        assert np.all(frames[output][mask] == 0) and np.all(frames[output][~mask] == -1)
    for output in outputs:
        assert pipeline.output_metadata("camera", output)["render_env_ids"] == np.flatnonzero(mask).tolist()
    assert pipeline.segmentation_labels("camera", "link") == {0: "background"}


def test_splat_routes_require_splat_rgb_and_annotate_geometry_fallback():
    from unienv_sim import SplatSpec

    rigid = RenderCapabilities(renderers=("rigid",), outputs=frozenset({"rgb", "depth"}) | SEG_OUTPUTS,
                               seg_levels=frozenset({"entity", "link", "visual"}))
    color = RenderCapabilities(renderers=("cloud",), outputs=frozenset({"rgb", "depth"}),
                               splat_outputs=frozenset({"rgb"}))
    camera = CameraSpec("cam", (6, 4), Intrinsics(3, 3, 3, 2), outputs={"rgb": "render.cloud", "depth": "render.rigid",
                                                           **dict.fromkeys(SEG_OUTPUTS, "render.rigid")})
    scene = SceneSpec(.1, cameras=[camera], splats=[SplatSpec("cloud", "unused.ply")])
    # The second variant can draw splats in RGB too, but its explicit geometry
    # pass excludes splats (e.g. Blender Cycles colour + EEVEE depth).
    separate = replace(color, renderers=("separate",))
    caps = {"render": replace(rigid, renderers=("rigid", "cloud", "separate"),
                              variants={"rigid": rigid, "cloud": color, "separate": separate})}

    def build(cam):
        world = EmptyWorld(replace(scene, cameras=[cam]))
        world._compiled = True
        return RenderPipeline(world, {"render": Recorder()}, capabilities=caps)

    pipe = build(camera)
    pipe.world._scene_values = pipe.world.sampler.sample("build").values
    pipe._record_output_decisions()
    rgb = pipe.output_metadata("cam", "rgb")
    assert rgb["includes_splats"] is True
    assert not any(row["feature"] == "splats.coverage" for row in rgb["fallbacks"])
    split = build(replace(camera, outputs={"rgb": "render.cloud", "depth": "render.separate"}))
    assert split.output_metadata("cam", "depth")["includes_splats"] is False
    for output in {"depth"} | SEG_OUTPUTS:
        metadata = pipe.output_metadata("cam", output)
        assert metadata["includes_splats"] is False
        item, = [row for row in metadata["fallbacks"] if row["feature"] == "splats.coverage"]
        assert item["category"] == "dropped" and item["subject_id"] == "splat/cloud"
        assert f"camera/cam/{output}" in item["outputs"] and "camera/cam/rgb" not in item["outputs"]
    with pytest.raises(ValueError, match="splats needed"):
        build(replace(camera, outputs={"rgb": "render.rigid"}))
    with pytest.raises(ValueError, match="needs a separate rigid-only route"):
        build(replace(camera, outputs={"rgb": "render.cloud", "depth": "render.cloud"}))
    with pytest.raises(ValueError, match="overlay needs depth that sees the splats"):
        build(replace(camera, outputs={**camera.outputs, "rgb_debug": "overlay"}))


def test_splat_variants_can_route_rigid_segmentation_unless_explicitly_unsupported():
    from unienv_sim import SplatSpec

    cloud = RenderCapabilities(renderers=("cloud", "geometry"), outputs=frozenset({"rgb", "seg_link"}),
                               seg_levels=frozenset({"link"}), splat_outputs=frozenset({"rgb"}))
    camera = CameraSpec("cam", (6, 4), Intrinsics(3, 3, 3, 2),
                        outputs={"rgb": "render.cloud", "seg_link": "render.geometry"})

    def build(cam, caps):
        world = EmptyWorld(SceneSpec(.1, cameras=[cam], splats=[SplatSpec("cloud", "unused.ply")]))
        world._compiled = True
        return RenderPipeline(world, {"render": Recorder()}, capabilities={"render": caps})

    pipeline = build(camera, cloud)
    assert pipeline.output_metadata("cam", "rgb")["includes_splats"] is True
    assert pipeline.output_metadata("cam", "seg_link")["includes_splats"] is False
    with pytest.raises(ValueError, match="needs a separate rigid-only route"):
        build(replace(camera, outputs={**camera.outputs, "seg_link": "render.cloud"}), cloud)
    strict = replace(cloud, rigid_segmentation_with_splats=False)
    with pytest.raises(ValueError, match="cannot label splats"):
        build(camera, replace(cloud, variants={"geometry": strict}))


def test_class_route_does_not_steal_link_output_of_another_variant():
    class SegmentationRecorder(Recorder):
        capabilities = RenderCapabilities(renderers=("near", "far"), outputs=SEG_OUTPUTS,
                                          seg_levels=frozenset({"entity", "link", "visual"}))

        def render(self, requests, mask=None):
            self.calls.append(requests)
            return {camera: {key: np.zeros((3, 4, 6), np.int32) for key in keys}
                    for camera, keys in requests.items()}

    scene = SceneSpec(.1, cameras=[CameraSpec("cam", (6, 4), Intrinsics(3, 3, 3, 2),
                            outputs={"seg_link": "draw.near", "seg_class": "draw.far"})])
    world = EmptyWorld(scene)
    world._compiled = True
    renderer = SegmentationRecorder()
    pipe = RenderPipeline(world, {"draw": renderer})
    assert set(pipe.render(["cam"])["cam"]) == {"seg_link", "seg_class"}
    assert renderer.calls == [{"cam": {"seg_link": "near"}}, {"cam": {"seg_link": "far"}}]
    assert len(renderer.syncs) == 1
    assert pipe.output_metadata("cam", "seg_link")["renderer"] == "draw.near"
    assert pipe.output_metadata("cam", "seg_class")["renderer"] == "draw.far"


def test_class_requires_link_or_finer_capability():
    caps = RenderCapabilities(outputs=SEG_OUTPUTS, seg_levels=frozenset({"entity"}))
    camera = CameraSpec("cam", (6, 4), Intrinsics(3, 3, 3, 2), outputs={"seg_class": None})
    with pytest.raises(ValueError, match="seg_class needs link or finer"):
        RenderPipeline(EmptyWorld(SceneSpec(.1, cameras=[camera])), {"render": Recorder()},
                       capabilities={"render": caps})


@pytest.mark.parametrize("values", [dict(f_stop=1.), dict(focus_distance=.2), dict(exposure_ev100=True),
                                    dict(exposure_ev100=np.nan), dict(f_stop=0, focus_distance=.1),
                                    dict(f_stop=2., focus_distance=-1.)])
def test_camera_optics_reject_invalid_overrides(values):
    from unienv_sim import CameraOptics

    with pytest.raises(ValueError, match="Camera"):
        CameraOptics(**values)


def test_camera_optics_refuses_unsupported_rgb_route():
    from unienv_sim import CameraOptics, UnsupportedError

    capable = replace(Recorder.capabilities, camera_optics={"focus", "exposure"})
    limited = replace(Recorder.capabilities, camera_optics={"exposure"}, variants={"far": capable})
    spec = CameraSpec("cam", (6, 4), Intrinsics(4, 4, 3, 2), optics=CameraOptics(0., 1., 2.))

    class Renderer(Recorder):
        def build(self, scene, sample, physics_assets, visual_assets, roles):
            pass

    def create(camera):
        world = EmptyWorld(SceneSpec(.1, cameras=[camera]))
        world.render_pipeline = RenderPipeline(world, {"draw": Renderer()}, capabilities={"draw": limited},
                                               assets={"draw": ({}, {})})
        return world

    with pytest.raises(UnsupportedError, match=r"draw.near lacks focus.*draw.far"):
        create(spec)
    with pytest.raises(UnsupportedError, match="no RGB output"):
        create(replace(spec, outputs={"depth": None}))
    world = create(replace(spec, optics=CameraOptics(-1.)))
    world.reload()
    world.after_reload()
    with pytest.raises(UnsupportedError, match=r"draw.near lacks focus.*draw.far"):
        world.render_pipeline.set_camera_optics("cam", f_stop=2., focus_distance=.5)
    assert world.render_pipeline.camera_optics("cam") == CameraOptics(-1.)


@pytest.mark.parametrize("retain", [True, False])
def test_camera_optics_shared_runtime_and_recording(retain):
    from unienv_sim import CameraOptics
    from unienv_sim.scene.sample import camera_optics_from_row

    class OpticsRenderer(Recorder):
        capabilities = replace(Recorder.capabilities, camera_optics={"focus", "exposure"})

        def build(self, scene, sample, physics_assets, visual_assets, roles):
            self.initial = sample.values["cam"]["optics"]

        def update_scene(self, sample, mask=None):
            self.last = [camera_optics_from_row(row) for row in sample.values["cam"]["optics"]]

    original, edited = CameraOptics(0.), CameraOptics(-1., 2., .5)
    camera = CameraSpec("cam", (6, 4), Intrinsics(4, 4, 3, 2), runtime_control=retain,
                        optics=original, outputs={"rgb": "draw.far", "depth": "depth.near"})
    scene = SceneSpec(.1, cameras=[camera])
    assert SceneSpec.from_dict(scene.to_dict()).cameras[0].optics == original
    draw, depth = OpticsRenderer(), OpticsRenderer()
    depth.capabilities = Recorder.capabilities
    world = EmptyWorld(scene)
    world.render_pipeline = pipe = RenderPipeline(world, {"draw": draw, "depth": depth},
                                                  assets={name: ({}, {}) for name in ("draw", "depth")})
    world.reload()
    world.after_reload()
    assert pipe.camera_optics("cam") == original == camera_optics_from_row(draw.initial[0])
    assert "optics" in world.record_state_space().spaces["render"].spaces
    pipe.set_camera_optics("cam", exposure_ev100=-1.)
    pipe.set_camera_optics("cam", f_stop=2., focus_distance=.5)
    pipe.render(["cam"])
    assert draw.last == [edited] * 3
    assert not hasattr(depth, "last")
    packet = world.record_state()
    pipe.set_camera_optics("cam", exposure_ev100=None, f_stop=None, focus_distance=None)
    assert pipe.camera_optics("cam") == CameraOptics()
    mask = [True, False, False]
    with pytest.raises(ValueError, match="shared"):
        world.write_record_state(packet, mask=mask)
    assert pipe.camera_optics("cam") == CameraOptics()
    world.write_record_state(packet)
    assert pipe.camera_optics("cam") == edited
    world.write_record_state(packet, mask=mask)  # Unchanged shared value is safe.
    invalid = pipe.render_state()
    invalid["cameras"]["cam"][:, 0] = 5.
    invalid["optics"]["cam"][1, 1] += 1.
    with pytest.raises(ValueError, match="shared"):
        pipe.write_render_state(invalid)
    np.testing.assert_array_equal(pipe.camera_pose("cam")[:, 0], 0.)
    world.reset(mask=mask)
    assert pipe.camera_optics("cam") == edited
    world.reset()
    assert pipe.camera_optics("cam") == (edited if retain else original)


def test_runtime_camera_routes_and_depth_tested_overlay():
    class PosedRenderer(Recorder):
        def build(self, scene, sample, physics_assets, visual_assets, roles):
            self.pose = sample.values["cam"]["pose"].copy()

        def update_scene(self, sample, mask=None):
            self.pose[mask if mask is not None else slice(None)] = sample.values["cam"]["pose"]

        def render(self, requests, mask=None):
            data = super().render(requests, mask)
            if "depth" in data["cam"]:
                # Middle row's foreground occludes the point; others see it.
                data["cam"]["depth"][:] = np.inf
                data["cam"]["depth"][1] = .5
            return data

    spec = CameraSpec("cam", (6, 4), Intrinsics(4, 4, 3, 2),
                      outputs={"rgb": "rgb.far", "depth": "depth.near", "rgb_debug": "overlay"})
    world = EmptyWorld(SceneSpec(.1, cameras=[spec]))
    world.viz.subscribe()
    rgb, depth = PosedRenderer(), PosedRenderer()
    world.render_pipeline = pipe = RenderPipeline(world, {"rgb": rgb, "depth": depth},
                                                  assets={name: ({}, {}) for name in ("rgb", "depth")})
    world.reload()
    world.after_reload()
    world.viz.points([[0, 0, 2]], size=.6, persistent=True)
    before = pipe.render(["cam"])["cam"]["rgb_debug"]
    assert before[0, 2, 3, 1] and not before[1].any() and before[2, 2, 3, 1]
    pipe.set_camera_pose("cam", (1., 0, 0, 1, 0, 0, 0), [True, False, False])
    after = pipe.render(["cam"])["cam"]["rgb_debug"]
    assert after[0, 2, 1, 1] and not after[0, 2, 3, 1] and not after[1].any()
    np.testing.assert_array_equal(after[2], before[2])
    for renderer in (rgb, depth):
        np.testing.assert_array_equal(renderer.pose[:, 0], [1, 0, 0])
    world.reset(mask=[True, False, False])
    np.testing.assert_array_equal(pipe.camera_pose("cam")[:, 0], 0)
    np.testing.assert_array_equal(pipe.render(["cam"])["cam"]["rgb_debug"], before)


def test_runtime_render_sources_seeded_and_recorded(tmp_path):
    from unienv_sim import DomeLight, Lighting, RectLight, SpotLight, Uniform
    from unienv_sim.world.capabilities import LightingCapabilities
    from unienv_sim.world.lighting import direction

    texture = tmp_path / "dome.npy"
    image = np.zeros((8, 16, 3), dtype=np.float32)
    image[3, 8] = 30
    np.save(texture, image)
    scene = SceneSpec(.1, cameras=[CameraSpec("cam", (6, 4), Intrinsics(4, 4, 3, 2), outputs={"rgb": None})],
                      lighting=Lighting(dome=DomeLight(texture=str(texture), visible=False),
                                        lights=[RectLight("panel", power=100., runtime_control=True)]))

    class LightRenderer(Recorder):
        capabilities = replace(Recorder.capabilities, lighting=LightingCapabilities(
            lights=frozenset({"distant", "spot"}), per_env=frozenset({"lights", "dome"})))

        def build(self, scene, sample, physics_assets, visual_assets, roles):
            self.update_render_lighting(sample)

        def update_render_lighting(self, sample):
            self.rigs = self._lighting_plans["near"].batch(sample)

        def update_scene(self, sample, mask=None):
            pass

    def make():
        world, renderer = EmptyWorld(scene), LightRenderer()
        world.render_pipeline = RenderPipeline(world, {"draw": renderer}, assets={"draw": ({}, {})})
        world.reload()
        world.after_reload()
        return world, renderer

    w, renderer = make()
    p = w.render_pipeline
    other, _ = make()
    q = other.render_pipeline
    initial_key = renderer.rigs[0].lights[1]
    p.set_light("panel", power=Uniform(50, 500), mask=[True, False, True])
    p.set_light("panel", power=Uniform(50, 500), mask=[False, True, False])
    q.set_light("panel", power=Uniform(50, 500))
    np.testing.assert_array_equal(p.light("panel")["power"], q.light("panel")["power"])
    with pytest.raises(ValueError, match="No renderer draws light"):
        p.set_light("unknown", power=10.)
    with pytest.raises(ValueError, match="has no field"):
        p.set_light("panel", illuminance=100.)
    p.set_dome(rotation=np.pi/2, intensity=2., color=(.5, 1., 1.))
    p.render(["cam"])
    for rig, power in zip(renderer.rigs, p.light("panel")["power"]):
        panel, key = rig.lights
        assert isinstance(panel, SpotLight) and panel.power == power
        assert panel.cone_angle == 90
        x, y, z = direction(initial_key.pose)
        np.testing.assert_allclose(direction(key.pose), [-y, x, z], atol=1e-12)
        np.testing.assert_allclose(np.array(key.color)*key.illuminance,
                                   np.array(initial_key.color)*initial_key.illuminance*[1, 2, 2])
    snapshot = w.record_state()
    w.reload()
    w.after_reload()
    assert p.render_state()["options"]["0"]["dome"]["rotation"][0] == 0.
    np.testing.assert_array_equal(p.light("panel")["power"], q.light("panel")["power"])
    w.write_record_state(snapshot, mask=[False, True, False])
    np.testing.assert_allclose(p.render_state()["options"]["0"]["dome"]["rotation"], [0., np.pi/2, 0.])
    p.set_dome(intensity=3.)
    p.render(["cam"])
    mask = [False, True, False]
    w.reload(mask=mask)
    w.after_reload(mask=mask)
    p.render(["cam"])
    np.testing.assert_allclose([rig.dome.intensity for rig in renderer.rigs], [3., 1., 3.])
    np.testing.assert_array_equal(p.light("panel")["power"], q.light("panel")["power"])


def test_output_metadata_keeps_renderer_lighting_and_reports_only_rendered_rows():
    from unienv_sim import DistantLight, Lighting
    from unienv_sim.world.capabilities import LightingCapabilities

    class RendererWithProvenance(Recorder):
        capabilities = replace(Recorder.capabilities, lighting=LightingCapabilities(per_env=frozenset({"lights"})))

        def build(self, *args):
            pass

        def output_metadata(self, camera, output, renderer):
            return {"lighting": {"consumer": "host.near"}}

    camera = CameraSpec("cam", (6, 4), Intrinsics(4, 4, 3, 2),
                        outputs={"rgb": "local.near", "depth": "split.near", "rgb_debug": "overlay"})
    lighting = Lighting(dome=None, lights=[DistantLight("sun", illuminance=100., runtime_control=True)])
    world = EmptyWorld(SceneSpec(.1, cameras=[camera], lighting=lighting))
    world.output_metadata = RendererWithProvenance().output_metadata
    caps = RendererWithProvenance.capabilities
    world.render_pipeline = pipe = RenderPipeline(world, {"local": world, "split": RendererWithProvenance()},
                                                  capabilities={"local": caps, "split": caps},
                                                  render_mask=[False, True, True], assets={"split": ({}, {})})
    world.reload()
    world.after_reload()
    pipe.set_light("sun", illuminance=300., mask=[False, False, True])
    mask = [True, False, True]
    rgb = pipe.output_metadata("cam", "rgb", mask=mask)
    assert rgb["lighting"] == {"consumer": "host.near"}
    assert any(item["subject_id"] == "light/sun" for item in rgb["fallbacks"])
    assert all(item in world.build_report()["fallbacks"] for item in rgb["fallbacks"])
    assert [entry["env_ids"] for entry in rgb["lighting_dispositions"]] == [[0], [2]]
    overlay = pipe.output_metadata("cam", "rgb_debug", mask=mask)
    assert overlay["render_env_ids"] == [2]
    entry, = overlay["lighting_dispositions"]
    assert entry["env_ids"] == [2] and entry["applied"]["lights"][0]["illuminance"] == 300.
    assert pipe.output_metadata("cam", "rgb_debug", mask=[True, False, False])["lighting_dispositions"] == []
    assert "lighting_dispositions" not in pipe.output_metadata("cam", "rgb", include_runtime=False)


def test_runtime_light_addressed_in_every_selected_option():
    from unienv_sim import Alternative, Alternatives, DistantLight, Lighting
    from unienv_sim.world.capabilities import LightingCapabilities

    class RigRenderer(Recorder):
        capabilities = replace(Recorder.capabilities, lighting=LightingCapabilities(per_env=frozenset({"lights"})))

        def build(self, scene, sample, physics_assets, visual_assets, roles):
            self.update_render_lighting(sample)

        def update_render_lighting(self, sample):
            self.rigs = self._lighting_plans["near"].batch(sample)

    scene = SceneSpec(.1, cameras=[
        CameraSpec(name, (6, 4), Intrinsics(4, 4, 3, 2), outputs={"rgb": f"{name}.near"}) for name in ("a", "b")],
        lighting=Alternatives(Alternative(10, Lighting(dome=None, lights=[DistantLight("sun", illuminance=100.)])),
                              Alternative(0, Lighting(dome=None, lights=[DistantLight("sun", illuminance=200.)])),
                              overrides={"b.near": 0}))
    world = EmptyWorld(scene)
    a, b = RigRenderer(), RigRenderer()
    world.render_pipeline = pipe = RenderPipeline(world, {"a": a, "b": b},
                                                  assets={name: ({}, {}) for name in ("a", "b")})
    world.reload()
    world.after_reload()
    assert pipe.light("sun")["0"]["illuminance"][0] == 100.
    assert pipe.light("sun")["1"]["illuminance"][0] == 200.
    pipe.set_light("sun", illuminance=300.)
    pipe.render(["a"])
    assert b.rigs[0].lights[0].illuminance == 200.  # no render yet
    pipe.render(["b"])
    assert a.rigs[0].lights[0].illuminance == b.rigs[0].lights[0].illuminance == 300.
    np.testing.assert_array_equal(pipe.light("sun")["illuminance"], 300.)


@pytest.mark.parametrize("masked_reload", [False, True])
def test_runtime_edits_follow_routed_instances_of_one_backend(masked_reload):
    from unienv_sim import (
        Alternative,
        Alternatives,
        DistantLight,
        DomeLight,
        Lighting,
        Uniform,
    )
    from unienv_sim.world.capabilities import LightingCapabilities

    class RoutedRenderer(Recorder):
        capabilities = replace(Recorder.capabilities, lighting=LightingCapabilities(
            per_env=frozenset({"lights", "dome"})))

        def __init__(self, variant):
            super().__init__()
            self.variant = variant
            self.events = []
            self.poses = {}

        def build(self, scene, sample, physics_assets, visual_assets, roles):
            self.events.append("build")
            self.update_render_lighting(sample)
            self.update_scene(sample)

        def update_render_lighting(self, sample):
            self.events.append("lighting")
            self.rigs = self._lighting_plans[self.variant].batch(sample)

        def update_scene(self, sample, mask=None):
            cameras = {name: fields["pose"] for name, fields in sample.values.items()
                       if self._render_routes.get(name) and "pose" in fields}
            self.events.append(tuple(sorted(cameras)))
            for name, pose in cameras.items():
                if mask is None:
                    self.poses[name] = pose.copy()
                else:
                    self.poses[name][mask] = pose

        def sync(self, state, mask=None):
            self.events.append("sync")
            super().sync(state, mask)

    dome = DomeLight(visible=False, runtime_control=True)
    lighting = Lighting(dome=dome, lights=[DistantLight("sun", illuminance=100., runtime_control=True)])
    if masked_reload:
        # Only the near renderer has structural lighting variation, so the
        # masked reload rebuilds that instance and not its far sibling.
        near_lighting = replace(lighting, lights=[*lighting.lights, DistantLight("fill", illuminance=Uniform(20., 50.))])
        lighting = Alternatives(Alternative(10, lighting), Alternative(0, near_lighting),
                                overrides={"draw.near": 0})
    cameras = [CameraSpec(name, (6, 4), Intrinsics(4, 4, 3, 2), outputs=outputs, runtime_control=True)
               for name, outputs in [("shared", {"rgb": "draw.near", "depth": "draw.far"}),
                                     ("near", {"rgb": "draw.near"}), ("far", {"rgb": "draw.far"})]]
    world = EmptyWorld(SceneSpec(.1, cameras=cameras, lighting=lighting))
    near, far = RoutedRenderer("near"), RoutedRenderer("far")
    world.render_pipeline = pipe = RenderPipeline(
        world, {"draw": near}, assets={"draw": ({}, {})}, extra_render_assets={far: ({}, {})},
        routed_renderers={("draw", "near"): near, ("draw", "far"): far})
    world.reload()
    world.after_reload()
    for renderer in (near, far):
        renderer.events.clear()

    pipe.set_camera_pose("shared", (1., 0, 0, 1, 0, 0, 0), mask=[True, False, False])
    pipe.set_camera_pose("near", (2., 0, 0, 1, 0, 0, 0))
    pipe.set_light("sun", illuminance=300.)
    pipe.set_dome(intensity=3.)

    if masked_reload:
        mask = [False, True, False]
        world.reload(seed=42, mask=mask)
        world.after_reload(mask=mask)
        assert near.events == ["build", "lighting", ("near", "shared")]
        # The far renderer got only the masked scene update, not deferred lighting.
        assert far.events == [("far", "shared")]
        near.events.clear()
        far.events.clear()

    pipe.render(["near"])
    assert near.events == (["sync"] if masked_reload else ["lighting", ("near", "shared"), "sync"])
    assert not far.events
    assert far.rigs[0].lights[0].illuminance == 100.
    assert far.rigs[0].dome.intensity == 1.
    np.testing.assert_array_equal(far.poses["shared"][:, 0], 0.)

    pipe.render(["far"])
    assert far.events == ["lighting", ("shared",), "sync"]
    for renderer in (near, far):
        np.testing.assert_array_equal(renderer.poses["shared"][:, 0], [1., 0., 0.])
        assert all(rig.lights[0].illuminance == 300. and rig.dome.intensity == 3. for rig in renderer.rigs)
    np.testing.assert_array_equal(near.poses["near"][:, 0], 2.)
    assert "near" not in far.poses


def test_routed_renderer_snapshots_are_shared_per_batch_mask():
    class SnapshotWorld(EmptyWorld, Recorder):
        def __init__(self, scene):
            EmptyWorld.__init__(self, scene)
            Recorder.__init__(self)
            self.state_rows = []

        def state(self, mask=None):
            self.state_rows.append(self.env_ids(mask).tolist())
            return {}

    cameras = [CameraSpec(name, (6, 4), Intrinsics(4, 4, 3, 2), outputs={"rgb": route})
               for name, route in [("fused", "physics.near"), ("fused_extra", "physics.far"),
                                   ("split", "draw.near"), ("split_extra", "draw.far")]]
    world = SnapshotWorld(SceneSpec(.1, cameras=cameras))
    fused_extra, split, split_extra = Recorder(), Recorder(), Recorder()
    pipe = RenderPipeline(world, {"physics": world, "draw": split},
                          capabilities=dict.fromkeys(("physics", "draw"), Recorder.capabilities),
                          render_mask=np.array([True, False, True]), routed_renderers={
                              ("physics", "far"): fused_extra, ("draw", "far"): split_extra})
    frames, _ = pipe._render({camera.name: ("rgb",) for camera in cameras}, mask=None)
    assert world.state_rows == [[0, 1, 2], [0, 2]]
    assert not world.syncs and fused_extra.syncs == [None]
    for renderer in (split, split_extra):
        np.testing.assert_array_equal(renderer.syncs, [[True, False, True]])
    assert {name: outputs["rgb"].shape[0] for name, outputs in frames.items()} == {
        "fused": 3, "fused_extra": 3, "split": 2, "split_extra": 2,
    }


def test_frozen_scene_parses_repeated_path_once_per_freeze(monkeypatch):
    from pathlib import Path

    from unienv_sim import Asset, ObjectSpec
    from unienv_sim.world._asset_plan import _assets, _sources

    filename = str(Path(__file__).resolve().parents[3] / 'examples/assets/cube.urdf')
    first = Asset.load(filename)
    count = []

    def load(path):
        count.append(path)
        return first

    monkeypatch.setattr(Asset, 'load', load)
    scene = SceneSpec(.02, objects=[ObjectSpec(name, filename, fixed=True) for name in ('a', 'b')])
    handles = _assets(_sources(scene), 'reference', 'physics')
    assert count == [filename]
    assert handles['a'] is handles['b']
    _sources(scene)
    assert count == [filename, filename]


@pytest.mark.parametrize('independent', [False, True])
def test_dense_output_adopts_only_independent_owned_results(independent):
    class ResultRenderer(Recorder):
        independent_render_outputs = independent
        frame = np.zeros((3, 4, 6, 3), np.uint8)
        count = 0

        def render(self, requests, mask=None):
            self.count += 1
            if independent:
                self.frame = np.empty_like(self.frame)
            self.frame.fill(self.count)
            return {'camera': {'rgb': self.frame}}

    camera = CameraSpec('camera', (6, 4), Intrinsics(3, 3, 2, 2), outputs={'rgb': 'split.near'})
    world = EmptyWorld(SceneSpec(.02, cameras=[camera]))
    r = ResultRenderer()
    pipe = RenderPipeline(world, {'split': r})
    pipe.schedule('camera', ['rgb'])
    original = pipe.observation('camera', ['rgb'])['rgb']
    assert np.shares_memory(original, r.frame) == independent
    pipe.schedule('camera', ['rgb'])
    assert np.all(pipe.observation('camera', ['rgb'])['rgb'] == 2)
    assert np.all(original == 1)


def test_exact_size_render_buffer_check_follows_ownership():
    from unienv_sim.world.pipeline import _owns_render_buffer

    attachment = np.empty(48, dtype=np.uint8)
    assert _owns_render_buffer(np.frombuffer(attachment, dtype=np.float32).reshape(3, 4))
    assert not _owns_render_buffer(np.frombuffer(attachment, dtype=np.float32, count=6))
    shared_frame = bytearray(100)
    assert not _owns_render_buffer(np.frombuffer(memoryview(shared_frame)[4:52], dtype=np.float32).reshape(3, 4))


@pytest.mark.parametrize('key', ['fallback_items', 'fallbacks'])
def test_legacy_renderer_fallback_metadata_warns(key):
    class Legacy(Recorder):
        def output_metadata(self, *args):
            return {key: ['old format']}

    camera = CameraSpec('cam', (6, 4), Intrinsics(3, 3, 3, 2), outputs={'rgb': 'render'})
    world = EmptyWorld(SceneSpec(.1, cameras=[camera]))
    caps = RenderCapabilities(renderers=('default',), outputs=frozenset({'rgb'}))
    pipe = RenderPipeline(world, {'render': Legacy()}, capabilities={'render': caps})
    with pytest.warns(UserWarning, match=f"reserved '{key}'"):
        assert pipe.output_metadata('cam', 'rgb')['fallbacks'] == []


def test_sparse_camera_updates_keep_published_arrays_and_views():
    class Advancing(Recorder):
        def render(self, requests, mask=None):
            outputs = super().render(requests, mask)
            for values in outputs.values():
                values["rgb"].fill(len(self.calls))
            return outputs

    scene = SceneSpec(.1, cameras=[CameraSpec("a", (6, 4), Intrinsics(3, 3, 2, 2), outputs={"rgb": None})])
    pipeline = RenderPipeline(EmptyWorld(scene), {"stub": Advancing()}, default="stub")
    pipeline.schedule("a", ("rgb",))
    previous = pipeline.observation("a", ("rgb",))["rgb"]
    view = previous[1:2]
    pipeline.schedule("a", ("rgb",), [True, False, False])
    latest = pipeline.observation("a", ("rgb",))["rgb"]
    np.testing.assert_array_equal(latest[:, 0, 0, 0], [2, 1, 1])
    np.testing.assert_array_equal(previous, 1)
    middle = latest[1:2]
    del latest
    pipeline.schedule("a", ("rgb",), [False, True, False])
    np.testing.assert_array_equal(pipeline.observation("a", ("rgb",))["rgb"][:, 0, 0, 0], [2, 3, 1])
    np.testing.assert_array_equal(view, 1)
    np.testing.assert_array_equal(middle, 1)
    pipeline.schedule("a", ("rgb",), [False, False, True])
    np.testing.assert_array_equal(pipeline.observation("a", ("rgb",))["rgb"][:, 0, 0, 0], [2, 3, 4])


@pytest.mark.parametrize("hold", [lambda a: a.reshape(-1), lambda a: a.T[..., :1], memoryview, np.from_dlpack])
def test_sparse_camera_cache_tracks_lifetime_of_indirect_views(hold):
    scene = SceneSpec(.1, cameras=[CameraSpec("a", (6, 4), Intrinsics(3, 3, 2, 2), outputs={"rgb": None})])
    pipeline = RenderPipeline(EmptyWorld(scene), {"stub": Recorder()}, default="stub")
    pipeline.schedule("a", ["rgb"])
    published = pipeline.observation("a", ["rgb"])["rgb"]
    allocation = published.ctypes.data
    del published
    pipeline.schedule("a", ["rgb"], [True, False, False])
    first = pipeline.observation("a", ["rgb"])["rgb"]
    assert first.ctypes.data == allocation
    held = hold(first)
    first[0] = 10
    expected = np.array(held, copy=True)
    del first
    pipeline.schedule("a", ["rgb"], [True, False, False])
    latest = pipeline.observation("a", ["rgb"])["rgb"]
    assert latest.ctypes.data != allocation
    np.testing.assert_array_equal(np.asarray(held), expected)
    np.testing.assert_array_equal(latest, 0)


def test_read_only_owned_frame_is_copied_before_sparse_reuse():
    class ReadOnlyRenderer(Recorder):
        independent_render_outputs = True

        def render(self, requests, mask=None):
            frames = super().render(requests, mask)
            frames['a']['rgb'].flags.writeable = False
            return frames

    scene = SceneSpec(.1, cameras=[CameraSpec('a', (6, 4), Intrinsics(3, 3, 2, 2), outputs={'rgb': None})])
    pipeline = RenderPipeline(EmptyWorld(scene), {'stub': ReadOnlyRenderer()}, default='stub')
    pipeline.schedule('a', ['rgb'])
    published = pipeline.observation('a', ['rgb'])['rgb']
    assert published.flags.writeable
    allocation = published.ctypes.data
    del published
    pipeline.schedule('a', ['rgb'], [True, False, False])
    assert pipeline.observation('a', ['rgb'])['rgb'].ctypes.data == allocation


def test_splat_output_declarations_are_authoritative():
    for outputs in (None, frozenset({'rgb'})):
        original = RenderCapabilities(splat_outputs=outputs)
        assert original.draws_splats('rgb')
        changed = replace(original, splat_outputs=frozenset())
        assert not changed.draws_splats('rgb')
    enabled = replace(RenderCapabilities(), splat_outputs=None)
    assert enabled.draws_splats('rgb') and enabled.draws_splats('depth')
    narrowed = replace(enabled, outputs=frozenset({'rgb'}))
    assert narrowed.draws_splats('rgb') and not narrowed.draws_splats('depth')
    with pytest.raises(ValueError, match='subset of outputs'):
        RenderCapabilities(splat_outputs=frozenset({'normals'}))


@pytest.mark.parametrize('kinds', ['tendon_kinds', 'loop_closure_kinds'])
def test_physics_kind_declarations_distinguish_unrestricted_and_empty(kinds):
    enabled = replace(PhysicsCapabilities(), **{kinds: None})
    assert getattr(enabled, kinds) is None
    assert getattr(replace(enabled, **{kinds: {'test'}}), kinds) == frozenset({'test'})
    disabled = replace(enabled, **{kinds: frozenset()})
    assert getattr(disabled, kinds) == frozenset()


def test_initial_templates_cap_keeps_reference_and_row_zero():
    from types import SimpleNamespace

    world = SimpleNamespace(scene=SceneSpec(.02), batch_size=1024)
    # The reference equals row 1, which the normal stride would skip.
    joints = np.append(np.arange(world.batch_size), 1)[:, None]
    report = {}
    rows = [i for i, _ in SimWorld._initial_templates(world, report, joints=joints)]
    assert len(set(rows)) == len(rows) == report['initial_assignments_sampled'] == 256
    assert rows[-1] == 0 and 1 in rows
    assert report['initial_assignments_total'] == 1024
