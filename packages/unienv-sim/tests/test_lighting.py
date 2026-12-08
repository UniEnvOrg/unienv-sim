import json
import math
from dataclasses import replace

import numpy as np
import pytest
from unienv_sim import (
    Alternative,
    Alternatives,
    Background,
    CameraSpec,
    Choice,
    DiskLight,
    DistantLight,
    DomeLight,
    FallbackItem,
    Fixed,
    Gradient,
    Intrinsics,
    Lighting,
    Normal,
    PointLight,
    Pose,
    RectLight,
    SceneSpec,
    SelectionError,
    SpotLight,
    Uniform,
    choose,
    make_world,
)
from unienv_sim.scene.sample import SceneSampler
from unienv_sim.world.capabilities import LightingCapabilities
from unienv_sim.world.light_texture import (
    bake_gradient,
    generated_texture,
    linear_texture,
    reduce_texture,
)
from unienv_sim.world.lighting import (
    candela,
    direction,
    evaluate,
    resolve,
    spot_solid_angle,
    temperature_rgb,
)

LOOK = Lighting(lights=(), dome=None)
ITEM = FallbackItem("light.rect", "panel", "spot", category="approximated")
BLOCKING = FallbackItem("per_env.lights", "sun", "unsupported", category="refused")


def test_choose_override_and_lazy_native_first():
    visits = []

    def evaluate(value):
        visits.append(value)
        if value == 3:
            pytest.fail("lower-priority option must not be evaluated")
        return [ITEM] if value == 1 else []

    options = Alternatives(Alternative(100, 1, "top"), Alternative(-5, 3), Alternative(50, 2),
                           overrides={"mujoco.gl": "top", "mujoco:render": 50, "*": 100})
    got = choose(options, evaluate, consumer="mujoco.gl")
    assert got.index == 2 and visits == [1, 2] and got.considered == ((0, (replace(ITEM, consumer="mujoco.gl"),)), (2, ()))
    visits.clear()
    got = choose(options, evaluate, consumer="mujoco.gl", override_keys=("mujoco.gl", "mujoco:render", "*"))
    assert got.index == 0 and visits == [1]
    assert got.to_metadata() == {"option": "top", "priority": 100, "reason": "override 'mujoco.gl'",
                                 "fallbacks": [str(ITEM)]}


def test_choose_rank_and_ineligible():
    opts = (Alternative(100, [BLOCKING]), Alternative(50, [ITEM, replace(ITEM, subject="fill", subject_id="fill")]),
            Alternative(20, [ITEM]), Alternative(0, [ITEM]))
    for rule, want in (("priority", 50), ("fewest_fallbacks", 20)):
        got = choose(Alternatives(*opts, select=rule), iter, consumer="test")
        assert got.option.priority == want
    assert choose(Alternatives(*opts, Alternative(-30, []), select="priority"), iter, consumer="test").index == 4
    with pytest.raises(SelectionError, match="per_env.lights"):
        choose(Alternatives(*opts, overrides={"*": 100}), iter, consumer="test", override_keys=["*"])
    with pytest.raises(SelectionError, match="changing its meaning.*per_env.lights"):
        choose([BLOCKING], iter, consumer="test")
    with pytest.raises(SelectionError, match="fallback='strict'"):
        choose(Alternatives(*opts, fallback="strict"), iter, consumer="test")
    with pytest.raises(SelectionError, match="pinned.*fallback='strict'"):
        choose(Alternatives(*opts, fallback="strict", overrides={"*": 20}), iter, consumer="test", override_keys=["*"])


@pytest.mark.parametrize("make, match", [
    (lambda: Alternatives(), "at least one"),
    (lambda: Alternatives(Alternative(0, 1), Alternative(0, 2)), "priorities must be unique"),
    (lambda: Alternatives(Alternative(0, 1, "same"), Alternative(1, 2, "same")), "names must be unique"),
    (lambda: Alternatives(Alternative(0, 1), select="arbitrary"), "select must be"),
    (lambda: Alternatives(Alternative(0, 1), fallback="ignore"), "fallback must be"),
    (lambda: Alternatives(Alternative(0, 1), overrides={"*": 0.}), "No alternative"),
])
def test_invalid_alternatives(make, match):
    with pytest.raises(ValueError, match=match):
        make()


def test_unknown_overrides_are_rejected_even_without_camera():
    scene = SceneSpec(.02, lighting=Alternatives(Alternative(1, LOOK), overrides={"referecne.flat": 1}))
    with pytest.raises(SelectionError, match="referecne.flat.*reference.flat"):
        make_world(scene, physics="reference").freeze_scene()


