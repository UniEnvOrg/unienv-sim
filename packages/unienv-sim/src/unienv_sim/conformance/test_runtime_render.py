"""Runtime rendering changes must move native pixels, not just core metadata."""
import math

import numpy as np
import pytest

from unienv_sim import (
    CameraSpec,
    DistantLight,
    DomeLight,
    Intrinsics,
    Lighting,
    ObjectSpec,
    Pose,
    SceneSpec,
    Uniform,
    make_world,
)
from unienv_sim.plugins import get_backend
from unienv_sim.world.light_texture import linear_to_srgb, srgb_to_linear
from unienv_sim.world.lighting import saturation_luminance

from .helpers import physics_for_render
from .pytest_plugin import probed_variants
from .scenes import asset, grey_card, host, initialize


def _cameras(backend):
    caps = get_backend(backend).render.capabilities
    return {v: caps.for_variant(v) for v in probed_variants(caps)}


@pytest.mark.parametrize("split", [False, True], ids=["fused", "split"])
def test_runtime_camera_projection(sim_backend, render_role, split):
    if sim_backend.startswith("reference"):
        pytest.skip("requires a renderer that draws the test mesh")
    variants = _cameras(sim_backend)
    cameras = [CameraSpec(v, (80, 64), Intrinsics(88., 88., 40., 32.), pose=Pose((0., 0., .3)),
                          mount=("anchor", "box"), outputs={"rgb": f"{sim_backend}.{v}"}, runtime_control=True)
               for v in variants]
    scene = SceneSpec(.02, objects=[ObjectSpec("anchor", asset("box.urdf"), fixed=True, pose=Pose((.08, 0., 0.))),
                      ObjectSpec("marker", asset("box.urdf"), fixed=True, pose=Pose((0., 0., 2.)))], cameras=cameras,
                      lighting=Lighting(dome=None, lights=[DistantLight("sun", pose=Pose(quat=(0., 1., 0., 0.)),
                                                                         angle=0., illuminance=2000., cast_shadows=False)]))
    if not split and get_backend(sim_backend).physics is None:
        pytest.skip("render-only backend has no fused role")
    world = make_world(scene, physics="reference" if split else sim_backend, render=sim_backend, num_envs=2)
    try:
        initialize(world)
        pipe = world.render_pipeline

        def check(local_x):
            images = pipe.render(list(variants))
            for v, outputs in images.items():
                for row, frame in enumerate(host(outputs["rgb"])):
                    red = frame[..., 0].astype(float)
                    marker = (red > 28) & (red > 1.45 * frame[..., 1]) & (red > 1.6 * frame[..., 2])
                    y, x = np.nonzero(marker)
                    assert len(x), (v, row, frame.max())
                    # Marker projects at the front face; its projected bounds
                    # differ by at most one additional pixel from the back face.
                    front = 2. - .3 - .09
                    expect_x = 40. - 88. * (.08 + local_x[row]) / front
                    assert (x.min() + x.max()) / 2 + .5 == pytest.approx(expect_x, abs=1.6), (v, row)
                    assert (y.min() + y.max()) / 2 + .5 == pytest.approx(32., abs=1.6), (v, row)

        for name in variants:
            pipe.set_camera_pose(name, Pose((.12, 0., .3)))
        check((.12, .12))
        for name in variants:
            pipe.set_camera_pose(name, [[-.12, 0., .3, 1., 0., 0., 0.]], [False, True])
        check((.12, -.12))
        snapshot = pipe.render_state()
        for name in variants:
            pipe.set_camera_pose(name, [[0., 0., .3, 1., 0., 0., 0.], [.09, 0., .3, 1., 0., 0., 0.]])
        check((0., .09))
        pipe.write_render_state(snapshot)
        world.reset()
        check((.12, -.12))
        initialize(world)
        check((.12, -.12))
    finally:
        world.close()


@pytest.mark.parametrize("split", [False, True], ids=["fused", "split"])
def test_runtime_light_photometry(sim_backend, render_role, split, tmp_path, record_property):
    variants = {v: c for v, c in _cameras(sim_backend).items() if "distant" in c.lighting.lights}
    if not variants:
        pytest.skip("no native distant lights")
    if not split and get_backend(sim_backend).physics is None:
        pytest.skip("render-only backend has no fused role")
    metrics = {}
    record_property("runtime_brightness", metrics)
    # Madrona rebuilds its native renderer to update lights. Do not keep a
    # Genesis EGL raster context alive across that rebuild.
    if sim_backend == "genesis" and "batch" in variants:
        _check_runtime_light_photometry(sim_backend, {"batch": variants.pop("batch")}, split, tmp_path, metrics)
    if variants:
        _check_runtime_light_photometry(sim_backend, variants, split, tmp_path, metrics)


