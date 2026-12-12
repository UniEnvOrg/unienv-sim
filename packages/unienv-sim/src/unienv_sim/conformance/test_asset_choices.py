"""Ranked sources must select before a build and survive native role loading."""
import numpy as np
import pytest

from unienv_sim import (Alternative, Alternatives, Asset, CameraSpec, Intrinsics,
                        ObjectSpec, Pose, SceneSpec, make_world)

from .helpers import physics_for_render, solid_texture
from .pytest_plugin import probed_variants
from .scenes import initialize


def test_ranked_sources_reach_physics_and_renderer(sim_backend, physics, tmp_path, record_property):
    high, low = (tmp_path / name for name in ("authored.urdf", "portable.urdf"))
    document = '''<robot name="block"><link name="base">
      <inertial><mass value="1"/><inertia ixx=".00666667" iyy=".00666667" izz=".00666667" ixy="0" ixz="0" iyz="0"/></inertial>
      <collision name="solid"><geometry><box size=".2 .2 .2"/></geometry></collision>
      <visual name="paint"><geometry><box size=".2 .2 .2"/></geometry><material name="blue">
        <color rgba="0 0 1 1"/>{texture}</material></visual>
    </link></robot>'''
    high.write_text(document.format(texture='<texture filename="unavailable.png"/>'))
    low.write_text(document.format(texture=""))
    asset = Asset.load(Alternatives(Alternative(10, high, "authored"), Alternative(0, low, "portable")))
    camera = CameraSpec("camera", (20, 20), Intrinsics(20, 20, 10, 10), outputs={"rgb": "reference-camera.flat"})
    # A movable object exercises the selected physics representation and also
    # keeps this fixture valid on functional solvers that need a nonempty qvel.
    world = make_world(SceneSpec(.02, objects=[ObjectSpec("block", asset, pose=Pose((0., 0., 1.)))],
                                 cameras=[camera]), physics=sim_backend, render="reference-camera")
    try:
        initialize(world)
        report = world.asset_report()
        physics_choice = report[f"{sim_backend}:physics"]["block"].to_metadata()
        render = report["reference-camera.flat"]["block"].to_metadata()
        assert physics_choice["option"] == "authored" and not physics_choice["fallback_items"]
        assert render["option"] == "portable" and {f["feature"] for f in render["considered"][0]["fallback_items"]} == {"asset.texture"}
        assert world.render_pipeline.render(["camera"])["camera"]["rgb"].shape == (1, 20, 20, 3)
        assert world.render_pipeline.output_metadata("camera", "rgb")["asset_sources"]["block"] == render
        record_property("source_selections", [physics_choice, render])
    finally:
        world.close()


def test_ranked_material_reaches_the_render_role(sim_backend, tmp_path, record_property):
    from unienv_sim.assets import AssetOverrides, GeomOverride, PBRMaterial
    from unienv_sim.plugins import get_backend

    from .scenes import host

    spec = get_backend(sim_backend)
    if spec.render is None:
        pytest.skip("No renderer")
    base = spec.render.capabilities
    variants = {v: base.for_variant(v) for v in probed_variants(base)}
    variants = {v: c for v, c in variants.items() if "rgb" in c.outputs and "base_color" in c.material_channels}
    if not variants:
        pytest.skip("No declared base-color renderer variant")
    path = tmp_path / "material.urdf"
    path.write_text('''<robot name="card"><link name="base">
       <visual name="panel"><geometry><box size=".5 .5 .12"/></geometry></visual>
       <collision><geometry><box size=".5 .5 .12"/></geometry></collision>
    </link></robot>''')
    high = PBRMaterial(base_color=(.8, .1, .1, 1.), metallic=.5)
    low = PBRMaterial(base_color=(.1, .1, .8, 1.))
    overrides = AssetOverrides(geoms={"base/panel": GeomOverride(material=Alternatives(
        Alternative(10, high, "metallic"), Alternative(0, low, "color")))})
    reports = {}
    # Ranked materials can require separate native worlds; test each route independently.
    for name, caps in variants.items():
        camera = CameraSpec(name, (32, 32), Intrinsics(25, 25, 16, 16), outputs={"rgb": f"{sim_backend}.{name}"})
        scene = SceneSpec(.02, objects=[ObjectSpec("card", path, overrides=overrides, fixed=True, pose=Pose((0., 0., 1.5)))],
                          cameras=[camera])
        world = make_world(scene, physics=physics_for_render(sim_backend), render=sim_backend)
        try:
            initialize(world)
            pipe = world.render_pipeline
            frames = pipe.render([name])
            report = pipe.output_metadata(name, "rgb")["materials"]["card"]["base/panel"]
            native = "metallic" in caps.material_channels
            expected = "metallic" if native or caps.classic_material else "color"
            assert report["option"] == expected
            expected_decisions = {("material.metallic", "mapped")} if caps.classic_material and not native else set()
            assert {(item["feature"], item["category"]) for item in report["fallback_items"]} == expected_decisions
            center = np.mean(host(frames[name]["rgb"])[0, 13:19, 13:19], axis=(0, 1))
            # Keep the photometric check insensitive to tonemapping/exposure.
            assert (center[0] > center[2]) if expected == "metallic" else (center[2] > center[0]), (name, center)
            reports[name] = report
        finally:
            world.close()
    record_property("material_selections", reports)


