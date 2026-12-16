"""Small USD shader graphs covering portable material sampling and export.

Each test builds an independent reproduction; set --basetemp to retain the
USDA and its 2x2 input textures for inspection with OpenUSD.
"""
from types import SimpleNamespace

import numpy as np
import pytest

from unienv_sim.assets._texture_sampling import baked_samples
from unienv_sim.assets.convert import AssetError
from unienv_sim.assets.exporters._mesh import image, material, visuals
from unienv_sim.assets.importers.usd import USDImporter
from unienv_sim.assets.ir import AssetIR


@pytest.fixture
def graph(tmp_path):
    pytest.importorskip('pxr')
    pytest.importorskip('trimesh')
    from pxr import Sdf, Usd, UsdGeom, UsdShade

    t = Sdf.ValueTypeNames
    source = tmp_path/'repro.usda'
    stage = Usd.Stage.CreateNew(str(source))
    geo = UsdGeom.Mesh.Define(stage, '/Mesh')
    stage.SetDefaultPrim(geo.GetPrim())
    geo.CreateSubdivisionSchemeAttr('none')
    geo.CreatePointsAttr([(0, 0, 0), (1, 0, 0), (0, 1, 0)])
    geo.CreateFaceVertexCountsAttr([3])
    geo.CreateFaceVertexIndicesAttr([0, 1, 2])
    UsdGeom.PrimvarsAPI(geo).CreatePrimvar('st', t.TexCoord2fArray, 'faceVarying').Set([(0, 0), (1, 0), (0, 1)])
    subset = UsdShade.MaterialBindingAPI.Apply(geo.GetPrim()).CreateMaterialBindSubset('Finish', [0])
    mat = UsdShade.Material.Define(stage, '/Mat')
    shader = UsdShade.Shader.Define(stage, '/Mat/Surface')
    shader.CreateIdAttr('UsdPreviewSurface')
    mat.CreateSurfaceOutput().ConnectToSource(shader.ConnectableAPI(), 'surface')
    UsdShade.MaterialBindingAPI.Apply(subset.GetPrim()).Bind(mat)
    uv = UsdShade.Shader.Define(stage, '/Mat/UV')
    uv.CreateIdAttr('UsdPrimvarReader_float2')
    uv.CreateInput('varname', t.Token).Set('st')
    uv.CreateOutput('result', t.Float2)

    def add(name, channel, *, pixels=None, path=None, srgb=False, rotate=0., scale=(1., 1.),
            shift=(0., 0.), controls=None, fallback=None):
        from PIL import Image

        node = UsdShade.Shader.Define(stage, '/Mat/'+name+'_tex')
        node.CreateIdAttr('UsdUVTexture')
        if pixels is not None:
            path = name+'.png'
            Image.fromarray(np.uint8(pixels)).save(tmp_path/path)
        if path is not None:
            node.CreateInput('file', t.Asset).Set(Sdf.AssetPath(path))
        if fallback is not None:
            node.CreateInput('fallback', t.Float4).Set(fallback)
        node.CreateInput('sourceColorSpace', t.Token).Set('sRGB' if srgb else 'raw')
        for wrap in ('wrapS', 'wrapT'):
            node.CreateInput(wrap, t.Token).Set('repeat')
        if controls is not None:
            node.CreateInput('scale', t.Float4).Set(controls[0])
            node.CreateInput('bias', t.Float4).Set(controls[1])
        st = uv
        if (rotate, scale, shift) != (0., (1., 1.), (0., 0.)):
            st = UsdShade.Shader.Define(stage, '/Mat/'+name+'_xf')
            st.CreateIdAttr('UsdTransform2d')
            st.CreateInput('in', t.Float2).ConnectToSource(uv.ConnectableAPI(), 'result')
            st.CreateInput('scale', t.Float2).Set(scale)
            st.CreateInput('translation', t.Float2).Set(shift)
            st.CreateInput('rotation', t.Float).Set(rotate)
            st.CreateOutput('result', t.Float2)
        node.CreateInput('st', t.Float2).ConnectToSource(st.ConnectableAPI(), 'result')
        type_ = t.Float3 if channel == 'rgb' else t.Float
        node.CreateOutput(channel, type_)
        shader.CreateInput(name, type_).ConnectToSource(node.ConnectableAPI(), channel)

    def load():
        stage.GetRootLayer().Save()
        ir = USDImporter().load(source).ir
        assert AssetIR.from_dict(ir.to_dict()).to_dict() == ir.to_dict()
        visual, = [v for l in ir.links for v in l.visuals]
        losses = []
        out = SimpleNamespace(ir=ir, loss=lambda *args: losses.append(args), memo={}, proxy=False, target='gltf',
                              context=None, options={})
        return visual, out, losses

    return add, load