def _check_runtime_light_photometry(sim_backend, variants, split, tmp_path, metrics):
    cameras = [CameraSpec(v, (64, 64), Intrinsics(64., 64., 32., 32.), pose=Pose((0, 0, 2), (0, 1, 0, 0)),
                          outputs={"rgb": f"{sim_backend}.{v}"}) for v in variants]
    sun = DistantLight("sun", illuminance=450., angle=0., cast_shadows=False, runtime_control="batch" in variants)
    scene = SceneSpec(.02, objects=[grey_card(tmp_path / "runtime-card.urdf")], cameras=cameras,
                      lighting=Lighting(dome=None, lights=[sun]))
    world = make_world(scene, physics="reference" if split else sim_backend, render=sim_backend, num_envs=2, seed=48)
    try:
        initialize(world)
        pipe = world.render_pipeline

        def brightness():
            return {v: host(r["rgb"])[:, 29:35, 29:35].mean(axis=(1, 2, 3)) for v, r in pipe.render(list(variants)).items()}

        before = brightness()
        pipe.set_light("sun", illuminance=900.)
        after = brightness()
        snap = pipe.render_state()
        expected = float(255*linear_to_srgb(.5*900/(math.pi*saturation_luminance(9.))))
        for variant in variants:
            ratio = srgb_to_linear(after[variant]/255.) / srgb_to_linear(before[variant]/255.)
            metrics[variant] = {"before_srgb8": before[variant].tolist(), "after_srgb8": after[variant].tolist(),
                                "expected_after_srgb8": expected, "linear_ratio": ratio.tolist()}
            np.testing.assert_allclose(ratio, 2., atol=.30, err_msg=variant)
            np.testing.assert_allclose(after[variant], expected, atol=12., err_msg=variant)
        shared = next((v for v, caps in variants.items() if "lights" not in caps.lighting.per_env), None)
        if shared:
            for kwargs in (dict(illuminance=[600., 800.]), dict(illuminance=700., mask=[True, False]),
                           dict(illuminance=Uniform(600., 800.))):
                with pytest.raises(ValueError, match=rf"{sim_backend}\.{shared}|{sim_backend}\.\w+.*per_env\.lights"):
                    pipe.set_light("sun", **kwargs)
            np.testing.assert_allclose(pipe.light("sun")["illuminance"], 900.)
        else:
            pipe.set_light("sun", illuminance=Uniform(250., 350.), mask=[False, True])
            lux = pipe.light("sun")["illuminance"]
            assert lux[0] == 900. and 250. <= lux[1] <= 350.
            expected = 255*linear_to_srgb(.5*lux/(math.pi*saturation_luminance(9.)))
            for value in brightness().values():
                np.testing.assert_allclose(value, expected, atol=12.)
            pipe.write_render_state(snap)
        world.reset()
        np.testing.assert_allclose(pipe.light("sun")["illuminance"], 900.)
        initialize(world)
        np.testing.assert_allclose(pipe.light("sun")["illuminance"], 900. if sun.runtime_control else 450.)
        pipe.write_render_state(snap)
        for variant, value in brightness().items():
            np.testing.assert_allclose(value, after[variant], atol=7.)
    finally:
        world.close()


def test_runtime_dome_tint(sim_backend, render_role, tmp_path):
    variants = {v: c for v, c in _cameras(sim_backend).items() if "uniform" in c.lighting.dome}
    if not variants:
        pytest.skip("no uniform dome")
    cameras = [CameraSpec(v, (48, 48), Intrinsics(50., 50., 24., 24.), pose=Pose((0., 0., 2.), (0, 1, 0, 0)),
                          outputs={"rgb": f"{sim_backend}.{v}"}) for v in variants]
    scene = SceneSpec(.02, objects=[grey_card(tmp_path / "dome-card.urdf")], cameras=cameras,
                      lighting=Lighting(lights=(), dome=DomeLight(intensity=170., runtime_control=True)))
    physics = physics_for_render(sim_backend)
    world = make_world(scene, physics=physics, render=sim_backend)
    try:
        initialize(world)
        pipe = world.render_pipeline
        if sim_backend == "mjwarp" and "raytrace" in variants:
            before = host(pipe.render(["raytrace"])["raytrace"]["rgb"]).copy()
            sky = world._rigs[0].background
            contexts = dict(world._contexts)
            pipe.set_dome(rotation=np.pi / 2)
            np.testing.assert_array_equal(host(pipe.render(["raytrace"])["raytrace"]["rgb"]), before)
            assert world._rigs[0].background == sky
            assert world._contexts.keys() == contexts.keys()
            assert all(world._contexts[key] is value for key, value in contexts.items())
        pipe.set_dome(color=(1., .05, .05), intensity=170.)
        red_frames = pipe.render(list(variants))
        for v, images in red_frames.items():
            red = host(images["rgb"])[0, 21:27, 21:27].mean((0, 1))
            assert red[0] > red[2] + 20, (v, red)
        pipe.set_dome(color=(.05, .05, 1.))
        for v, images in pipe.render(list(variants)).items():
            blue = host(images["rgb"])[0, 21:27, 21:27].mean((0, 1))
            assert blue[2] > blue[0] + 20, (v, blue)
        if "nyx" in red_frames:
            retained = host(red_frames["nyx"]["rgb"])[0, 21:27, 21:27].mean((0, 1))
            assert retained[0] > retained[2] + 20
        initialize(world)
        np.testing.assert_allclose(pipe.render_state()["options"]["0"]["dome"]["color"], [(.05, .05, 1.)])
        for v, images in pipe.render(list(variants)).items():
            blue = host(images["rgb"])[0, 21:27, 21:27].mean((0, 1))
            assert blue[2] > blue[0] + 20, (v, blue)
    finally:
        world.close()


