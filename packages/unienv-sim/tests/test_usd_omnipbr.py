"""Paired SimReady surfaces: USD inputs are data, not executable MDL."""
import numpy as np
import pytest

from unienv_sim.assets._texture_sampling import sample_images
from unienv_sim.assets.importers.usd import USDImporter


@pytest.fixture
def surface(tmp_path):
    pytest.importorskip('pxr')
    from pxr import Sdf, Usd, UsdGeom, UsdShade

    t = Sdf.ValueTypeNames
    source = tmp_path/'asset.usda'
    stage = Usd.Stage.CreateNew(str(source))
    mesh = UsdGeom.Mesh.Define(stage, '/Mesh')
    stage.SetDefaultPrim(mesh.GetPrim())
    mesh.CreateSubdivisionSchemeAttr('none')
    mesh.CreatePointsAttr([(0, 0, 0), (1, 0, 0), (0, 1, 0)])
    mesh.CreateFaceVertexCountsAttr([3])
    mesh.CreateFaceVertexIndicesAttr([0, 1, 2])
    UsdGeom.PrimvarsAPI(mesh).CreatePrimvar('st', t.TexCoord2fArray, 'vertex').Set([(0, 0), (1, 0), (0, 1)])
    mat = UsdShade.Material.Define(stage, '/Mat')
    mdl = UsdShade.Shader.Define(stage, '/Mat/Shader')
    mdl.SetSourceAsset(Sdf.AssetPath('OmniPBR.mdl'), 'mdl')
    mat.CreateSurfaceOutput('mdl').ConnectToSource(mdl.ConnectableAPI(), 'out')
    preview = UsdShade.Shader.Define(stage, '/Mat/Preview')
    preview.CreateIdAttr('UsdPreviewSurface')
    preview.CreateInput('roughness', t.Float).Set(.9)
    uv = UsdShade.Shader.Define(stage, '/Mat/UV')
    uv.CreateIdAttr('UsdPrimvarReader_float2')
    uv.CreateOutput('result', t.Float2)
    tex = UsdShade.Shader.Define(stage, '/Mat/Tex')
    tex.CreateIdAttr('UsdUVTexture')
    tex.CreateInput('file', t.Asset).Set(Sdf.AssetPath('preview.png'))
    tex.CreateInput('wrapS', t.Token).Set('repeat')
    tex.CreateInput('wrapT', t.Token).Set('repeat')
    preview.CreateInput('diffuseColor', t.Color3f).ConnectToSource(tex.ConnectableAPI(), 'rgb')
    mdl.CreateInput('reflection_roughness_constant', t.Float).Set(.2)

    def load(*, paired=True, sync=False, primvar='st', subset=False, transform=False, glow=None, **inputs):
        if paired:
            if glow == 'fileless':
                empty = UsdShade.Shader.Define(stage, '/Mat/Empty')
                empty.CreateIdAttr('UsdUVTexture')
                empty.CreateInput('wrapS', t.Token).Set('repeat')
                empty.CreateInput('wrapT', t.Token).Set('repeat')
                empty.CreateInput('st', t.Float2).ConnectToSource(uv.ConnectableAPI(), 'result')
                preview.CreateInput('emissiveColor', t.Color3f).ConnectToSource(empty.ConnectableAPI(), 'rgb')
            elif glow in ('texture', 'hdr_texture'):
                if glow == 'hdr_texture':
                    tex.CreateInput('scale', t.Float4).Set((4., 2., .125, 1.))
                preview.CreateInput('emissiveColor', t.Color3f).ConnectToSource(tex.ConnectableAPI(), 'rgb')
            elif glow is not None:
                preview.CreateInput('emissiveColor', t.Color3f).Set(glow)
            if 'opacity_texture' in inputs:
                preview.CreateInput('opacity', t.Float).ConnectToSource(tex.ConnectableAPI(), 'a')
            mat.CreateSurfaceOutput().ConnectToSource(preview.ConnectableAPI(), 'surface')
            mat.GetPrim().CreateAttribute('pbr_needs_sync', t.Bool).Set(sync)
        uv.CreateInput('varname', t.Token).Set(primvar)
        reader = uv
        if transform:
            reader = UsdShade.Shader.Define(stage, '/Mat/Transform')
            reader.CreateIdAttr('UsdTransform2d')
            reader.CreateInput('in', t.Float2).ConnectToSource(uv.ConnectableAPI(), 'result')
            reader.CreateInput('scale', t.Float2).Set((2., 2.))
        tex.CreateInput('st', t.Float2).ConnectToSource(reader.ConnectableAPI(), 'result')
        binding = UsdShade.MaterialBindingAPI.Apply(mesh.GetPrim())
        if subset:
            part = binding.CreateMaterialBindSubset('Paint', [0])
            binding = UsdShade.MaterialBindingAPI.Apply(part.GetPrim())
        binding.Bind(mat)
        (tmp_path/'preview.png').touch()
        for name, value in inputs.items():
            kind = {str: t.Asset, tuple: t.Color3f, float: t.Float, bool: t.Bool}[type(value)]
            if kind == t.Color3f and len(value) == 2:
                kind = t.Float2
            if kind == t.Asset:
                if value != 'missing.png':
                    (tmp_path/value).touch()
                value = Sdf.AssetPath(value)
            mdl.CreateInput(name, kind).Set(value)
        stage.GetRootLayer().Save()
        result = USDImporter().load(source)
        visual, = [v for link in result.ir.links for v in link.visuals]
        assert all(e.category == 'approximated' for e in result.loss.entries if e.feature.startswith('omnipbr_'))
        return visual.material, visual, result

    return load


