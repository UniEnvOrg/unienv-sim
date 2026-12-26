"""Dielectric transmission stays separate from cutout coverage."""
import json
from dataclasses import replace

import pytest
from PIL import Image

from unienv_sim.assets import Asset, AssetIR, Box, Link, PBRMaterial, VisualGeom, get_exporter
from unienv_sim.assets.importers.usd import USDImporter


@pytest.fixture
def pane(tmp_path):
    pytest.importorskip('pxr')
    from pxr import Sdf, Usd, UsdGeom, UsdShade

    path = tmp_path / 'pane.usda'
    t = Sdf.ValueTypeNames
    stage = Usd.Stage.CreateNew(str(path))
    mesh = UsdGeom.Mesh.Define(stage, '/Pane')
    stage.SetDefaultPrim(mesh.GetPrim())
    mesh.CreateSubdivisionSchemeAttr('none')
    mesh.CreatePointsAttr([(0, 0, 0), (1, 0, 0), (0, 1, 0)])
    mesh.CreateFaceVertexCountsAttr([3])
    mesh.CreateFaceVertexIndicesAttr([0, 1, 2])
    UsdGeom.PrimvarsAPI(mesh).CreatePrimvar('st', t.TexCoord2fArray, 'vertex').Set([(0, 0), (1, 0), (0, 1)])
    mat = UsdShade.Material.Define(stage, '/Glass')
    mdl = UsdShade.Shader.Define(stage, '/Glass/MDL')
    mdl.SetSourceAsset(Sdf.AssetPath('OmniGlass.mdl'), 'mdl')
    mat.CreateSurfaceOutput('mdl').ConnectToSource(mdl.ConnectableAPI(), 'out')
    preview = UsdShade.Shader.Define(stage, '/Glass/Preview')
    preview.CreateIdAttr('UsdPreviewSurface')
    preview.CreateInput('diffuseColor', t.Color3f).Set((1., 0., 0.))
    mat.CreateSurfaceOutput().ConnectToSource(preview.ConnectableAPI(), 'surface')
    UsdShade.MaterialBindingAPI.Apply(mesh.GetPrim()).Bind(mat)
    Image.new('RGBA', (2, 2), (255, 64, 0, 128)).save(tmp_path / 'tile.png')

    def load(*, subset=False, **inputs):
        if subset:
            mdl.SetSourceAssetSubIdentifier('OmniGlass', 'mdl')
            part = UsdShade.MaterialBindingAPI(mesh.GetPrim()).CreateMaterialBindSubset('Pane', [0])
            UsdShade.MaterialBindingAPI.Apply(part.GetPrim()).Bind(mat)
        for name, value in inputs.items():
            kind = {str: t.Asset, tuple: t.Color3f, float: t.Float, bool: t.Bool}[type(value)]
            if kind == t.Color3f and len(value) == 2:
                kind = t.Float2
            mdl.CreateInput(name, kind).Set(Sdf.AssetPath(value) if kind == t.Asset else value)
        stage.GetRootLayer().Save()
        result = USDImporter().load(path)
        visual, = [v for link in result.ir.links for v in link.visuals]
        return visual.material, visual.geometry.texcoords[0], result

    return load


def test_glass_uses_mdl_not_opaque_preview(pane):
    m, uv, result = pane(subset=True, glass_color=(.25, .5, 1.), glass_color_texture='tile.png', glass_ior=2.,
                         frosting_roughness=.25, cutout_opacity=.05, depth=.1, thin_walled=True,
                         texture_scale=(2., 2.), normal_map_texture='tile.png', normal_map_strength=2.,
                         flip_tangent_v=True)
    assert result.ir.provenance.importer_version == '37'
    assert (m.transmission, m.ior, m.metallic, m.roughness) == (1., 2., 0., .25)
    assert m.base_color == (.25, .5, 1., 1.) and m.alpha_mode == 'blend'
    assert m.base_color_texture == m.normal_texture == 'tile.png'
    assert uv[1] == (2., 0.)
    normal = next(s for s in m.texture_samples if s.field == 'normal_texture')
    assert normal.scale[:3] == (4., 4., 2.) and normal.bias[:3] == (-2., -2., -1.)
    assert {'omniglass_transmission', 'omniglass_inputs', 'omniglass_absorption',
            'omniglass_thin_walled'} <= set(result.loss.features())