def test_codec_round_trip_all_types_and_distributions():
    lo = Pose((1., 2., 3.), (2., 0., 0., 0.))
    hi = Pose((2., 3., 4.), (3., .2, .3, .4))
    lights = [DistantLight("sun", illuminance=Normal(2., .5, low=1., high=3.), temperature_k=5000.),
              SpotLight("spot", pose=Choice([lo, hi]), power=Uniform(50., 90.), cone_softness=.3),
              PointLight("point", pose=Uniform(lo, hi), power=Fixed(500.)),
              RectLight("panel", pose=Fixed(hi)), DiskLight("disk", pose=Normal(lo, .1, low=lo, high=hi))]
    l = Lighting(lights=lights, background=Background(gradient=Gradient(), rotation=Uniform(-1, 1)),
                 dome=DomeLight(texture=Choice(["a.hdr", "b.exr"]), layout="latlong"), exposure_ev100=10.)
    for rig in (l, Alternatives(Alternative(100, l, "hdri"), Alternative(-1, LOOK), overrides={"*": "hdri"},
                                fallback="strict", select="priority")):
        scene = SceneSpec(.02, lighting=rig)
        doc = json.loads(json.dumps(scene.to_dict()))
        restored = SceneSpec.from_dict(doc)
        assert restored.to_dict() == doc
        option = restored.lighting.options[0].value if isinstance(rig, Alternatives) else restored.lighting
        assert [type(a) for a in option.lights] == [type(a) for a in lights]
        assert option.lights[0].illuminance == lights[0].illuminance
        assert isinstance(option.lights[1].pose.options[0], Pose)
        assert option.lights[2].pose.low == lo and option.lights[4].pose.high == hi
        samples = SceneSampler(restored, 15, seed=3).sample("build").values["_lighting"]["options"]["0"]["lights"]
        for sample in samples.values():
            np.testing.assert_allclose(np.linalg.norm(sample["pose"][:, 3:], axis=1), 1.)
        # Don't open the test document's placeholder textures to check poses.
        plain = replace(option, dome=None, background=None)
        native = resolve(plain, LightingCapabilities(), consumer="test", num_envs=1).lighting
        assert all(np.linalg.norm(light.pose.quat) == pytest.approx(1.) for light in native.lights)

    doc = SceneSpec(.02, lighting=l).to_dict()
    doc["lighting"].pop("_type", None)
    assert isinstance(SceneSpec.from_dict(doc).lighting, Lighting)


def test_sampling_all_options_is_independent_of_selection_and_reloads():
    source = RectLight("panel", pose=Uniform((1, 2, 3, 1, 0, 0, 0), (2, 3, 4, 2, 0, 0, 0)), power=Uniform(40, 70))
    options = (Alternative(10, replace(LOOK, lights=[source])), Alternative(0, replace(LOOK, lights=[source])))
    scenes = [SceneSpec(.02, lighting=Alternatives(*options, overrides={"*": p})) for p in (10, 0)]
    a, b = [SceneSampler(s, 8, 25) for s in scenes]
    caps = LightingCapabilities(per_env=frozenset({"lights"}))
    before = None
    for phase in ("build", "reload", "reset"):
        sa, sb = a.sample(phase), b.sample(phase)
        if phase == "reset":
            assert "_lighting" not in sa.values
            continue
        current = sa.values["_lighting"]["options"]
        assert set(current) == {"0", "1"}
        assert set(current["0"]) == {"lights", "dome", "background"}
        for i in (0, 1):
            key = str(i)
            vals = current[key]["lights"]["panel"]
            for field in vals:
                np.testing.assert_array_equal(vals[field], sb.values["_lighting"]["options"][key]["lights"]["panel"][field])
            plan = resolve(scenes[i].lighting, caps, consumer="test", override_keys=["*"])
            assert plan.selection.index == i
            native = plan.at(sa, 3).lights[0]
            assert isinstance(native, SpotLight) and native.power == vals["power"][3]
            assert native.pose.position == tuple(vals["pose"][3, :3])
        if before:
            assert not np.array_equal(before["0"]["lights"]["panel"]["power"], current["0"]["lights"]["panel"]["power"])
        before = current