@pytest.mark.parametrize('subset,sync', [(False, True), (True, False)])
def test_tint_uses_original_mesh_uv_not_stale_preview_transform(surface, subset, sync):
    m, visual, result = surface(subset=subset, sync=sync, transform=True, diffuse_texture='color.png',
                                diffuse_tint=(.5, .8, 1.), albedo_brightness=.5)
    assert m.base_color_texture == 'color.png'
    assert m.base_color == pytest.approx((.25, .4, .5, 1.))
    assert visual.geometry.texcoords[0] == ((0., 0.), (1., 0.), (0., 1.))
    assert result.ir.provenance.importer_version == '36'
    assert any(f'pbr_needs_sync={sync}' in d.message for d in result.diagnostics)


@pytest.mark.parametrize('inputs,reason', [({}, 'lacks diffuse'), ({'diffuse_texture': 'missing.png'}, 'accessible'),
    ({'diffuse_texture': 'ok.png', 'primvar': 'uv1'}, 'primvar'),
    ({'diffuse_texture': 'ok.png', 'opacity_texture': 'mask.png'}, 'opacity')])
def test_fallback_keeps_whole_preview(surface, inputs, reason):
    m, _, result = surface(**inputs)
    assert (m.base_color_texture, m.roughness) == ('preview.png', pytest.approx(.9))
    if reason == 'opacity':
        assert m.opacity_texture == 'preview.png'
    entry, = [e for e in result.loss.entries if e.feature == 'omnipbr_preview_fallback']
    assert reason in entry.detail and entry.item == '/Mat'


@pytest.mark.parametrize('influence,selected', [(0., False), (.4, False), (.5, True), (1., True)])
def test_separate_texture_influence_and_constant(surface, influence, selected):
    m, _, result = surface(diffuse_color_constant=(.4, .6, 1.), diffuse_tint=(.5, 1., 1.), albedo_brightness=.5,
                           metallic_constant=.3, metallic_texture='metal.png', metallic_texture_influence=influence,
                           reflectionroughness_texture='rough.png', reflection_roughness_texture_influence=influence)
    assert m.base_color == pytest.approx((.1, .3, .5, 1.)) and not m.base_color_texture
    assert (m.metallic, m.roughness) == pytest.approx((1., 1.) if selected else (.3, .2))
    assert (m.metallic_texture, m.roughness_texture) == (('metal.png', 'rough.png') if selected else (None, None))
    assert ('omnipbr_inputs' in result.loss.features()) == (0. < influence < 1.)


@pytest.mark.parametrize('rough', [True, False])
def test_orm_single_channel_samples_alongside_color_and_normal(surface, rough):
    from PIL import Image

    orm = (dict(ORM_texture='map_orm.png', enable_ORM_texture=True) if rough else
           dict(metallic_texture='map_orm.png', reflectionroughness_texture='map_orm.png'))
    m, _, _ = surface(**orm, diffuse_texture='base.png', normalmap_texture='normal.png',
                      metallic_texture_influence=float(not rough), reflection_roughness_texture_influence=float(rough))
    assert m.metallic_roughness_texture is None and m.occlusion_texture is None
    assert (m.metallic, m.roughness) == pytest.approx((0., 1.) if rough else (1., .2))
    images = sample_images(m, 'part', lambda ref: Image.new('RGB', (1, 1), (10, 80, 200)), pytest.fail)
    field = 'roughness_texture' if rough else 'metallic_texture'
    assert images[field].getpixel((0, 0)) == (80 if rough else 200)
    for field in ('base_color_texture', 'normal_texture'):
        assert images[field].getpixel((0, 0)) == (10, 80, 200)


@pytest.mark.parametrize('enabled', [True, False])
def test_mdl_only_emission_and_ao_are_opt_in(surface, enabled):
    flags = dict(enable_emission=True, ao_to_diffuse=1.) if enabled else {}
    m, _, result = surface(paired=False, **flags, emissive_color=(.2, .3, .9), emissive_intensity=2.,
                           emissive_color_texture='emit.png', ORM_texture='orm.png', enable_ORM_texture=True,
                           albedo_add=.1, albedo_desaturation=.3)
    assert m.metallic_roughness_texture == 'orm.png'
    assert m.occlusion_texture == ('orm.png' if enabled else None)
    assert m.emissive == pytest.approx((.4, .6, 1.8) if enabled else (0., 0., 0.))
    assert m.emissive_texture == ('emit.png' if enabled else None)
    assert ('omnipbr_emission_strength' in result.loss.features()) == enabled
    assert any('albedo_add' in d.message and 'albedo_desaturation' in d.message for d in result.diagnostics)