PIXELS = [[[20, 40, 60, 24], [100, 110, 120, 64]],
          [[140, 150, 160, 128], [170, 190, 200, 255]]]


def test_classic_resolver_lowers_sampled_channels_before_reduction(graph, tmp_path, monkeypatch):
    mj = pytest.importorskip('mujoco')
    from dataclasses import replace
    from PIL import Image
    from unienv_sim.assets import Asset
    from unienv_sim.assets.materials import MaterialResolver
    from unienv_sim.scene.material_channels import BASE_COLOR_CHANNELS, MATERIAL_CHANNELS

    add, load = graph
    add('diffuseColor', 'rgb', pixels=PIXELS, srgb=True, rotate=90.)
    add('metallic', 'b', pixels=PIXELS, shift=(.25, 0.), controls=((1.,)*4, (0., 0., -.12, 0.)))
    add('roughness', 'g', fallback=(0., .25, 0., 1.))
    geom, out, _ = load()
    baked = baked_samples(out, geom, image)
    monkeypatch.setenv('UNIENV_SIM_CACHE', str(tmp_path/'cache'))
    portable = MaterialResolver('portable', (), MATERIAL_CHANNELS)
    assert portable(geom.material, geom.name, out.ir) == geom.material
    resolver = MaterialResolver('mujoco.gl', ('mujoco.gl',), BASE_COLOR_CHANNELS,
                                classic=True, classic_pbr_factors=True)
    resolved = resolver(geom.material, geom.name, out.ir)
    assert resolved.texture_samples == ()
    assert resolved.metallic_texture is None and resolved.roughness_texture is None
    assert resolved.metallic == pytest.approx(np.asarray(baked['metallic_texture']).mean() / 255)
    assert resolved.roughness == pytest.approx(64 / 255)
    with Image.open(resolved.base_color_texture) as base:
        np.testing.assert_array_equal(base, baked['base_color_texture'])
    ir = replace(out.ir, links=tuple(replace(link, visuals=tuple(replace(v, material=resolved) for v in link.visuals))
                                    for link in out.ir.links))
    xml = Asset(ir).export('mjcf', tmp_path/'export', role='render').path
    model = mj.MjModel.from_xml_path(str(xml))
    assert model.mat_metallic[0] == pytest.approx(resolved.metallic, abs=1e-6)
    assert model.mat_roughness[0] == pytest.approx(resolved.roughness, abs=1e-6)
    assert model.mat_texid[0, int(mj.mjtTextureRole.mjTEXROLE_RGB)] >= 0


def test_diffuse_uv_rotation_uses_usd_transform_order(graph):
    add, load = graph
    add('diffuseColor', 'rgb', pixels=PIXELS, srgb=True, rotate=90., scale=(2., 1.), shift=(.25, 0.))
    geom, out, _ = load()
    m, = geom.material.texture_samples
    # For the first corner of our result chart the sampler starts at (.25,0).
    assert m.uv == pytest.approx((0., -1., .25, 1., 0., 0.))
    assert geom.geometry.texcoords[0][1] == (2., 0.)
    bake = np.asarray(baked_samples(out, geom, image)['base_color_texture'])
    assert bake.shape == (2, 2, 3)
    assert not np.array_equal(bake, np.asarray(PIXELS)[..., :3])


def test_metallic_nonuniform_scale_can_share_mesh_coordinates(graph):
    add, load = graph
    add('metallic', 'b', pixels=PIXELS, scale=(3., 2.), shift=(.5, .25))
    geom, out, _ = load()
    assert geom.geometry.texcoords[0] == ((.5, .25), (3.5, .25), (.5, 2.25))
    assert np.array_equal(np.asarray(baked_samples(out, geom, image)['metallic_texture']), np.asarray(PIXELS)[..., 2])


def test_independent_uv_transforms_evaluate_same_source_coordinates(graph):
    add, load = graph
    add('diffuseColor', 'rgb', pixels=PIXELS, srgb=True, scale=(1.5, 1.))
    add('roughness', 'g', pixels=PIXELS)
    geom, out, _ = load()
    x, y = geom.geometry.texcoords[0][1]
    for sample in geom.material.texture_samples:
        u, v = np.asarray(sample.uv).reshape(2, 3) @ (x, y, 1)
        assert (u, v) == pytest.approx((1.5 if sample.field.startswith('base') else 1., 0.))
    imgs = baked_samples(out, geom, image)
    assert set(imgs) == {'base_color_texture', 'roughness_texture'}


