"""Shared photometric targets and renderer-variant lighting provenance."""
import math
from contextlib import closing
from dataclasses import replace

import numpy as np
import pytest

from unienv_sim import (
    Alternative,
    Alternatives,
    Background,
    DistantLight,
    DomeLight,
    Lighting,
    ObjectSpec,
    PointLight,
    Pose,
    SceneSpec,
    SelectionError,
    SpotLight,
    Uniform,
    make_world,
)
from unienv_sim.plugins import get_backend
from unienv_sim.world.light_texture import linear_to_srgb
from unienv_sim.world.lighting import evaluate, saturation_luminance, spot_solid_angle

from .helpers import lighting_camera, physics_for_render
from .parity_evidence import claim
from .pytest_plugin import probed_variants
from .scenes import grey_card, host, initialize


@pytest.fixture
def variants(sim_backend):
    backend = get_backend(sim_backend)
    if not backend.render:
        pytest.skip("requires a renderer")
    caps = backend.render.capabilities
    return {v: caps.for_variant(v).lighting for v in probed_variants(caps) if "rgb" in caps.for_variant(v).outputs}


def _make_world(scene, backend, **kwargs):
    physics = physics_for_render(backend)
    return make_world(scene, physics=physics, render=backend, **kwargs)


def test_card_photometry(sim_backend, variants, tmp_path, record_property):
    # A 0.5-linear-albedo planar patch faces both lights at normal incidence.
    # The point is 1 m above the card: 4000*pi lm / (4*pi*1 m²) = 1000 lux.
    # The 12-byte absolute tolerance allows material BRDF differences (e.g.
    # Fresnel), native framebuffer quantization and path tracer noise. This
    # is not a tolerance on absolute radiometric accuracy at arbitrary pixels.
    ev, lux = 9., 1000.
    expected = float(255*linear_to_srgb(.5*lux/(math.pi*saturation_luminance(ev))))
    tolerance = 12.
    lights = {"distant": DistantLight("sun", illuminance=lux, angle=0., cast_shadows=False),
              "point": PointLight("bulb", pose=Pose((0, 0, 1.01)), power=4*math.pi*lux, cast_shadows=False)}
    observations, evidence = {}, []
    record_property("brightness", observations)
    for variant, caps in variants.items():
        consumer = f"{sim_backend}.{variant}"
        for kind, light in lights.items():
            if kind not in caps.lights:
                continue
            lighting = Lighting(lights=[light], dome=None, exposure_ev100=ev)
            scene = SceneSpec(.02, objects=[grey_card(tmp_path / "card.urdf")], cameras=[lighting_camera(consumer)], lighting=lighting)
            world = _make_world(scene, sim_backend)
            try:
                initialize(world)
                rgb = host(world.render_pipeline.render(["camera"])["camera"]["rgb"])
                metadata = world.render_pipeline.output_metadata("camera", "rgb")
                applied = [item for item in metadata["fallbacks"] if item["rule_id"] == "lighting.exposure"
                           and item["subject_id"] == f"light/{light.name}"]
                evidence.append(claim(consumer, f"lighting.{kind}", "mapped" if applied else "native"))
                measured = float(rgb[0, 30:34, 30:34].mean())
                observations.setdefault(consumer, {})[kind] = dict(pixel=measured, expected=expected,
                    ratio_to_expected=measured/expected, tolerance=tolerance)
            finally:
                world.close()
    if not observations:
        pytest.skip("no native distant or point lights")
    for consumer, kinds in observations.items():
        for kind, value in kinds.items():
            assert value["pixel"] == pytest.approx(expected, abs=tolerance), (consumer, kind, value)
    record_property("parity", evidence)