def test_imported_material_channels_reach_routed_renderers(sim_backend, tmp_path, record_property):
    """A resource-backed imported material must really alter pixels, not only metadata."""
    from dataclasses import replace


    from unienv_sim import DistantLight, DomeLight, Lighting
    from unienv_sim.assets import AssetIR, Box, Link, PBRMaterial, VisualGeom
    from unienv_sim.plugins import get_backend

    from .scenes import host

    spec = get_backend(sim_backend)
    if not spec.render or not spec.render.capabilities.resolve_authored_materials:
        pytest.skip("renderer does not resolve unranked authored materials")
    caps = spec.render.capabilities
    variants = {v: caps.for_variant(v) for v in probed_variants(caps)}
    variants = {v: c for v, c in variants.items() if "rgb" in c.outputs}
    if not variants:
        pytest.skip("no RGB renderer")

    def texture(name, pixel):
        path = tmp_path / (name + ".png")
        return solid_texture(path, pixel)

    baseline = PBRMaterial(base_color=(.23, .23, .23, 1.), roughness=.8)
    paint = replace(baseline, base_color_texture=texture("paint", (255, 28, 28)))
    shaded = replace(baseline, occlusion_texture=texture("occlusion", (38, 38, 38)))
    emissive = replace(baseline, emissive=(0., 0., .7), emissive_texture=texture("emission", (0, 0, 255)),
                       bake={"emissive": True})
    normal = replace(baseline, normal_texture=texture("normal", (239, 128, 174)))
    orm = replace(baseline, roughness_texture=texture("roughness", (24, 24, 24)),
                  metallic=.6, metallic_texture=texture("metal", (230, 230, 230)))
    materials = [baseline, paint, shaded, emissive, normal, orm]
    names = ["base", "paint", "occlusion", "emission", "normal", "orm"]
    objects = []
    for idx, (name, material) in enumerate(zip(names, materials, strict=True)):
        card = Asset(AssetIR(name, "base", (Link("base", visuals=(VisualGeom("panel", Box((.24, .24, .08)),
                                                                              material=material),)),)))
        authored = card.export("ir-json", tmp_path / name).path
        objects.append(ObjectSpec(name, Asset.load(authored), fixed=True, pose=Pose(((idx - 2.5) * .32, 0., 2.))))
    cameras = [CameraSpec(v, (96, 48), Intrinsics(88, 88, 48, 24), outputs={"rgb": f'{sim_backend}.{v}'}) for v in variants]
    # The visible face is -Z and the camera looks along +Z. Light it
    # obliquely so tangent-space normals and specular terms alter intensity.
    lights = Lighting(lights=[DistantLight("white", pose=Pose(quat=(.22, .976, 0., 0.)),
                                          illuminance=950., angle=0., cast_shadows=False)],
                      dome=DomeLight(intensity=65.))
    world = make_world(SceneSpec(.02, objects=objects, cameras=cameras, lighting=lights),
                       physics=physics_for_render(sim_backend), render=sim_backend)
    try:
        initialize(world)
        pipe = world.render_pipeline
        frames = pipe.render(tuple(variants))
        measured = {}
        for name, cap in variants.items():
            image = host(frames[name]["rgb"])[0]
            centers = [round(48 + 88 * obj.pose.position[0] / 1.96) for obj in objects]
            colors = np.stack([image[21:27, x-2:x+3].mean(axis=(0, 1)) for x in centers])
            rows = pipe.output_metadata(name, "rgb")["materials"]
            fallback = {key: {r["feature"]: r["category"] for r in rows[key]["base/panel"]["fallback_items"]}
                        for key in names}
            measured[name] = dict(rgb=colors.tolist(), fallbacks=fallback)
            assert colors[1, 0] > colors[1, 2] + 12., measured
            assert colors[2].mean() < colors[0].mean() - 5., measured
            assert colors[3, 2] > colors[3, 0] + 12., measured
            if "normal_texture" in cap.material_channels:
                assert np.max(abs(colors[4] - colors[0])) > 5., measured
            else:
                assert fallback["normal"]["material.normal_texture"] == "dropped"
                np.testing.assert_allclose(colors[4], colors[0], atol=12.)
            if "metallic_roughness_texture" in cap.material_channels:
                assert fallback["orm"]["material.roughness_texture"] == "exact"
                assert fallback["orm"]["material.metallic_texture"] == "exact"
                assert np.max(abs(colors[5] - colors[0])) > 5., measured
            else:
                assert fallback["orm"]["material.roughness_texture"] in {"approximated", "dropped"}
                assert fallback["orm"]["material.metallic_texture"] in {"approximated", "dropped"}
        record_property("material_channels", measured)
    finally:
        world.close()