def test_normal_scale_bias_is_applied_in_tangent_space(graph):
    add, load = graph
    add('normal', 'rgb', pixels=[[[128, 204, 230]]], controls=((2, -2, 2, 1), (-1, 1, -1, 0)))
    geom, out, _ = load()
    rgb = np.asarray(baked_samples(out, geom, image)['normal_texture'])[0, 0]
    assert rgb[0] == 128 and rgb[1] < 64 and rgb[2] > 220


def test_separate_roughness_metallic_sources_pack_correct_channels(graph):
    add, load = graph
    add('roughness', 'g', pixels=PIXELS)
    add('metallic', 'b', pixels=[[[42, 2, 173]]]*2)
    geom, out, _ = load()
    mesh, = visuals(out, geom)
    rgb = np.asarray(material(mesh).metallicRoughnessTexture)
    assert np.array_equal(rgb[..., 1], np.asarray(PIXELS)[..., 1])
    assert np.all(rgb[..., 2] == 173)


def test_opacity_alpha_is_not_multiplied_by_diffuse_image_alpha(graph):
    add, load = graph
    add('diffuseColor', 'rgb', pixels=PIXELS, srgb=True)
    add('opacity', 'a', pixels=PIXELS, srgb=True)
    geom, out, _ = load()
    mesh, = visuals(out, geom)
    assert geom.material.alpha_mode == 'blend'
    assert np.array_equal(np.asarray(material(mesh).baseColorTexture)[..., 3], np.asarray(PIXELS)[..., 3])


def test_empty_normal_sampler_preserves_static_fallback(graph):
    add, load = graph
    add('normal', 'rgb', fallback=(0, 0, 1, 1))
    geom, out, _ = load()
    assert geom.material.normal_texture is None
    assert baked_samples(out, geom, image)['normal_texture'].getpixel((0, 0)) == (128, 128, 255)


def test_nonempty_unresolved_normal_file_is_still_refused(graph):
    add, load = graph
    add('normal', 'rgb', path='absent.png', fallback=(0, 0, 1, 1))
    with pytest.raises(AssetError, match='missing resolved texture for normal'):
        load()


@pytest.mark.parametrize("target", ["gltf", "usd", "mjcf"])
def test_extended_shader_samples_reach_public_render_export(graph, tmp_path, target):
    from unienv_sim.assets import Asset

    if target == "mjcf":
        pytest.importorskip("mujoco")
    add, load = graph
    add('diffuseColor', 'rgb', pixels=PIXELS, srgb=True, rotate=90.)
    add('opacity', 'a', pixels=PIXELS, srgb=True)
    add('normal', 'rgb', fallback=(0, 0, 1, 1))
    geom, ctx, _ = load()
    out = tmp_path / target
    Asset(ctx.ir).export(target, out, role='render')
    files = [p for p in out.glob('asset.*') if p.is_file()]
    assert len(files) == 1 and files[0].stat().st_size > 0
    if target != 'gltf':
        from PIL import Image

        pngs = list((out/'resources').glob('*.png'))
        assert any(Image.open(p).convert('RGB').getpixel((0, 0)) == (128, 128, 255) for p in pngs)


def test_quarter_turn_preserves_exact_srgb_texels(graph):
    add, load = graph
    add('diffuseColor', 'rgb', pixels=PIXELS, srgb=True, rotate=90.)
    geom, out, _ = load()
    img = baked_samples(out, geom, image)['base_color_texture']
    assert np.array_equal(np.asarray(img), np.rot90(np.asarray(PIXELS)[..., :3], k=-1))


