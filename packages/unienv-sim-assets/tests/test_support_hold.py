"""Optional G7 support-hold diagnostic, independent of backend contact reporting."""
import numpy as np
import pytest

from unienv_sim import Asset, Pose
from unienv_sim.assets.ir import AssetIR, Box, CollisionGeom, Inertial, Link, VisualGeom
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


def test_mujoco_off_datum_long_strip():
    pytest.importorskip('mujoco')
    center = (6., -.05, .0005)
    hit = CollisionGeom('strip', Box((12., .1, .001)), origin=Pose(center))
    link = Link('base', Inertial(.1, com=center, inertia=(.000084, 1.2, 1.200083, 0., 0., 0.)),
                collisions=(hit,))
    asset = Asset(AssetIR('strip', 'base', (link,)))
    result = hold.measure(asset, 'mujoco', device='cpu')
    assert result['offset_m'] == pytest.approx([-6., .05, 0.])
    assert result['slab_size_m'] == [13., 6., .022]
    assert result['passed'] and not result['lost']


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


def test_support_hold_is_recorded_never_binding(tmp_path, monkeypatch):
    from unienv_sim_assets.publish import parity

    monkeypatch.setattr(parity, 'run_hold', lambda tree, out, backend, **kw: dict(
        passed=False, depth_m=.005, lost=backend == 'ovphysx'))
    receipt = {}
    support.run(receipt, tmp_path, tmp_path, host_env=(), supervisor=None)
    assert receipt['status'] == support.RECORDED and receipt['backends']['ovphysx']['lost']

    def crash(*args, **kwargs):
        raise ValueError('ovphysx G7 support_hold failed (exit 1): boom')

    monkeypatch.setattr(parity, 'run_hold', crash)
    receipt = {}
    support.run(receipt, tmp_path, tmp_path, host_env=(), supervisor=None)
    assert receipt['status'] == 'error' and 'exit 1' in receipt['detail']