def test_shape_shadow_and_count_fallbacks():
    lights = [RectLight("rect", power=200., temperature_k=3300.), DiskLight("disk", power=100.),
              SpotLight("spot", pose=Pose((0, 0, 2)), radius=.01, cone_angle=35, power=100.),
              PointLight("far", pose=Pose((0, 0, 100)), power=800., radius=.05),
              DistantLight("sun", illuminance=200., angle=.53), PointLight("back", pose=Pose((0, 0, 2)), power=100.)]
    rig = replace(LOOK, lights=lights)
    caps = LightingCapabilities(lights=frozenset({"distant", "point"}), max_lights=4, shadows=False)
    plan = resolve(rig, caps, consumer="test")
    feats = [f.feature for f in plan.selection.fallbacks]
    assert set(feats) == {"light.rect", "light.disk", "light.spot", "light.radius", "light.angle", "light.count",
                          "light.shadows", "light.temperature"}
    assert feats.count("light.spot") == 3
    native = {l.name: l for l in plan.lighting.lights}
    assert set(native) == {"rect", "disk", "spot", "sun"}
    assert all(not l.cast_shadows for l in native.values())
    assert native["spot"].radius == 0 and native["sun"].angle == 0
    assert candela(native["spot"]) == pytest.approx(candela(lights[2]))
    assert candela(native["rect"]) == pytest.approx(200 / math.pi)
    assert native["rect"].color == temperature_rgb(3300.) and native["rect"].temperature_k is None
    assert spot_solid_angle(90, 1) == pytest.approx(math.pi)
    spot = resolve(replace(LOOK, lights=lights[:2]), LightingCapabilities(), consumer="x").lighting.lights
    assert all(l.cone_angle == 90 and l.cone_softness == 1 for l in spot)
    assert [l.power for l in spot] == [200, 100]


def test_hdr_solid_angle_key_and_background_reduction(tmp_path):
    h, w = 16, 32
    rgb = np.ones((h, w, 3), dtype=np.float32)
    y, x = 8, 17
    rgb[y, x] = (500, 200, 75)
    path = generated_texture(rgb, exr=False)
    reduced = reduce_texture(path)
    assert reduce_texture(path) is reduced
    phi = ((x+.5)/w-.5)*2*math.pi
    theta = (y+.5)/h*math.pi
    toward = (math.sin(theta)*math.cos(phi), math.sin(theta)*math.sin(phi), math.cos(theta))
    np.testing.assert_allclose(reduced.key_direction, toward)
    omega = 2*math.pi/w*(math.cos(y*math.pi/h)-math.cos((y+1)*math.pi/h))
    np.testing.assert_allclose(reduced.average, 1+(rgb[y, x]-1)*omega/(4*math.pi))
    # Mean subtraction removes the non-key baseline; the projected integral
    # of a one-texel region is its excess radiance times its solid angle.
    ref = rgb[y, x] * omega * (1 - np.dot(reduced.average, [.2126,.7152,.0722])/np.dot(rgb[y,x], [.2126,.7152,.0722]))
    np.testing.assert_allclose(reduced.key_lux, ref, rtol=1e-6)
    rig = replace(LOOK, dome=DomeLight(texture=path, intensity=3., rotation=math.pi/2, color=(1., .5, .2)))
    plan = resolve(rig, LightingCapabilities(), consumer="test")
    assert [f.feature for f in plan.selection.fallbacks] == ["dome.texture", "background.texture"]
    native = plan.lighting
    assert native.dome.texture is None and native.background.texture is None
    np.testing.assert_allclose(native.dome.color, np.asarray(reduced.average)*rig.dome.color)
    np.testing.assert_allclose(native.background.color, native.dome.color)
    (key,) = native.lights
    np.testing.assert_allclose(-direction(key.pose), [-toward[1], toward[0], toward[2]])
    np.testing.assert_allclose(np.array(key.color)*key.illuminance, ref*np.array(rig.dome.color)*3, rtol=1e-6)
    uniform = generated_texture(np.full_like(rgb, 4.), exr=False)
    assert reduce_texture(uniform).key_direction is None
    assert not resolve(replace(LOOK, dome=DomeLight(texture=uniform)), LightingCapabilities(), consumer="test").lighting.lights
    gone = LightingCapabilities(lights=frozenset(), dome=frozenset(), background=frozenset())
    dropped = resolve(replace(LOOK, dome=DomeLight(), background=Background(color=(1,1,1))), gone, consumer="test")
    assert [(f.feature, f.action) for f in dropped.selection.fallbacks] == [("dome.uniform", "drop"), ("background.color", "drop")]
    assert dropped.lighting == LOOK


