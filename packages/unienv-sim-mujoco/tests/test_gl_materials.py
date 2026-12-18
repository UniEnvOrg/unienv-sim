"""Classic GL's PBR fallback changes the draw, not the model shared with Filament."""
from os import environ

import numpy as np
import pytest

from unienv_sim import (Asset, CameraSpec, DistantLight, DomeLight, Intrinsics, Lighting, ObjectSpec, Pose,
                        SceneSpec, make_world)
from unienv_sim.assets.ir import AssetIR, Link, PBRMaterial, Sphere, VisualGeom
from unienv_sim.conformance.scenes import initialize
from unienv_sim.world.graphics import GraphicsUnavailable


def test_native_orm_factors_do_not_turn_painted_materials_into_metal():
    import mujoco as mj
    from unienv_sim.assets._mujoco_material import classic_metal
    from unienv_sim_mujoco._render import _gl_metal_parameters

    model = mj.MjModel.from_xml_string('''<mujoco><asset>
      <texture name="paint_map" type="2d" builtin="flat" rgb1="1 1 0" width="4" height="4"/>
      <texture name="metal_map" type="2d" builtin="flat" rgb1="1 .4 .8" width="4" height="4"/>
      <material name="paint" metallic="1"><layer role="orm" texture="paint_map"/></material>
      <material name="metal" metallic=".5" roughness=".5"><layer role="orm" texture="metal_map"/></material>
    </asset></mujoco>''')
    params = _gl_metal_parameters(model)
    assert model.material("paint").id not in params
    assert params[model.material("metal").id] == pytest.approx(classic_metal(.4, .2)[:3])


def test_gl_metallic_lobe_leaves_dielectric_pixels_and_base_colors_unchanged():
    def ball(name, x, color, metal=0.):
        material = PBRMaterial(base_color=(*color, 1.), metallic=metal, roughness=.28)
        visual = VisualGeom(name, Sphere(.3), material=material)
        return ObjectSpec(name, Asset(AssetIR(name, name, (Link(name, visuals=(visual,)),))),
                          fixed=True, pose=Pose((x, 0., 0.)))

    cam = CameraSpec("cam", (152, 96), Intrinsics(190., 190., 76., 48.), pose=Pose((0, 0, 4), (0, 1, 0, 0)),
                     outputs={"rgb": "mujoco.gl", "seg_link": "mujoco.gl"})
    light = Lighting(dome=DomeLight(intensity=90.), lights=(DistantLight("key", illuminance=1200.),))

    def draw(metal, base):
        scene = SceneSpec(.02, objects=[ball("test", -.65, (base,)*3, metal), ball("paint", .65, (.28, .45, .65))],
                          cameras=[cam], lighting=light)
        world = make_world(scene, physics="mujoco")
        try:
            try:
                initialize(world)
            except GraphicsUnavailable as exc:
                if environ.get("UNIENV_SIM_REQUIRE_GPU") == "1":
                    raise
                pytest.skip(str(exc))
            pipe = world.render_pipeline
            model = pipe.renderer_for_route(("mujoco", "gl")).host_model
            properties = (model.mat_rgba, model.mat_metallic, model.mat_roughness, model.mat_specular,
                          model.mat_shininess, model.light_specular)
            before = [array.copy() for array in properties]
            result = pipe.render(["cam"])["cam"]
            for old, array in zip(before, properties):
                np.testing.assert_array_equal(old, array)
            return np.asarray(result["rgb"])[0].copy(), np.asarray(result["seg_link"])[0].copy()
        finally:
            world.close()

    old, labels = draw(0., .55)
    metal, new_labels = draw(1., .55)
    dark, _ = draw(0., .55 * .42)  # same diffuse/ambient response, no lobe
    np.testing.assert_array_equal(labels, new_labels)
    paint, subject = labels[:, 76:] != 0, labels[:, :76] != 0
    assert paint.sum() > 400 and subject.sum() > 400
    np.testing.assert_array_equal(old[:, 76:][paint], metal[:, 76:][paint])
    old, metal, dark = (rgb[:, :76, 0][subject].astype(int) for rgb in (old, metal, dark))
    assert np.median(metal) < np.median(old) - 10
    assert np.count_nonzero(metal > dark + 10) > 20  # localized highlight, not just darkened paint