def test_spot_axis_and_cone(sim_backend, variants, tmp_path):
    tested = False
    card = grey_card(tmp_path / "spot-card.urdf")
    angle, lux = 40., 1000.
    for variant, caps in variants.items():
        if "spot" not in caps.lights:
            continue
        tested = True
        rgb = []
        for quat in ((1., 0., 0., 0.), (0., 1., 0., 0.)):
            light = SpotLight("spot", pose=Pose((0, 0, 1.01), quat), cone_angle=angle,
                              power=lux*spot_solid_angle(angle, 0.), cast_shadows=False)
            scene = SceneSpec(.02, objects=[card], cameras=[lighting_camera(f"{sim_backend}.{variant}")],
                              lighting=Lighting(lights=[light], dome=None))
            world = _make_world(scene, sim_backend)
            try:
                initialize(world)
                frame = host(world.render_pipeline.render(["camera"])["camera"]["rgb"])
                rgb.append(float(frame[0, 30:34, 30:34].mean()))
            finally:
                world.close()
        assert rgb[0] - rgb[1] > 70, (variant, rgb)
        expected = float(255*linear_to_srgb(.5*lux/(math.pi*saturation_luminance(9.))))
        assert rgb[0] == pytest.approx(expected, abs=12), (variant, rgb)
    if not tested:
        pytest.skip("no native spot lights")

def _ranked(path, **kwargs):
    sun = DistantLight("sun", illuminance=80000., angle=0., cast_shadows=False)
    fill = PointLight("fill", power=800., cast_shadows=False)
    return Alternatives(
        Alternative(100, Lighting(dome=DomeLight(texture=str(path)), lights=()), name="hdri"),
        Alternative(50, Lighting(background=Background(texture=str(path)), dome=None, lights=[sun, fill])),
        Alternative(0, Lighting(lights=[sun], dome=None)),
        **kwargs,
    )


def test_ranked_rigs_variants_and_pins(sim_backend, variants, tmp_path, record_property):
    # Small Radiance RGBE map with one high-radiance texel; enough to produce
    # an extracted key, without an external HDRI or optional image decoder.
    path = tmp_path / "studio.hdr"
    data = np.full((16, 32, 4), (32, 64, 128, 126), dtype=np.uint8)
    data[7, 16] = (248, 224, 200, 131)
    path.write_bytes(b"#?RADIANCE\nFORMAT=32-bit_rle_rgbe\n\n-Y 16 +X 32\n" + data.tobytes())
    lighting = _ranked(path)
    opts = lighting.options
    scene = SceneSpec(.02, objects=[grey_card(tmp_path / "card.urdf")], lighting=lighting,
                      cameras=[lighting_camera(f"{sim_backend}.{v}", v) for v in variants])
    record = {}
    record_property("lighting", record)
    for pinned in (False, True):
        # Consumer variant beats role-wide pin, which beats wildcard.
        if pinned:
            lighting = _ranked(path, overrides={"*": 50, f"{sim_backend}:render": 0,
                                                f"{sim_backend}.{next(iter(variants))}": "hdri"})
        world = _make_world(replace(scene, lighting=lighting), sim_backend)
        try:
            world.freeze_scene()
            by_consumer = world.render_pipeline.lighting_report()
            assert set(by_consumer) == {f"{sim_backend}.{v}" for v in variants}
            for i, (v, cap) in enumerate(variants.items()):
                consumer = f"{sim_backend}.{v}"
                items = [evaluate(o.value, cap, per_env=False, consumer=consumer) for o in opts]
                want = (0 if i == 0 else 2) if pinned else min(range(3), key=lambda j: (len({f.subject_id for f in items[j] if f.counted}), j))
                assert by_consumer[consumer].index == want
                assert list(by_consumer[consumer].fallbacks) == [replace(f, consumer=consumer) for f in items[want]]
                if not pinned and v == "filament":
                    # Native IBL can map its authored intensity but must not bake or reduce the HDRI.
                    assert by_consumer[consumer].option.name == "hdri"
                    assert all(f.category in {"exact", "mapped"} for f in by_consumer[consumer].fallbacks)
                if pinned:
                    assert by_consumer[consumer].reason.startswith("override ")
                record.setdefault(consumer, {})["pinned" if pinned else "standard"] = by_consumer[consumer].to_metadata()
            initialize(world)
            rgbs = world.render_pipeline.render(list(variants))
            for v in variants:
                assert rgbs[v]["rgb"].shape == (1, 64, 64, 3)
                assert world.render_pipeline.output_metadata(v, "rgb")["lighting"] == by_consumer[f"{sim_backend}.{v}"].to_metadata()
        finally:
            world.close()