def test_fileless_preview_emission_keeps_fallback_sample(surface):
    m, _, result = surface(subset=True, glow='fileless', diffuse_texture='base.png')
    sample, = [s for s in m.texture_samples if s.field == 'emissive_texture']
    assert sample.fallback == (0., 0., 0., 1.)
    assert m.emissive == (1., 1., 1.)
    assert m.base_color_texture == 'base.png'
    assert 'omnipbr_preview_fallback' not in result.loss.features()
    assert not any(d.code == 'TEXTURE_NOT_FOUND' for d in result.diagnostics)


@pytest.mark.parametrize('glow,inputs,color,texture', [
    ('texture', {'emissive_intensity': .5}, (1., 1., 1.), 'preview.png'),
    ((4., 2., .125), {'emissive_intensity': 5.}, (4., 2., .125), None),
    ((4., 2., .125), {'enable_emission': True}, (4., 2., .125), None),
    ((0., 0., 0.), {'emissive_intensity': .5}, (0., 0., 0.), None),
    ('texture', {}, (1., 1., 1.), 'preview.png'),
    ('hdr_texture', {'enable_emission': True}, (4., 2., .125), 'preview.png'),
    ('texture', {'enable_emission': False, 'emissive_intensity': .5}, (0., 0., 0.), None),
    ((4., 2., .125), {'enable_emission': False}, (0., 0., 0.), None),
    ((0., 0., 0.), {'enable_emission': True, 'emissive_intensity': .5}, (.25, .5, .125), 'emit.png'),
])
def test_preview_hdr_emission_unless_explicitly_disabled(surface, glow, inputs, color, texture):
    m, _, result = surface(glow=glow, diffuse_texture='base.png', emissive_color=(.5, 1., .25),
                           emissive_color_texture='emit.png', **inputs)
    assert m.emissive == color
    assert m.emissive_texture == texture
    assert ('omnipbr_emission_strength' in result.loss.features()) == (texture == 'emit.png')


@pytest.mark.parametrize('subset', [True, False])
def test_omnipbr_clockwise_rotation_about_origin_before_scale_and_offset(surface, subset):
    m, visual, result = surface(subset=subset, diffuse_texture='wood.png', texture_rotate=90.,
                                texture_scale=(2., 3.), texture_translate=(.25, .5))
    sample, = m.texture_samples
    a, b, dx, c, d, dy = sample.uv
    # Recompose the chart and sampler. In MDL +90 maps +U to -V, not +V
    # as in UsdTransform2d. The nonuniform scale applies after that rotation.
    mapped = [(a*u+b*v+dx, c*u+d*v+dy) for u, v in visual.geometry.texcoords[0]]
    assert mapped == [(.25, .5), (.25, -2.5), (2.25, .5)]
    assert 'omnipbr_inputs' not in result.loss.features()


def test_matching_scales_have_byte_identical_corner_uvs(surface):
    # Missing MDL albedo first exercises the Preview Transform2d bake.
    before, original, _ = surface(transform=True)
    after, selected, _ = surface(transform=True, diffuse_texture='wood.png', texture_scale=(2., 2.))
    assert (before.base_color_texture, after.base_color_texture) == ('preview.png', 'wood.png')
    assert original.geometry.texcoords[0][1] == (2., 0.)
    assert np.asarray(original.geometry.texcoords).tobytes() == np.asarray(selected.geometry.texcoords).tobytes()


@pytest.mark.parametrize('inputs', [{}, {'emissive_color_texture': 'emit.png'}])
def test_mdl_hdr_emission_is_not_clamped(surface, inputs):
    m, _, result = surface(diffuse_texture='base.png', enable_emission=True, emissive_intensity=5.,
                           emissive_color=(.8, .4, .1), **inputs)
    assert m.emissive == pytest.approx((4., 2., .5))
    assert m.emissive_texture == inputs.get('emissive_color_texture')
    assert 'omnipbr_emission_strength' in result.loss.features()


def test_omnipbr_uniform_scale_replaces_preview_scale(surface):
    m, visual, _ = surface(diffuse_texture='wood.png', texture_scale=(3., 3.), transform=True)
    assert visual.geometry.texcoords[0] == ((0., 0.), (3., 0.), (0., 3.))
    assert not m.texture_samples


def test_singular_transform_keeps_preview(surface):
    m, _, result = surface(diffuse_texture='wood.png', texture_scale=(0., 3.))
    assert m.base_color_texture == 'preview.png'
    assert 'omnipbr_preview_fallback' in result.loss.features()
