import numpy as np
import pytest

pytest.importorskip('pxr.Usd')
from pxr import Gf, Usd, UsdGeom, UsdPhysics as P

from library.objects.simready.joint_frames import reanchor_joint_frames


def _stage(kind, offset=(0, 0, 0), angle=0):
    stage = Usd.Stage.CreateInMemory()
    UsdGeom.SetStageMetersPerUnit(stage, 1)
    for name in ('parent', 'child'):
        body = UsdGeom.Xform.Define(stage, '/' + name)
        P.RigidBodyAPI.Apply(body.GetPrim())
    body.AddTranslateOp().Set(offset)
    body.AddRotateZOp().Set(angle)
    joint = kind.Define(stage, '/joint')
    joint.CreateBody0Rel().SetTargets(['/parent'])
    joint.CreateBody1Rel().SetTargets(['/child'])
    if kind != P.FixedJoint:
        joint.CreateAxisAttr('Z')
    stage.SetEditTarget(stage.GetSessionLayer())
    return stage, joint


def _check(stage, joint, rule):
    layer = stage.GetRootLayer().ExportToString()
    note, = reanchor_joint_frames(stage)
    assert rule in note
    assert not reanchor_joint_frames(stage)
    assert layer == stage.GetRootLayer().ExportToString()
    cache = UsdGeom.XformCache()
    anchors = []
    for i in (0, 1):
        path, = getattr(joint, f'GetBody{i}Rel')().GetTargets()
        matrix = cache.GetLocalToWorldTransform(stage.GetPrimAtPath(path))
        pos = getattr(joint, f'GetLocalPos{i}Attr')().Get()
        rot = getattr(joint, f'GetLocalRot{i}Attr')().Get()
        anchor = Gf.Matrix4d(1).SetRotate(Gf.Quatd(rot)).SetTranslateOnly(Gf.Vec3d(pos))
        anchors.append(np.asarray(anchor * matrix))
    np.testing.assert_allclose(*anchors, atol=1e-6)


def test_fixed_body_stays_put():
    stage, joint = _stage(P.FixedJoint, (1, 2, 3), 32)
    child = stage.GetPrimAtPath('/child')
    before = UsdGeom.XformCache().GetLocalToWorldTransform(child)
    _check(stage, joint, 'fixed-reanchor')
    assert UsdGeom.XformCache().GetLocalToWorldTransform(child) == before


def test_rezero_hinge_limits_and_drive():
    stage, joint = _stage(P.RevoluteJoint, angle=37.7)
    lo = joint.CreateLowerLimitAttr(-10)
    hi = joint.CreateUpperLimitAttr(65)
    drive = P.DriveAPI.Apply(joint.GetPrim(), 'angular')
    position = drive.CreateTargetPositionAttr(30)
    speed = drive.CreateTargetVelocityAttr(3)
    _check(stage, joint, 'rezero')
    assert [lo.Get(), hi.Get(), position.Get(), speed.Get()] == pytest.approx([-47.7, 27.3, -7.7, 3])


@pytest.mark.parametrize('z,rule,shift', [(0.2, 'prismatic-reanchor', -0.2), (-1, 'prismatic-reanchor-axial', 0)])
def test_transverse_slider(z, rule, shift):
    stage, joint = _stage(P.PrismaticJoint, (1, 0, z))
    lo = joint.CreateLowerLimitAttr(0)
    hi = joint.CreateUpperLimitAttr(1)
    _check(stage, joint, rule)
    assert joint.GetAxisAttr().Get() == 'Z'
    assert joint.GetLocalRot0Attr().Get() == Gf.Quatf(1)
    assert [lo.Get(), hi.Get()] == pytest.approx([shift, 1 + shift])


@pytest.mark.parametrize('x,keep', [(0, 'child'), (-1, 'parent')])
def test_nearer_hinge_line(x, keep):
    stage, joint = _stage(P.RevoluteJoint, (1, 0, 0))
    mesh = UsdGeom.Mesh.Define(stage, '/child/mesh')
    mesh.AddTranslateOp().Set((x, 0, 0))
    mesh.CreatePointsAttr([(0, 0, 8), (0, 0, 9), (0, 1, 8)])
    _check(stage, joint, 'revolute-reanchor-' + keep)
    assert joint.GetLocalPos0Attr().Get()[0] == (1 if keep == 'child' else 0)


def test_out_of_bounds_phase_is_anchor_error():
    stage, joint = _stage(P.RevoluteJoint, (1, 0, 0), 42)
    UsdGeom.Mesh.Define(stage, '/child/mesh').CreatePointsAttr([(0, 0, 0)])
    lo = joint.CreateLowerLimitAttr(-30)
    hi = joint.CreateUpperLimitAttr(0)
    _check(stage, joint, 'revolute-reanchor-phase')
    assert [lo.Get(), hi.Get()] == [-30, 0]


def test_small_slider_at_positive_stop():
    stage, joint = _stage(P.PrismaticJoint, (0, 0, 0.004))
    lo = joint.CreateLowerLimitAttr(0.004)
    hi = joint.CreateUpperLimitAttr(0.104)
    _check(stage, joint, 'rezero')
    assert [lo.Get(), hi.Get()] == pytest.approx([0, 0.1])


def test_reversed_hinge_axis_is_not_a_phase():
    stage, joint = _stage(P.RevoluteJoint)
    joint.CreateLocalRot1Attr(Gf.Quatf(0, 1, 0, 0))
    with pytest.raises(ValueError, match='axes disagree'):
        reanchor_joint_frames(stage)


@pytest.mark.parametrize('kind', [P.RevoluteJoint, P.PrismaticJoint])
@pytest.mark.parametrize('keep', ['child', 'parent'])
def test_reviewed_gap_below_threshold(kind, keep):
    stage, joint = _stage(kind, (0.003, 0, 0))
    original = stage.GetRootLayer().ExportToString()
    assert not reanchor_joint_frames(stage)
    note, = reanchor_joint_frames(stage, reviewed={joint.GetPath(): keep})
    assert f'reviewed: keep {keep}' in note
    assert not note.startswith('/')
    assert joint.GetLocalPos0Attr().Get()[0] == pytest.approx(0.003 if keep == 'child' else 0)
    assert joint.GetLocalPos1Attr().Get()[0] == pytest.approx(0 if keep == 'child' else -0.003)
    assert stage.GetRootLayer().ExportToString() == original


def test_reviewed_joint_still_checks_axes():
    stage, joint = _stage(P.RevoluteJoint)
    joint.CreateLocalRot1Attr(Gf.Quatf(0, 1, 0, 0))
    with pytest.raises(ValueError, match='axes disagree'):
        reanchor_joint_frames(stage, reviewed={'joint': 'child'})


@pytest.mark.parametrize('override', [{'joint': 'both'}, {'missing': 'parent'}, {'/joint': 'parent'}])
def test_invalid_or_unused_reviewed_joint(override):
    stage, joint = _stage(P.PrismaticJoint)
    joint.CreateJointEnabledAttr(False)
    with pytest.raises(ValueError, match='reviewed joint'):
        reanchor_joint_frames(stage, reviewed=override)