@pytest.mark.parametrize('orm', [True, False])
@pytest.mark.parametrize('influence', [0., .5, 1.])
def test_glass_uses_only_roughness_channel(pane, orm, influence):
    options = (dict(ORM_texture='tile.png', reflection_roughness_texture_influence=influence) if orm else
               dict(roughness_texture='tile.png', roughness_texture_influence=influence))
    m, _, result = pane(enable_ORM_texture=orm, frosting_roughness=.25, **options)
    assert m.metallic == 0. and m.metallic_roughness_texture is None
    assert m.roughness == (1. if influence else .25)
    assert m.roughness_texture == ('tile.png' if influence else None)
    if orm and influence:
        assert m.texture_samples[0].channel == 'g'
    assert ('omniglass_inputs' in result.loss.features()) == (influence == .5)


def test_fractional_coverage_and_alpha_mask(pane):
    m, _, _ = pane(enable_opacity=True, cutout_opacity=.125)
    assert m.base_color[3] == .125 and m.alpha_mode == 'blend'
    m, _, _ = pane(enable_opacity=True, opacity_threshold=.25, cutout_opacity_texture='tile.png')
    assert m.opacity_texture == 'tile.png' and m.alpha_mode == 'mask'
    assert m.base_color[3] == 1. and m.alpha_cutoff == .25
    assert m.texture_samples[0].channel == 'a'


@pytest.mark.parametrize('missing', [True, False])
def test_unavailable_glass_texture_keeps_preview(pane, tmp_path, missing):
    if not missing:
        (tmp_path / 'bad.png').write_bytes(b'not a PNG')
    m, _, result = pane(glass_color_texture='bad.png')
    assert m.transmission == 0. and m.base_color == (1., 0., 0., 1.)
    assert 'omniglass_preview_fallback' in result.loss.features()
    assert result.ir.provenance.importer_version != '37'


def _asset(m):
    return AssetIR('pane', 'pane', (Link('pane', visuals=(VisualGeom('glass', Box((1., 1., .1)), material=m),)),))


def test_material_defaults_keep_pre_glass_hash():
    m = PBRMaterial(base_color=(.25, .5, .75, 1.), roughness=.2)
    old = 'bfb8e53af262645f3269f5fa89311425abc4d3c8122cc4af05f419aa844855f9'
    assert _asset(m).content_hash() == old
    assert _asset(replace(m, transmission=1.)).content_hash() != old
    assert _asset(replace(m, ior=1.6)).content_hash() != old


def test_glb_records_both_extensions_only_for_transmitting_materials(tmp_path):
    pytest.importorskip('trimesh')
    for name, transmission in [('glass', .75), ('opaque', 0.)]:
        result = get_exporter('gltf').export(_asset(PBRMaterial(transmission=transmission, ior=1.6)),
                                             tmp_path / name, role='render')
        data = result.path.read_bytes()
        tree = json.loads(data[20:20+int.from_bytes(data[12:16], 'little')])
        expected = {'KHR_materials_transmission': {'transmissionFactor': .75},
                    'KHR_materials_ior': {'ior': 1.6}} if transmission else {}
        assert tree['materials'][0].get('extensions', {}) == expected
        assert set(tree.get('extensionsUsed', [])) == set(expected)


def test_materialx_glass_only_for_transmitting_materials(tmp_path):
    pytest.importorskip('pxr')
    from pxr import Usd, UsdShade

    exporter = get_exporter('usd')
    for name, transmission in [('glass', .75), ('opaque', 0.)]:
        tint = (.35, .75, .95)
        ir = _asset(PBRMaterial(transmission=transmission, base_color=(*tint, 1.), ior=1.6, roughness=.2))
        assert bool(exporter.cache_tags(ir, 'render')) == bool(transmission)
        result = exporter.export(ir, tmp_path / name, role='render')
        stage = Usd.Stage.Open(str(result.path))
        mat, = [UsdShade.Material(p) for p in stage.Traverse() if p.IsA(UsdShade.Material)]
        assert mat.ComputeSurfaceSource()[0].GetIdAttr().Get() == 'UsdPreviewSurface'
        assert bool(mat.GetSurfaceOutput('mtlx')) == bool(transmission)
        if transmission:
            shader = mat.ComputeSurfaceSource('mtlx')[0]
            assert shader.GetIdAttr().Get() == 'ND_open_pbr_surface_surfaceshader'
            assert shader.GetInput('transmission_weight').Get() == .75
            assert shader.GetInput('transmission_color').Get() == pytest.approx(tuple(c**.5 for c in tint))
            assert shader.GetInput('specular_ior').Get() == pytest.approx(1.6)
            assert shader.GetInput('specular_roughness').Get() == pytest.approx(.2)