def _import_graph(graph, tmp_path, *, subset=False, interface=False, animated=False, connected=False,
                  omit_wrap=False, identity=False, **transform):
    from pxr import Sdf, Usd, UsdPhysics, UsdShade

    add, save = graph
    add('diffuseColor', 'rgb', pixels=PIXELS, srgb=True, **transform)
    save()
    path = tmp_path / 'repro.usda'
    stage = Usd.Stage.Open(str(path))
    prim = stage.GetDefaultPrim()
    material = UsdShade.Material.Get(stage, '/Mat')
    if not subset:
        stage.RemovePrim('/Mesh/Finish')
        UsdShade.MaterialBindingAPI(prim).Bind(material)
        UsdPhysics.CollisionAPI.Apply(prim)
    if interface:
        source = material.CreateInput('frame:stPrimvarName', Sdf.ValueTypeNames.Token)
        source.Set('st')
        var = UsdShade.Shader.Get(stage, '/Mat/UV').GetInput('varname')
        var.GetAttr().Clear()
        var.ConnectToSource(source)
    if omit_wrap:
        stage.GetPrimAtPath('/Mat/diffuseColor_tex').RemoveProperty('inputs:wrapS')
    if animated or connected or identity:
        scale = UsdShade.Shader.Get(stage, '/Mat/diffuseColor_xf').GetInput('scale')
    if identity:
        scale.Set((1., 1.))
    if animated:
        scale.Set((1., 1.), 0.)
        scale.Set((2., 2.), 1.)
    if connected:
        source = material.CreateInput('scale', Sdf.ValueTypeNames.Float2)
        source.Set((2., 2.))
        scale.ConnectToSource(source)
    stage.GetRootLayer().Save()
    return USDImporter().load(path)


def test_ordinary_transformed_mesh_keeps_raw_collision_coordinates(graph, tmp_path):
    result = _import_graph(graph, tmp_path, scale=(.0342, .0342))
    link, = result.ir.links
    raw = ((0., 0.), (1., 0.), (0., 1.))
    assert link.collisions[0].geometry.texcoords == (raw,)
    np.testing.assert_allclose(link.visuals[0].geometry.texcoords[0], np.multiply(raw, .0342))
    assert not link.visuals[0].material.texture_samples
    assert int(result.ir.provenance.importer_version) >= 32


@pytest.mark.parametrize('subset', [False, True])
def test_varname_from_constant_material_interface(graph, tmp_path, subset):
    result = _import_graph(graph, tmp_path, subset=subset, interface=True, scale=(3., 3.))
    assert result.ir.links[0].visuals[0].geometry.texcoords[0][1] == (3., 0.)


def test_ordinary_transform_has_extended_samples(graph, tmp_path):
    result = _import_graph(graph, tmp_path, rotate=90., scale=(2., 1.), shift=(.25, 0.))
    visual, = result.ir.links[0].visuals
    sample, = visual.material.texture_samples
    assert sample.uv == pytest.approx((0., -1., .25, 1., 0., 0.))
    assert visual.geometry.texcoords[0][1] == (2., 0.)


@pytest.mark.parametrize('control', ['animated', 'connected'])
def test_ordinary_unsupported_control_uses_raw_st_and_warns_once(graph, tmp_path, control):
    result = _import_graph(graph, tmp_path, scale=(2., 2.), identity=True, **{control: True})
    loss, = [e for e in result.loss.entries if e.feature == 'usd_texture_transform']
    assert 'UV transform' in loss.detail
    assert loss.category == 'approximated'
    visual, = result.ir.links[0].visuals
    assert visual.geometry.texcoords[0] == ((0., 0.), (1., 0.), (0., 1.))
    assert visual.material.base_color_texture == 'diffuseColor.png'


@pytest.mark.parametrize('scale', [1., 2.])
def test_missing_wrap_only_warns_when_a_transform_is_ignored(graph, tmp_path, scale):
    result = _import_graph(graph, tmp_path, omit_wrap=True, scale=(scale, scale))
    losses = [e for e in result.loss.entries if e.feature == 'usd_texture_transform']
    assert len(losses) == int(scale != 1.)
    assert result.ir.provenance.importer_version == '19'
    visual, = result.ir.links[0].visuals
    assert visual.material.base_color_texture == 'diffuseColor.png'
    assert not visual.material.texture_samples
    assert visual.geometry.texcoords[0] == ((0., 0.), (1., 0.), (0., 1.))


def test_ordinary_tint_without_uv_transform_preserves_legacy_material(graph, tmp_path):
    result = _import_graph(graph, tmp_path, controls=((.5, .25, .125, 1.), (0.,)*4))
    visual, = result.ir.links[0].visuals
    assert visual.material.base_color == (.5, .25, .125, 1.)
    assert not visual.material.texture_samples
    assert result.ir.provenance.importer_version == '19'
    assert 'usd_texture_transform' not in result.loss.features()


def test_ordinary_static_identity_transform_preserves_legacy_tint(graph, tmp_path):
    result = _import_graph(graph, tmp_path, scale=(2., 2.), identity=True,
                           controls=((.5, .25, .125, 1.), (0.,)*4))
    visual, = result.ir.links[0].visuals
    assert visual.material.base_color == (.5, .25, .125, 1.)
    assert not visual.material.texture_samples
    assert result.ir.provenance.importer_version == '19'
    assert 'usd_texture_transform' not in result.loss.features()