@pytest.mark.parametrize('native', [False, True])
def test_gl_srgb_textures(tmp_path, native):
    from unienv_sim.conformance.render_probes import check_mjcf_color_cards

    try:
        check_mjcf_color_cards(tmp_path, 'mujoco.gl', native=native)
    except GraphicsUnavailable as exc:
        if environ.get('UNIENV_SIM_REQUIRE_GPU') == '1':
            raise
        pytest.skip(str(exc))


@pytest.mark.parametrize('encoding', ['', 'colorspace="sRGB"'])
def test_native_mjcf_color_and_data_sharing_one_image(tmp_path, encoding):
    import mujoco as mj
    from PIL import Image
    from unienv_sim_mujoco.model import native_spec

    Image.new('RGB', (8, 8), (32, 64, 128)).save(tmp_path / 'map.png')
    path = tmp_path / 'maps.xml'
    path.write_text(f'''<mujoco><asset>
      <texture name="map" type="2d" file="map.png" {encoding}/>
      <texture name="raw" type="2d" file="map.png" colorspace="linear"/>
      <material name="paint"><layer role="rgb" texture="map"/><layer role="roughness" texture="map"/></material>
      <material name="lamp"><layer role="emissive" texture="map"/></material>
      <material name="linear" texture="raw"/>
    </asset></mujoco>''')
    model = native_spec(path).compile()
    role = mj.mjtTextureRole
    color = model.mat_texid[0, role.mjTEXROLE_RGB]
    assert model.mat_texid[1, role.mjTEXROLE_EMISSIVE] == color
    assert model.tex_colorspace[color] == int(mj.mjtColorSpace.mjCOLORSPACE_SRGB)
    assert model.tex_colorspace[model.mat_texid[0, role.mjTEXROLE_ROUGHNESS]] == int(mj.mjtColorSpace.mjCOLORSPACE_LINEAR)
    assert model.tex_colorspace[model.mat_texid[2, role.mjTEXROLE_RGB]] == int(mj.mjtColorSpace.mjCOLORSPACE_LINEAR)


def test_gl_cloth_material_repeats_and_reports_approximations(tmp_path):
    from unienv_sim import ClothGrid, DeformableSpec
    from unienv_sim.conformance.render_probes import check_cloth_tile, cloth_tile

    cloth = DeformableSpec("towel", "cloth", ClothGrid((.56, .56), (9, 9)), pose=Pose((0., 0., .4)),
                           color=(0., 0., 0., 0.), visual_material=cloth_tile(tmp_path), uv_tile_m=.14)
    cam = CameraSpec("cam", (640, 480), Intrinsics(600, 600, 319.5, 239.5),
                     pose=Pose((0., 0., 1.3), (0., 1., 0., 0.)), outputs={"rgb": "mujoco.gl"})
    world = make_world(SceneSpec(.001, cameras=[cam], deformables=[cloth]), physics="mujoco")
    try:
        try:
            initialize(world)
            check_cloth_tile(world.render_pipeline.render(["cam"])["cam"])
        except GraphicsUnavailable as exc:
            if environ.get("UNIENV_SIM_REQUIRE_GPU") == "1":
                raise
            pytest.skip(str(exc))
        rows = world.render_adapter_decisions(world.sampled_scene(), ["gl"])
        rules = {r["rule_id"] for r in rows if r["subject_id"] == "deformable/towel"}
        assert {"material.normal_texture.drop", "material.metallic_roughness_texture.texture_mean",
                "material.occlusion_texture.occlusion"} <= rules
    finally:
        world.close()
