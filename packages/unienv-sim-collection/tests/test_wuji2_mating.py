"""Mesh-level check (not palm FK) of the published Wuji 2.2 and 2.3 fixtures and Marvin."""
import os

import numpy as np
import pytest


@pytest.fixture
def mating_assets(monkeypatch):
    if not os.getenv('UNIENV_SIM_TEST_MARVIN_HANDS'):
        pytest.skip('requires cached Marvin arms, Wuji parts and the FR3/Wuji recipe')
    monkeypatch.setenv('HF_HUB_OFFLINE', '1')
    from unienv_sim_assets.publish.mating import Face, compare, extract

    return Face, compare, extract


def _measure(mating_assets, asset, parent, flange_mesh, flange_plane, side, hand_prefix, *, fr3=False):
    Face, compare, extract = mating_assets
    ir = asset.ir

    def face(link, filename, plane, inset, radii, kind='circle'):
        body = next(body for body in ir.links if body.name == link)
        visual = next(g.name for g in body.visuals if getattr(g.geometry, 'path', '').rsplit('/', 1)[-1] == filename)
        return extract(ir, Face(link, visual, plane, inset, radii, kind))

    flange = face(parent, flange_mesh, flange_plane, .0003 if fr3 else .0005,
                  (.0047, .00525) if fr3 else (.00235, .00265))
    tool = face(hand_prefix + 'mount', side[0] + '_mount.STL', ((0, 0, 0), (0, 0, 1)),
                .0005, (.0029, .0033), 'slot')
    row = compare(flange, tool, fastener_radius=.003)
    assert row['count'] == 4
    assert row['flange_pitch_m'] == pytest.approx(.050, abs=5e-6)
    assert row['tool_pitch_m'] == pytest.approx(.057, abs=5e-6)
    assert row['in_plane_offset_m'] < 1e-6
    assert row['tilt_deg'] < .001
    # The slots are radial and their *centreline travel* includes Ø50.
    for opening in tool.openings:
        endpoints = opening.center + np.array([-opening.half_travel, opening.half_travel])
        inner, outer = sorted(np.linalg.norm(endpoints - tool.center, axis=1))
        assert inner < .025 < outer
    return row


@pytest.mark.parametrize('hand,version', [
    (f'{family}_{variant}{side}', version)
    for family, version in (('wuji2', '0.3.0'), ('wuji2_3', '0.1.0'))
    for variant in ('', 'cover_', 'glove_') for side in ('left', 'right')
] + [
    (f'wuji2_{variant}_{side}', '0.1.0')
    for variant in ('fabric', 'fabric_glove') for side in ('left', 'right')
])
def test_fr3_wuji2_hardware_reference(mating_assets, hand, version):
    from unienv_sim import Asset

    asset = Asset.load(f'hf://UniEnvOrg/unienv-sim-assets/robots/assembled/fr3__{hand}@{version}')
    row = _measure(mating_assets, asset, 'fr3_link7', 'link7_1.obj', ((0, 0, .1068), (0, 0, 1)),
                   hand.rsplit('_', 1)[1], 'g_', fr3=True)
    assert row['clock_correction_deg'] == pytest.approx(0., abs=.001)
    assert row['axial_gap_m'] == pytest.approx(.0002, abs=5e-6)  # visual rim vs nominal flange datum
    assert row['min_fastener_clearance_m'] > 0.


@pytest.mark.parametrize('side', ['left', 'right'])
@pytest.mark.parametrize('dual', [True, False], ids=['dual-recipe', 'one-sided'])
def test_marvin_wuji2_bolt_match(mating_assets, side, dual):
    from unienv_sim_collection.embodiments import marvin_ccs_696

    family = 'wuji2'
    asset = marvin_ccs_696(family if dual or side == 'left' else None,
                           family if dual or side == 'right' else None).asset
    stem = f'{side}_Link7_{side[0].upper()}'
    row = _measure(mating_assets, asset, stem, stem.split('_', 1)[1] + '_flange.STL',
                   ((0, -.095, 0), (0, -1, 0)), side, f'{side}_g_')
    assert abs(row['axial_gap_m']) < 1e-6
    assert row['clock_correction_deg'] == pytest.approx(0., abs=.001)
    assert row['min_fastener_clearance_m'] > .00008
    assert len(asset.composition.mounts) == (2 if dual else 1)


def test_bilateral_helper_prefers_bundled_wuji_recipe(mating_assets):
    from unienv_sim_collection.embodiments import marvin_ccs_696

    asset = marvin_ccs_696('wuji2', 'wuji2').asset
    assert asset.manifest is not None and 'marvin_ccs_696_dual__wuji2' in str(asset.manifest.path)
