import json
from math import cos, radians, sin
from types import SimpleNamespace

import numpy as np
import pytest

from unienv_sim.assets._release_joint_checks import joint_pose_within_tolerance, measure_limit_push
from unienv_sim.assets.ir import Joint, SourceLocation
from unienv_sim.assets.loaded_parity import Audit, ParityTolerances, _kinematic_pose, _simready_joint_poses


@pytest.mark.parametrize('joint_type, limit', [('prismatic', .002), ('revolute', radians(2.))])
@pytest.mark.parametrize('peak_scale, final_scale, accepted', [
    (.999, .999, True), (1., 1., True), (1.001, -.1, False),
    (1., 1.001, False), (.5, -.1, True), (float('inf'), 0., False),
])
def test_stop_push_keeps_peak_and_final_measurements(joint_type, limit, peak_scale, final_scale, accepted):
    peak, final = np.float64(peak_scale * limit), np.float64(final_scale * limit)
    push = measure_limit_push(joint_type, -1, peak, final)
    assert push == dict(direction=-1, peak_excess=peak, final_excess=final,
                        tolerance_si=limit, within_tolerance=accepted)
    assert json.loads(json.dumps(push)) == push


@pytest.mark.parametrize('mm, deg, accepted', [
    (1.999, 1.999, True), (2., 2., True), (2.001, 0., False), (0., 2.001, False),
    (3.045, 0., False), (359.9, 0., False), (.5, float('nan'), False),
])
def test_simready_source_joint_pose_thresholds(mm, deg, accepted):
    assert joint_pose_within_tolerance(mm / 1000, radians(deg)) == accepted


@pytest.mark.parametrize('mm, degrees, passed', [(1.999, 1.999, True), (2.001, 0., False), (0., 2.001, False)])
def test_g7_records_measured_in_and_out_of_tolerance_joint_poses(mm, degrees, passed):
    a = Audit('mujoco', SimpleNamespace(name='sample', links=(), joints=(), frames=(), actuators=()), ParityTolerances())
    half = radians(degrees) / 2
    _kinematic_pose(a, 'child', np.array([0, 0, 0, 1, 0, 0, 0]),
                    np.array([mm * .001, 0, 0, cos(half), 0, 0, sin(half)]), 0,
                    Joint('joint', 'revolute', 'root', 'child'))
    report = a.result()
    assert report['status'] == ('passed' if passed else 'failed')
    measured, = report['evidence']['simready_joint_poses']
    assert measured['anchor_error_m'] == pytest.approx(mm * .001)
    assert measured['position_error_m'] == pytest.approx(mm * .001)
    assert measured['orientation_error_rad'] == pytest.approx(radians(degrees))


def test_g7_checks_joint_pivot_and_keeps_unrelated_body_poses_strict():
    a = Audit('mujoco', SimpleNamespace(name='sample', links=(), joints=(), frames=(), actuators=()), ParityTolerances())
    want = np.array([0., 0, 0, 1, 0, 0, 0])
    half = radians(1.) / 2
    _kinematic_pose(a, 'child', want, np.array([0, 0, 0, cos(half), 0, 0, sin(half)]), 0,
                    Joint('joint', 'revolute', 'root', 'child', pivot=(.2, 0, 0)))
    _kinematic_pose(a, 'fixed', want, np.array([.001, 0, 0, 1, 0, 0, 0]), 0)
    assert {row['check'] for row in a.result()['items']} == {'kinematics.joint_anchor', 'kinematics.position'}


@pytest.mark.parametrize('is_simready', [False, True])
def test_g7_joint_pose_policy_is_scoped_to_source_authored_simready_hinges_and_sliders(tmp_path, is_simready):
    manifest = SimpleNamespace(path=tmp_path / 'manifest.json')
    attribution = {'original': 'https://huggingface.co/datasets/nvidia/simready-assets/tree/rev/thing'}
    (tmp_path / 'package.json').write_text(json.dumps({
        'id': 'objects/simready/thing' if is_simready else 'robots/other/thing', 'attribution': attribution,
    }))
    source = SourceLocation('asset.usda', element_path='/Root/Hinge')
    hinge = Joint('hinge', 'revolute', 'base', 'body', source=source)
    slide = Joint('slide', 'prismatic', 'body', 'button', source=source)
    weld = Joint('weld', 'fixed', 'body', 'case', source=source)
    free = Joint('free', 'floating', 'world', 'base', source=source)
    extra = Joint('extra', 'revolute', 'body', 'invented')
    ir = SimpleNamespace(provenance=SimpleNamespace(source_format='usd'), root='world',
                         joints=(hinge, slide, weld, free, extra))
    assert _simready_joint_poses(SimpleNamespace(ir=ir, manifest=manifest, composition=None)) == (
        {'body': hinge, 'button': slide} if is_simready else {})