def test_runtime_material_base_color_is_row_local(sim_backend, render_role):
    from unienv_sim.plugins import resolve_component

    from .scenes import assert_equal

    if "VisualMaterials" not in render_role.components:
        pytest.skip("VisualMaterials not claimed")
    box = ObjectSpec("marker", asset("box.urdf"), fixed=True, pose=Pose((0, 0, 1.)))
    for variant in _cameras(sim_backend):
        cam = CameraSpec("cam", (32, 32), Intrinsics(32, 32, 15.5, 15.5),
                         outputs={"rgb": f"{sim_backend}.{variant}"})
        scene = SceneSpec(.02, objects=[box], cameras=[cam], lighting=Lighting(dome=None, lights=[
            DistantLight("front", illuminance=2500., pose=Pose(quat=(0, 1, 0, 0)), angle=0., cast_shadows=False)]))
        world = initialize(make_world(scene, physics=sim_backend, num_envs=2))
        try:
            mats = resolve_component(sim_backend, "VisualMaterials")(world, "materials", variant=variant)
            pipeline = world.render_pipeline
            before = host(pipeline.render(["cam"])["cam"]["rgb"]).copy()
            mats.set_material("marker", None, {"base_color": (0., 1., 0., 1.)}, mask=[False, True])
            after = host(pipeline.render(["cam"])["cam"]["rgb"])
            assert_equal(after[0], before[0], err_msg=variant)
            sample = after[1, 15:17, 15:17].astype(float).mean(axis=(0, 1))
            assert sample[1] > max(sample[0], sample[2]) + 25, (variant, sample)
            with pytest.raises(ValueError, match="base_color only"):
                mats.set_material("marker", None, {"roughness": 0.})
        finally:
            world.close()


def test_runtime_lighting_reports_applied_rows(sim_backend, render_role):
    if "mujoco" not in get_backend(sim_backend).families:
        pytest.skip("MuJoCo-family lighting limits")
    for variant, caps in _cameras(sim_backend).items():
        cap = caps.lighting.max_lights
        n = (cap or 1) + 1
        cam = CameraSpec("cam", (20, 16), Intrinsics(20, 20, 9.5, 7.5), outputs={"rgb": f"{sim_backend}.{variant}"})
        lights = [DistantLight(f"l{i}", illuminance=100*(i + 1), angle=0.) for i in range(n)]
        scene = SceneSpec(.02, cameras=[cam], lighting=Lighting(dome=None, lights=lights))
        world = initialize(make_world(scene, physics=sim_backend, num_envs=2))
        try:
            pipe = world.render_pipeline
            pipe.set_light("l0", mask=[False, True], illuminance=1e4, angle=30)
            pipe.render(["cam"], mask=[False, True])
            unedited, edited = pipe.output_metadata("cam", "rgb")["lighting_dispositions"]
            assert unedited["env_ids"] == [0] and edited["env_ids"] == [1]
            first = next(light for light in edited["applied"]["lights"] if light["name"] == "l0")
            soft = caps.lighting.soft_shadows and (caps.lighting.soft_shadow_lights is None
                                                  or "distant" in caps.lighting.soft_shadow_lights)
            assert (first["illuminance"], first["angle"]) == (1e4, 30. if soft else 0.)
            angle_drops = [item for item in edited["fallbacks"]
                           if item["feature"] == "light.angle" and item["category"] == "dropped"]
            assert bool(angle_drops) is not soft
            if cap is not None:
                assert len(edited["applied"]["lights"]) == cap
                for row, name in ((unedited, "l0"), (edited, "l1")):
                    item, = (item for item in row["fallbacks"] if item["feature"] == "light.count")
                    assert item["subject"] == f"light {name!r}" and item["category"] == "dropped"
            assert pipe.output_metadata("cam", "rgb", mask=[False, True])["lighting_dispositions"] == [edited]
        finally:
            world.close()
