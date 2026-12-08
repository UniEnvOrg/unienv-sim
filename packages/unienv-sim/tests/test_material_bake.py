from pathlib import Path

import numpy as np
import pytest

from unienv_sim import Alternative, Alternatives, Asset
from unienv_sim.assets import AssetIR, Box, Link, LossEntry, LossReport, PBRMaterial, VisualGeom
from unienv_sim.assets import _material_bake as bake
from unienv_sim.assets.source_selection import loss_fallbacks
from unienv_sim.assets.materials import MaterialResolver
from unienv_sim.scene.alternatives import FallbackItem, choose
from unienv_sim.scene.material_channels import BASE_COLOR_CHANNELS, SCALAR_CHANNELS


@pytest.fixture(autouse=True)
def cache_at(tmp_path, monkeypatch):
    monkeypatch.setenv('UNIENV_SIM_CACHE', str(tmp_path / 'cache'))


def test_occlusion_bake_linear_cache_and_lazy_choice(tmp_path, monkeypatch):
    from PIL import Image

    src = tmp_path / 'ao.png'
    Image.new('L', (2, 1), 128).save(src)
    with_occlusion = PBRMaterial(base_color=(.8, .4, .2, 1.), occlusion_texture=str(src))
    flat = PBRMaterial(base_color=(.1, .2, .3, 1.))
    resolver = MaterialResolver('render', ('render',), BASE_COLOR_CHANNELS)
    options = Alternatives(Alternative(10, with_occlusion, 'rich'), Alternative(0, flat, 'native'))
    assert resolver(options, 'part') == flat
    assert not (tmp_path / 'cache/materials').exists()
    baked = resolver(with_occlusion, 'part')
    baked_path = Path(baked.base_color_texture)
    assert baked.base_color == (1.,) * 4 and baked.occlusion_texture is None
    pixels = np.asarray(Image.open(baked_path))
    assert tuple(pixels[0, 0]) == (*np.uint8(bake._srgb(np.array([.8, .4, .2]) * 128 / 255) * 255 + .5), 255)
    assert resolver.report['part']['fallback_items'][0]['category'] == 'baked'
    with monkeypatch.context() as patch:
        def fail(*_args, **_kwargs):
            pytest.fail('unchanged artifact should not be rebaked')
        patch.setattr(bake, 'compose_base', fail)
        assert resolver(with_occlusion, 'part').base_color_texture == str(baked_path)
    Image.new('L', (2, 1), 32).save(src)
    assert resolver(with_occlusion, 'part').base_color_texture != str(baked_path)


def test_repack_is_exact_and_rankable(tmp_path):
    from PIL import Image

    rough, metal = (tmp_path / f'{name}.png' for name in ('rough', 'metal'))
    Image.new('L', (1, 2), 123).save(rough)
    Image.new('L', (1, 2), 201).save(metal)
    rich = PBRMaterial(roughness_texture=str(rough), metallic_texture=str(metal))
    options = Alternatives(Alternative(100, rich, 'repack'), Alternative(0, PBRMaterial(), 'none'), fallback='strict')
    channels = SCALAR_CHANNELS | {'metallic_roughness_texture'}
    resolver = MaterialResolver('renderer', ('renderer',), channels)
    result = resolver(options, 'test')
    assert Image.open(result.metallic_roughness_texture).getpixel((0, 0)) == (255, 123, 201)
    assert result.metallic_texture is None and result.roughness_texture is None
    assert [f['category'] for f in resolver.report['test']['fallback_items']] == ['exact', 'exact']
    Image.new('L', (2, 2), 201).save(metal)
    result = resolver(options, 'test')
    assert result == PBRMaterial() and resolver.report['test']['option'] == 'none'


def test_emission_opt_in_average_and_mask(tmp_path):
    from PIL import Image

    rgb = tmp_path / 'rgb.png'
    im = Image.new('RGB', (2, 1)); im.putdata([(0, 0, 0), (255, 0, 0)]); im.save(rgb)
    alpha = tmp_path / 'alpha.png'
    im = Image.new('L', (2, 1)); im.putdata([120, 155]); im.save(alpha)
    mat = PBRMaterial(base_color_texture=str(rgb), emissive=(0., .5, 0.), normal_texture='never-read.png')
    resolver = MaterialResolver('flat', ('flat',), {'base_color'})
    plain = resolver(mat, 'a')
    assert plain.base_color == (.5, 0., 0., 1.)
    assert {i['feature']: i['category'] for i in resolver.report['a']['fallback_items']} == {
        'material.base_color_texture': 'baked', 'material.emissive': 'dropped', 'material.normal_texture': 'dropped'}
    mat = PBRMaterial(base_color_texture=str(rgb), emissive=(0., .5, 0.), bake={'emissive': True})
    assert resolver(mat, 'a').base_color == (.5, .5, 0., 1.)
    resolver = MaterialResolver('masked', ('masked',), BASE_COLOR_CHANNELS | {'alpha_mode'}, alpha_test=True)
    mask = PBRMaterial(base_color_texture=str(rgb), opacity_texture=str(alpha), alpha_mode='mask')
    baked = resolver(mask, 'a')
    assert baked.alpha_mode == 'mask' and baked.opacity_texture is None
    assert list(Image.open(baked.base_color_texture).getchannel('A').getdata()) == [0, 255]