def test_gradient_and_per_env_items():
    gradient = Gradient(zenith=(1., 0, 0), horizon=(0, 1., 0), ground=(0, 0, 1.))
    rig = replace(LOOK, background=Background(gradient=gradient))
    caps = LightingCapabilities(background=frozenset({"texture"}))
    plan = resolve(rig, caps, consumer="test")
    assert [(item.feature, item.category) for item in plan.selection.fallbacks] == [("background.gradient", "exact")]
    bg = plan.lighting.background
    assert bg.gradient is None
    np.testing.assert_array_equal(linear_texture(bg.texture), linear_texture(bake_gradient(gradient)))
    pixels = linear_texture(bg.texture)
    assert pixels[0, 0, 0] > .998 and pixels[-1, 0, 2] > .998
    varied = replace(rig, background=Background(texture=Choice(["a", "b"])),
                     dome=DomeLight(intensity=Uniform(0, 10)), lights=[DistantLight("sun", illuminance=Uniform(1, 2))])
    assert {x.feature for x in evaluate(varied, caps) if x.category == "refused"} == {
        "per_env.background", "per_env.dome", "per_env.lights"}
    assert not any(x.category == "refused" for x in evaluate(varied, caps, per_env=False))


def test_variant_selection_and_metadata():
    scene = SceneSpec(.02, cameras=[CameraSpec("c", (16, 16), Intrinsics(15, 15, 8, 8), outputs={"rgb": "reference.flat"})],
                      lighting=Alternatives(Alternative(0, LOOK), Alternative(-5, LOOK),
                                            overrides={"reference:render": 0, "reference.flat": -5}))
    world = make_world(scene, physics="reference")
    try:
        world.freeze_scene()
        selection = world.render_pipeline.lighting_report()["reference.flat"]
        assert selection.option.priority == -5
        assert world.lighting("flat").selection is selection
        assert world.render_pipeline.output_metadata("c", "rgb")["lighting"] == selection.to_metadata()
    finally:
        world.close()