def test_per_env_blocking_item(sim_backend, variants):
    for variant, caps in variants.items():
        blocked = next((part for part in ("lights", "dome", "background") if part not in caps.per_env), None)
        if blocked is None:
            continue
        # The alternatives resolver must reject based on declared semantics,
        # not on whether random draws happened to coincide on a particular seed.
        opts = {"lights": dict(lights=[DistantLight("sun", illuminance=Uniform(100., 500.))]),
                "dome": dict(dome=DomeLight(intensity=Uniform(1., 4.), visible=False)),
                "background": dict(background=Background(color=(1., 1., 1.), intensity=Uniform(8., 16.)))}
        alt = Alternatives(Alternative(0, replace(Lighting(lights=(), dome=None), **opts[blocked])))
        c = lighting_camera(f"{sim_backend}.{variant}")
        with pytest.raises(SelectionError, match=rf"per_env\.{blocked}"):
            _make_world(SceneSpec(.02, cameras=[c], lighting=alt), sim_backend, num_envs=2).freeze_scene()
        return
    pytest.skip("all lighting fields can vary per environment on every variant")


def test_per_env_sampled_light_reaches_native_rows(sim_backend, variants, tmp_path):
    card = grey_card(tmp_path / "batched-card.urdf")
    ev = 9.
    tested = False
    for variant, caps in variants.items():
        if "lights" not in caps.per_env or "distant" not in caps.lights:
            continue
        tested = True
        light = DistantLight("sun", illuminance=Uniform(500., 1300.), angle=0., cast_shadows=False)
        scene = SceneSpec(.02, objects=[card], cameras=[lighting_camera(f"{sim_backend}.{variant}")],
                          lighting=Lighting(dome=None, lights=[light], exposure_ev100=ev))
        world = _make_world(scene, sim_backend, num_envs=4, seed=28)
        try:
            initialize(world)
            mask = np.array([False, True, False, True])
            data = world.sampled_scene(mask).values["_lighting"]["options"]["0"]["lights"]["sun"]
            expected = 255*linear_to_srgb(.5*data["illuminance"]/(math.pi*saturation_luminance(ev)))
            rgb = host(world.render_pipeline.render(["camera"], mask)["camera"]["rgb"])
            np.testing.assert_allclose(rgb[:, 30:34, 30:34].mean(axis=(1, 2, 3)), expected, atol=12.)
        finally:
            world.close()
    if not tested:
        pytest.skip("renderer lights are shared or absent")


def test_direct_shadow_on_grey_card(sim_backend, variants, tmp_path):
    if "mujoco" not in get_backend(sim_backend).families:
        pytest.skip("MuJoCo-family shadow paths")
    card = grey_card(tmp_path / "shadow-card.urdf")
    from .scenes import asset

    block = ObjectSpec("occluder", asset("box.urdf"), fixed=True, pose=Pose((.20, 0., .21)))
    for variant, caps in variants.items():
        if not caps.shadows or (caps.shadow_lights is not None and "distant" not in caps.shadow_lights):
            continue
        measurements = []
        for enabled in (False, True):
            sun = DistantLight("sun", pose=Pose((.8, 0., .8), (np.cos(np.pi/8), 0., np.sin(np.pi/8), 0.)),
                               illuminance=2000., angle=0., cast_shadows=enabled)
            scene = SceneSpec(.02, objects=[card, block], cameras=[lighting_camera(f"{sim_backend}.{variant}")],
                              lighting=Lighting(dome=None, lights=[sun]))
            world = initialize(_make_world(scene, sim_backend))
            try:
                rgb = host(world.render_pipeline.render(["camera"])["camera"]["rgb"])
                measurements.append(float(rgb[0, 30:35, 30:35].mean()))
                report, = world.render_pipeline.output_metadata("camera", "rgb")["lighting_dispositions"]
                assert report["applied"]["lights"][0]["cast_shadows"] is enabled
            finally:
                world.close()
        unshadowed, shadowed = measurements
        assert shadowed < .8*unshadowed, (variant, measurements)