def test_mujoco_classic_parameters(tmp_path):
    mj = pytest.importorskip('mujoco')
    mat = PBRMaterial(base_color=(.5, .3, .2, 1.), metallic=.25, roughness=.2)
    resolver = MaterialResolver('mujoco.gl', ('mujoco.gl',), BASE_COLOR_CHANNELS, classic=True)
    resolved = resolver(mat, 'panel')
    ir = AssetIR('s', 'box', (Link('box', visuals=(VisualGeom('panel', Box((1., 1., 1.)), material=resolved),)),))
    path = Asset(ir).export('mjcf', tmp_path / 'mjcf', role='render').path
    model = mj.MjModel.from_xml_path(str(path))
    np.testing.assert_allclose([model.mat_specular[0], model.mat_shininess[0], model.mat_reflectance[0]], [.28, .8, .25])
    assert {i['category'] for i in resolver.report['panel']['fallback_items']} == {'mapped'}


def test_phong_only_material_uses_portable_defaults():
    resolver = MaterialResolver('mjwarp.raytrace', ('mjwarp.raytrace',), BASE_COLOR_CHANNELS,
                                classic=True, classic_reflectance=False)
    color = PBRMaterial(base_color=(.5, .3, .2, 1.))
    assert resolver(color, 'panel').classic == (.04, 0., 0.)
    assert resolver(PBRMaterial(metallic=.25, roughness=.2), 'metal').classic == (.28, .8, 0.)
    native = PBRMaterial(classic=(.7, .3, 0.))
    assert resolver(native, 'authored') == native


def test_rank_by_subject_and_classify_loss():
    def decline(subjects):
        return tuple(FallbackItem(f'light.feature.{i}', name, 'approximate', category='approximated')
                     for i, name in enumerate(subjects))

    options = Alternatives(Alternative(10, ('key', 'key', 'key'), 'one'), Alternative(0, ('key', 'fill'), 'two'))
    assert choose(options, decline, consumer='light').option.name == 'one'
    assert LossEntry('joint_pivot', 'axis', 'approximated').category == 'exact'
    assert LossEntry('restitution', 'floor', 'approximated').category == 'mapped'
    assert LossEntry('texture_emissive_layer', 'led', 'approximated').category == 'baked'
    assert LossEntry('mesh_colors', 'room', 'dropped').category == 'dropped'
    assert LossEntry('joint_coupling', 'arm', 'dropped').category == 'refused'
    loss = LossReport((LossEntry('derived_collision', 'obj', 'approximated'), LossEntry('mesh_collision', 'obj', 'approximated')))
    assert [i.category for i in loss_fallbacks(loss, 'physics')] == ['approximated', 'refused']
    assert not list(loss_fallbacks(loss, 'render'))


def test_opaque_texture_round_trip_checks_used_channels(tmp_path):
    pytest.importorskip('mujoco')
    from dataclasses import replace
    from PIL import Image
    from unienv_sim.assets._consistency import compare_feature_values
    from unienv_sim.assets._corpus_exports import _one_reimport

    src = tmp_path / 'authored.png'
    Image.new('RGBA', (2, 1), (25, 100, 180, 47)).save(src)
    mat = PBRMaterial(base_color_texture=str(src))
    visual = VisualGeom('panel', Box((1., 1., 1.)), material=mat)
    ir = AssetIR('s', 'box', (Link('box', visuals=(visual,)),))
    result = Asset(ir).export('mjcf', tmp_path / 'mjcf', role='render')
    assert any(e.feature == 'texture_alpha_unused' and e.category == 'exact' for e in result.loss.entries)
    assert not any(d.severity == 'error' for d in _one_reimport(src, ir, 'mjcf', 'render', result, 'mjcf/render', True))
    texture = next(p for p in result.files if p.suffix == '.png')
    Image.new('RGB', (2, 1), (26, 100, 180)).save(texture)
    assert any(d.code == 'CORPUS_PARITY_MISMATCH' for d in _one_reimport(src, ir, 'mjcf', 'render', result, 'mjcf/render', True))

    other = tmp_path / 'blend.png'
    Image.new('RGBA', (2, 1), (25, 100, 180, 48)).save(other)
    a, b = (replace(ir, links=(replace(ir.links[0], visuals=(replace(visual, material=replace(
        mat, base_color_texture=str(path), alpha_mode='blend')),)),)) for path in (src, other))
    assert [d.field for d in compare_feature_values(a, b, {}, {}, physics=False, render=True)] == ['PBR.base_color_texture']