def test_cubemap_reduction_uses_face_solid_angles():
    from unienv_sim.world.light_texture import sample_texture

    size = 9
    image = np.zeros((3*size, 4*size, 3), dtype=np.float32)
    image[size + size//2, 2*size + size//2] = (80., 40., 20.)  # center of +X face
    path = generated_texture(image, exr=False)
    reduced = reduce_texture(path, "cubemap")
    np.testing.assert_allclose(reduced.key_direction, (1., 0., 0.), atol=1e-12)
    np.testing.assert_allclose(sample_texture(image, np.array([[1., 0., 0.]]), layout="cubemap"), [[80., 40., 20.]])
    np.testing.assert_allclose(sample_texture(image, np.array([[0., 1., 0.]]), rotation=np.pi/2,
                                             layout="cubemap"), [[80., 40., 20.]])
    assert reduce_texture(path, "cubemap") is reduced


def test_opt_in_fallback_summary_comes_from_applied_ledger(caplog):
    scene = SceneSpec(.02, cameras=[CameraSpec("c", (16, 16), Intrinsics(15, 15, 8, 8), outputs={"rgb": "reference.flat"})],
                      lighting=replace(LOOK, lights=[DistantLight("sun", angle=0., cast_shadows=False)]))
    world = make_world(scene, physics="reference")
    try:
        for level in ('WARNING', 'INFO', 'INFO'):
            caplog.set_level(level, logger='unienv_sim.build')
            world.reload()
            world.reload_stage2()
            world.after_reload()
            records = [r for r in caplog.records if "Build fallbacks" in r.getMessage()]
            assert len(records) == (0 if level == 'WARNING' else 1)
        fallbacks = world.build_report()['fallbacks']
        assert any(row['rule_id'] == 'lighting.distant.drop' for row in fallbacks)
        assert "reference.flat" in records[0].getMessage() and "light.distant" in records[0].getMessage()
    finally:
        world.close()


@pytest.mark.parametrize("mode, explicit", [("never", True), ("always", False)])
def test_textured_dome_shadow_policy(mode, explicit):
    caps = LightingCapabilities(dome=frozenset({"texture"}), texture_dome_shadows=mode)
    rig = replace(LOOK, dome=DomeLight(texture="unused.exr", visible=False))
    plan = resolve(Alternatives(Alternative(100, rig), Alternative(0, LOOK)), caps, consumer="test")
    assert plan.selection.option.priority == 100 and not plan.selection.fallbacks
    assert plan.lighting.dome.cast_shadows is (mode == "always")

    required = replace(rig, dome=replace(rig.dome, cast_shadows=explicit))
    plan = resolve(Alternatives(Alternative(100, required), Alternative(0, LOOK)), caps, consumer="test")
    assert plan.selection.option.priority == 0
    assert [item.feature for item in evaluate(required, caps)] == ["dome.shadows"]


@pytest.mark.parametrize(('variant', 'expected'), [('gl', 50), ('filament', 100)])
def test_unit_mapping_is_reported_without_changing_rank_or_strict(variant, expected):
    from unienv_sim.plugins import get_backend

    pytest.importorskip('unienv_sim_mujoco.spec')
    caps = get_backend('mujoco').render.capabilities.variants[variant].lighting
    consumer = f'mujoco.{variant}'
    sun = DistantLight('sun', cast_shadows=False, angle=0.)
    light = Lighting(lights=(sun,), dome=None)
    strict = resolve(Alternatives(Alternative(0, light), fallback='strict'), caps, consumer=consumer)
    assert [(item.rule_id, item.category) for item in strict.selection.fallbacks] == [('lighting.exposure', 'mapped')]
    rigs = Alternatives(
        Alternative(100, replace(light, dome=DomeLight(texture='studio.exr', visible=True))),
        Alternative(50, replace(light, background=Background(texture='studio.exr'))),
        Alternative(0, light),
    )
    assert resolve(rigs, caps, consumer=consumer).selection.option.priority == expected


def test_declared_exposure_preserves_ordered_trace_and_materialized_rig():
    from unienv_sim.plugins import get_backend

    try:
        spec = get_backend('mujoco')
    except ValueError:
        pytest.skip('MuJoCo spec not installed')
    caps = spec.render.capabilities.for_variant('gl').lighting
    sun = DistantLight('sun', illuminance=50., temperature_k=4000., cast_shadows=False)
    pin = PointLight('pin', power=1., radius=.05, cast_shadows=False)
    rig = Lighting(dome=DomeLight(), lights=[sun, pin])
    sample = SceneSampler(SceneSpec(.02, lighting=rig), 2).sample('build')
    plan = resolve(rig, caps, consumer='mujoco.gl')
    expected = [('lighting.angle', 'light/sun'), ('lighting.temperature', 'light/sun'),
                ('lighting.radius', 'light/pin'), ('lighting.exposure', 'light/sun'),
                ('lighting.exposure', 'light/pin')]
    assert [(r.rule_id, r.subject_id) for r in plan.selection.fallbacks] == expected
    assert [(r.rule_id, r.subject_id) for r in plan.applied(sample)] == expected
    for row in plan.batch(sample):
        resolved_sun, resolved_pin = row.lights
        assert resolved_sun.temperature_k is None and resolved_sun.illuminance == 50.
        assert resolved_pin.radius == 0. and resolved_pin.power == 1.
        np.testing.assert_allclose(resolved_sun.color, (1., .6531687603922263, .3774001174856359))
    # Consumer labels are attribution only. Declared capabilities drive the trace.
    plain = resolve(rig, replace(caps, maps_exposure=False), consumer='mujoco.gl')
    assert [(r.rule_id, r.subject_id) for r in plain.applied(sample)] == expected[:-2]
    assert plain.batch(sample) == plan.batch(sample)


def test_backdrop_source_distinguishes_explicit_hidden_and_coupled_domes():
    from unienv_sim.world.capabilities import LightingCapabilities
    from unienv_sim.world.lighting import resolve_backdrop_source, uses_coupled_dome_background

    dome = DomeLight(color=(.1, .2, .3), intensity=2.)
    rig = Lighting(dome=dome)
    caps = LightingCapabilities(dome=frozenset({"uniform"}))
    coupled = replace(caps, dome_background_coupled=True)
    assert not uses_coupled_dome_background(rig, caps)
    assert uses_coupled_dome_background(rig, coupled)
    assert resolve_backdrop_source(rig, coupled) is None
    assert resolve_backdrop_source(rig, caps).color == dome.color
    assert resolve_backdrop_source(replace(rig, dome=replace(dome, visible=False)), caps) is None
    background = Background(color=(.5, .5, .5))
    assert resolve_backdrop_source(replace(rig, background=background), coupled) is background


def test_adapt_light_reports_ordered_substitutions_and_drop():
    from unienv_sim.world.capabilities import LightingCapabilities
    from unienv_sim.world.lighting import adapt_light

    light = RectLight("area", power=10.)
    reports = []
    assert isinstance(adapt_light(light, LightingCapabilities(lights=frozenset({"point"})), reports.append), PointLight)
    assert [row.rule_id for row in reports][:2] == ["lighting.rect.spot", "lighting.spot.point"]
    reports.clear()
    assert adapt_light(light, LightingCapabilities(lights=frozenset()), reports.append) is None
    assert [row.rule_id for row in reports] == ["lighting.rect.spot", "lighting.spot.drop"]
