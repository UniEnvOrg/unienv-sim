from types import SimpleNamespace

import pytest
from unienv_sim import CameraSpec, Intrinsics
from unienv_sim.assets.importers.mjcf import is_virtual_link
from unienv_sim.scene.intrinsics import is_valid_pinhole_camera
from unienv_sim.state import fields as f
from unienv_sim.state.layout import (
    quaternion_slices,
    resolve_actuator_ids,
    split_asset_key,
)
from unienv_sim.world.timing import physics_substep


def test_packed_quaternion_columns_and_asset_key():
    ir = SimpleNamespace(movable_joints=[SimpleNamespace(name=n, type=t) for n, t in
                                         [('a', 'revolute'), ('b', 'floating'), ('c', 'spherical')]])
    assert list(quaternion_slices(ir)) == [slice(4, 8), slice(8, 12)]
    assert split_asset_key('slot/choice/suffix') == ('slot', 'choice/suffix')
    assert is_virtual_link('__mj_intermediate_test_1') and not is_virtual_link('base')


def test_actuator_selection_and_canonical_fields():
    ir = SimpleNamespace(actuators=[SimpleNamespace(kind=k) for k in ['effort', 'position', 'effort']])
    assert resolve_actuator_ids(ir, 'arm', 'effort', None, backend_name='test') == [0, 2]
    assert resolve_actuator_ids(ir, 'arm', 'effort', [2, 0], backend_name='test') == [2, 0]
    for ids in ([1], [2, 2], [0.], [3]):
        with pytest.raises(ValueError, match="test: invalid effort actuator IDs for 'arm'"):
            resolve_actuator_ids(ir, 'arm', 'effort', ids, backend_name='test')
    assert f.ACTUATOR_TARGET_FIELDS['position'] == f.ACTUATOR_TARGET_POS
    with pytest.raises(TypeError):
        f.ACTUATOR_TARGET_FIELDS['position'] = 'test'


def test_camera_and_substep_validation():
    assert is_valid_pinhole_camera(CameraSpec('cam', (12, 12), Intrinsics(10, 10, 6, 6)))
    assert not is_valid_pinhole_camera(CameraSpec('cam', (12, 12), 'preset'))
    assert not is_valid_pinhole_camera(CameraSpec('cam', (12, 12), Intrinsics(10, 10, 6, 6), far=.01, near=.02))
    assert physics_substep(.005, .002, rounding='nearest') == .005 / 2
    assert physics_substep(.005, .002, rounding='ceil') == .005 / 3
    assert physics_substep(.001, .002, rounding='nearest') == .001
    with pytest.raises(ValueError, match='target_period'):
        physics_substep(.005, 0., rounding='nearest')