def test_hdr_reduction_reports_integrated_ambient_and_key(sim_backend, variants):
    if "mujoco" not in get_backend(sim_backend).families:
        pytest.skip("MuJoCo-family HDR fallback")
    from unienv_sim.errors import UnsupportedError
    from unienv_sim.world.light_texture import generated_texture
    from unienv_sim.world.lighting import direction

    h, w, y, x = 16, 32, 3, 17
    rgb = np.ones((h, w, 3), np.float32)
    rgb[y, x] = (500., 200., 75.)
    tex = generated_texture(rgb, exr=False)
    omega = (2*np.pi/w)*(np.cos(y*np.pi/h) - np.cos((y+1)*np.pi/h))
    mean = 1 + (rgb[y, x] - 1)*omega/(4*np.pi)
    lum = np.array([.2126, .7152, .0722])
    direct = rgb[y, x]*omega*(1 - (mean @ lum)/(rgb[y, x] @ lum))
    phi, theta = ((x+.5)/w-.5)*2*np.pi, (y+.5)*np.pi/h
    for variant, caps in variants.items():
        if "texture" in caps.dome:
            continue
        # A hidden dome uses only the cached reduction; its native light
        # writes don't need the visible-sky opt-in.
        dome = DomeLight(texture=tex, visible=False, intensity=12., cast_shadows=False)
        scene = SceneSpec(.02, cameras=[lighting_camera(f"{sim_backend}.{variant}")], lighting=Lighting(dome=dome, lights=()))
        world = initialize(_make_world(scene, sim_backend, num_envs=2))
        try:
            pipe = world.render_pipeline
            pipe.set_dome(mask=[False, True], rotation=np.pi/2, intensity=20.)
            pipe.render(["camera"])
            first, second = pipe.output_metadata("camera", "rgb")["lighting_dispositions"]
            for row, rotation, level in ((first, 0., 12.), (second, np.pi/2, 20.)):
                item, = (x for x in row["fallbacks"] if x["feature"] == "dome.texture")
                assert item["category"] == "baked" and item["action"] == "ambient+key"
                rig = row["applied"]
                np.testing.assert_allclose(rig["dome"]["color"], mean, rtol=2e-6)
                key, = rig["lights"]
                np.testing.assert_allclose(np.asarray(key["color"])*key["illuminance"], direct*level, rtol=2e-6)
                np.testing.assert_allclose(-direction(Pose(**key["pose"])),
                    [np.sin(theta)*np.cos(phi+rotation), np.sin(theta)*np.sin(phi+rotation), np.cos(theta)], atol=2e-6)
        finally:
            world.close()
        route = f"{sim_backend}.{variant}"
        if route in {"mujoco.gl", "mjwarp.raytrace"}:
            visible = replace(scene, lighting=replace(scene.lighting, dome=replace(dome, visible=True)))
            with closing(_make_world(visible, sim_backend)) as world:
                initialize(world)
                pipe = world.render_pipeline
                with pytest.raises(UnsupportedError, match="runtime_control=True"):
                    pipe.set_dome(rotation=np.pi/2)
                assert "rotation" not in pipe.render_state()["options"]["0"]["dome"]
                with pytest.raises(UnsupportedError, match="runtime_control=True"):
                    pipe.write_render_state({"options": {"0": {"dome": {"rotation": 0.}}}})
            # A horizontal camera sees the asymmetric map at the equator.
            sectors = np.zeros((16, 32, 3), np.float32)
            sectors[:, :8, 0] = sectors[:, 8:16, 1] = sectors[:, 16:24, 2] = sectors[:, 24:, :2] = 12.
            camera = replace(visible.cameras[0], pose=Pose((0., 0., 2.)))
            varying = replace(visible, cameras=[camera], lighting=replace(visible.lighting,
                              dome=replace(visible.lighting.dome, texture=generated_texture(sectors, exr=False),
                                           rotation=Uniform(0., 6.))))
            with pytest.warns(UserWarning, match="dome rotation resampling on masked reload"):
                world = _make_world(varying, sim_backend)
                initialize(world, seed=2)
            with closing(world):
                before = world.sampled_scene().values["_lighting"]["options"]["0"]["dome"]["rotation"].copy()
                frame0 = host(world.render_pipeline.render(["camera"])["camera"]["rgb"]).copy()
                world.reload(seed=5, mask=[True])
                world.reload_stage2()
                world.after_reload()
                after = world.sampled_scene().values["_lighting"]["options"]["0"]["dome"]["rotation"]
                assert not np.array_equal(after, before)
                frame1 = host(world.render_pipeline.render(["camera"])["camera"]["rgb"])
                assert not np.array_equal(frame1, frame0)
