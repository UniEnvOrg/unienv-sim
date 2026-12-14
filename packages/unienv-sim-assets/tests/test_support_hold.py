"""G7 centered support hold, independent of backend contact reporting."""
from dataclasses import replace

import numpy as np
import pytest

from unienv_sim import Asset, Pose
from unienv_sim.assets.ir import AssetIR, Box, CollisionGeom, ContactParams, Inertial, Link, VisualGeom
from unienv_sim_assets.publish import support, support_hold as hold


def _box(height=.04, offset=0.):
    shape = Box((.04, .04, height))
    link = Link('base', Inertial(.1, inertia=(2e-5, 2e-5, 2e-5, 0., 0., 0.)),
                visuals=(VisualGeom('look', shape),),
                collisions=(CollisionGeom('hit', shape, origin=Pose((0., 0., offset))),))
    return Asset(AssetIR('test', 'base', (link,)))


def test_mujoco_box_holds():
    pytest.importorskip('mujoco')
    result = hold.measure(_box(), 'mujoco', device='cpu')
    assert result['passed'] and not result['lost'] and result['depth_m'] <= .002
    assert result['offset_m'] == pytest.approx([0., 0., .02])
    assert result['slab_size_m'] == [6., 6., .022]
    assert hold.legacy_fits(_box())


def test_mujoco_off_datum_long_strip():
    pytest.importorskip('mujoco')
    center = (6., -.05, .0005)
    hit = CollisionGeom('strip', Box((12., .1, .001)), origin=Pose(center))
    link = Link('base', Inertial(.1, com=center, inertia=(.000084, 1.2, 1.200083, 0., 0., 0.)),
                collisions=(hit,))
    asset = Asset(AssetIR('strip', 'base', (link,)))
    assert not hold.legacy_fits(asset)
    result = hold.measure(asset, 'mujoco', device='cpu')
    assert result['offset_m'] == pytest.approx([-6., .05, 0.])
    assert result['slab_size_m'] == [13., 6., .022]
    assert result['passed'] and not result['lost']


@pytest.mark.parametrize('half_x,x,y,fits', [(3., 0., 0., True), (3.01, 0., 0., False),
                                              (.1, .8, .8, False), (2.1, 1., 0., False), (2., 1., 0., True)])
def test_unchanged_physics_respects_legacy_bounds(tmp_path, half_x, x, y, fits):
    path = tmp_path / 'model.xml'
    path.write_text(f'<mujoco><worldbody><body><geom type="box" size="{half_x} .1 .1" '
                    f'pos="{x} {y} 0" mass="1"/></body></worldbody></mujoco>')
    asset = Asset.load(path)
    assert support.same_physics(asset, asset) == fits


def _trace(asset, start, end, **kwargs):
    poses = np.zeros((1001, 1, 7))
    poses[:, 0, 2] = np.linspace(start, end, len(poses))
    poses[:, 0, 3] = 1.
    return hold._metrics(hold._clouds(asset.ir), ['base'], 'base', poses, articulated=False, **kwargs)


def test_sunk_collider_fails_depth_even_if_visual_is_flush():
    result = _trace(_box(offset=-.005), .02, .02)
    assert result['depth_m'] == pytest.approx(.005)
    assert not result['passed'] and not result['lost']


def test_thin_plate_through_one_mm_slab_is_lost():
    result = _trace(_box(height=.0002), .0001, -.0015, thickness=.001)
    assert result['depth_m'] < .002 and result['lost'] and not result['passed']
    assert result['motion_warning'] and not result['tip_warning']


@pytest.mark.parametrize('change', ['mass', 'com', 'inertia', 'friction', 'shape', 'pose'])
def test_support_exemption_is_exact(change):
    asset = _box()
    link, = asset.ir.links
    hit, = link.collisions
    if change in {'mass', 'com', 'inertia'}:
        values = dict(mass=.1000001, com=(0., .0001, 0.), inertia=(1.99e-5, 2e-5, 2e-5, 0., 0., 0.))
        link = replace(link, inertial=replace(link.inertial, **{change: values[change]}))
    else:
        hit = {'friction': replace(hit, contact=ContactParams(.38, 0.)),
               'shape': replace(hit, geometry=Box((.04, .04, .040001))),
               'pose': replace(hit, origin=Pose((0., 0., .000001)))}[change]
        link = replace(link, collisions=(hit,))
    assert not support.same_physics(asset, Asset(replace(asset.ir, links=(link,))))


def _row(depth=.003, motion=.0001, lost=False):
    return dict(depth_m=depth, late_motion_m=motion, lost=lost, tip_deg=0., articulated=False,
                passed=depth <= .002 and not lost)


@pytest.mark.parametrize('old,new,ok', [
    (_row(), _row(.0035, .0006), True), (_row(), _row(.00351), False),
    (_row(), _row(.003, .00061), False), (_row(), _row(lost=True), False),
    (_row(.002), _row(.0021), False), (_row(.003, .001), _row(.003, .002), True),
    (_row(.003, .001), _row(.003, .00201), False), (_row(.001), _row(.0018), False),
])
def test_review_is_per_backend_including_the_passing_one(old, new, ok):
    receipt = dict(backends=dict(ovphysx=new, mujoco=_row()), parent='pin', reason='legacy dip',
                   parent_backends=dict(ovphysx=old, mujoco=_row()))
    if ok:
        assert support.verdict(receipt, dict(previous='pin')) == 'reviewed'
    else:
        with pytest.raises(ValueError, match='ovphysx regression'):
            support.verdict(receipt, dict(previous='pin'))


def test_invalid_placement_cannot_be_presented_as_centered():
    row = dict(_row(.001), offset_m=[0., 0., 0.], slab_size_m=[4., 6., .022])
    with pytest.raises(ValueError, match='support_hold slab'):
        support.verdict(dict(backends=dict(mujoco=row, ovphysx=row)), {})


def test_advisory_inconclusive_requires_articulated_on_both():
    receipt = dict(backends=dict(ovphysx=dict(articulated=True, inconclusive='remote'),
                                 mujoco=dict(_row(), articulated=True)))
    assert support.verdict(receipt, {}) == 'advisory'
    receipt['backends']['mujoco']['articulated'] = False
    with pytest.raises(ValueError, match='disagrees'):
        support.verdict(receipt, {})


def test_partial_through_is_not_full_loss():
    result = _trace(_box(), -.01, -.01)
    assert result['depth_m'] == pytest.approx(.03)
    assert not result['lost'] and not result['passed']


def test_supervised_support_hold_uses_selected_cell(tmp_path, monkeypatch):
    import sys
    from unienv_sim_assets.publish import parity

    cell = parity.Cell(sys.executable, 'cuda:0', env=(('CUDA_VISIBLE_DEVICES', '1'),))
    supervisor = parity.SupervisedRunner({'ovphysx': cell}, observe=lambda *_: False)._snapshot()
    path = tmp_path / 'result.json'

    def execute(backend, command, log, cwd, env, timeout):
        assert backend == 'ovphysx' and env['CUDA_VISIBLE_DEVICES'] == '1'
        assert command == [cell.interpreter, '-m', 'unienv_sim_assets.publish.support_hold',
                           str(tmp_path), str(path), 'ovphysx', '--device', 'cuda:0']
        path.write_text('{"measured":true}')
        return 0

    monkeypatch.setattr(supervisor, '_execute', execute)
    assert parity.run_hold(tmp_path, path, 'ovphysx', host_env=(), supervisor=supervisor)['measured']