@pytest.mark.parametrize('roughness,alpha', [(0., .25), (.5, .4375), (1., .45)])
def test_transmission_uses_same_alpha_in_mjcf_and_usd(tmp_path, roughness, alpha):
    mj = pytest.importorskip('mujoco')
    pytest.importorskip('pxr')
    from pxr import Usd

    m = PBRMaterial(transmission=1., ior=1.6, alpha_mode='blend', base_color=(1., 1., 1., .25), roughness=roughness)
    ir = _asset(m)
    for target in ('mjcf', 'usd'):
        result = get_exporter(target).export(ir, tmp_path / target, role='render')
        assert 'glass_approximated_as_alpha' in result.loss.features()
        if target == 'mjcf':
            native = mj.MjModel.from_xml_path(str(result.path))
            assert native.mat_rgba[0] == pytest.approx((1., 1., 1., .25*alpha))
        else:
            stage = Usd.Stage.Open(str(result.path))
            assert not any(p.HasAttribute('outputs:mtlx:surface') for p in stage.Traverse())
            shader, = [p for p in stage.Traverse() if p.GetName() == 'Preview']
            assert shader.GetAttribute('inputs:opacity').Get() == pytest.approx(.25*alpha)
            assert shader.GetAttribute('inputs:ior').Get() == pytest.approx(1.6)


@pytest.mark.parametrize('tint', [(1., 1., 1.), (.394,)*3, (.2, .1, .05)])
def test_mapped_roughness_and_tinted_glass_reach_mujoco(pane, tmp_path, tint):
    mj = pytest.importorskip('mujoco')
    pane(enable_ORM_texture=True, ORM_texture='tile.png', glass_color=tint)
    asset = Asset.load(tmp_path / 'pane.usda')
    for variant in ('gl', 'filament'):
        path = asset.handle('mujoco', 'render', variant=variant).file('mjcf')
        native = mj.MjModel.from_xml_path(str(path))
        y = sum(a*b for a, b in zip(tint, (.2126, .7152, .0722)))
        alpha = min(.9, max(1. - y*y, .25 + .75*(64/255)**2))
        assert native.mat_rgba[0] == pytest.approx((*[c*y for c in tint], alpha), abs=1e-6)


def test_texture_alpha_survives_orm_and_cutoff_precedes_transmission(pane, tmp_path):
    pytest.importorskip('trimesh')
    from pxr import Usd

    for name, threshold, expected in [('blend', 0., 128), ('keep', .5, 255), ('cut', .6, 0)]:
        _, _, result = pane(enable_ORM_texture=True, ORM_texture='tile.png', glass_color_texture='tile.png',
                            enable_opacity=True, opacity_threshold=threshold)
        export = get_exporter('usd').export(result.ir, tmp_path / name, role='render')
        stage = Usd.Stage.Open(str(export.path))
        assert not any(p.HasAttribute('outputs:mtlx:surface') for p in stage.Traverse())
        tex, = [p for p in stage.Traverse() if p.GetName() == 'BaseColor']
        with Image.open(tex.GetAttribute('inputs:file').Get().resolvedPath) as img:
            assert img.getchannel('A').getextrema() == (expected, expected)
        assert tex.GetAttribute('inputs:scale').Get()[3] == pytest.approx(.25 + .75*(64/255)**2)


def test_opaque_only_consumer_drops_glass_channels():
    from unienv_sim.assets.materials import MaterialResolver
    from unienv_sim.scene.material_channels import BASE_COLOR_CHANNELS

    tinted = (.1, .2, .3, 1.)
    glass = PBRMaterial(transmission=1., ior=1.7, base_color=tinted, alpha_mode='blend')
    resolver = MaterialResolver('opaque', ('*',), BASE_COLOR_CHANNELS)
    assert resolver(glass, 'pane') == PBRMaterial(base_color=tinted)


def test_patch_glass_fields_without_replacing_the_material():
    from unienv_sim.assets.overrides import AssetOverrides, LinkOverride, MaterialOverride, apply_overrides

    patch = MaterialOverride(transmission=.75, ior=1.6)
    old = PBRMaterial(name='tinted', base_color=(.8, .3, .2, 1.))
    result, _ = apply_overrides(_asset(old), AssetOverrides(links={'pane': LinkOverride(material=patch)}))
    assert result.links[0].visuals[0].material == replace(old, transmission=.75, ior=1.6)


@pytest.mark.parametrize('threshold,alpha', [(.5, .25), (.6, 0.)])
def test_scalar_mask_precedes_mjcf_glass_blending(tmp_path, threshold, alpha):
    mj = pytest.importorskip('mujoco')
    glass = PBRMaterial(transmission=1., alpha_mode='mask', alpha_cutoff=threshold,
                        base_color=(1., 1., 1., .5), roughness=0.)
    path = get_exporter('mjcf').export(_asset(glass), tmp_path / 'render', role='render').path
    native = mj.MjModel.from_xml_path(str(path))
    assert native.mat_rgba[0, 3] == pytest.approx(alpha)
