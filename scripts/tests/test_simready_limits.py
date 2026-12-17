import math

import pytest

pytest.importorskip("pxr.Usd")
from pxr import Usd, UsdGeom, UsdPhysics as P

from library.objects.simready.assembly_recovery import normalize_joint_limits


def source(lo, hi, kind=P.RevoluteJoint, path="/root/Joint"):
    stage = Usd.Stage.CreateInMemory()
    UsdGeom.SetStageMetersPerUnit(stage, 1)
    joint = kind.Define(stage, path)
    for body, rel in (("A", joint.CreateBody0Rel()), ("B", joint.CreateBody1Rel())):
        frame = UsdGeom.Xform.Define(stage, f"/root/{body}")
        P.RigidBodyAPI.Apply(frame.GetPrim())
        rel.SetTargets([frame.GetPath()])
    joint.CreateLowerLimitAttr(lo)
    joint.CreateUpperLimitAttr(hi)
    joint.CreateAxisAttr("X")
    stage.SetEditTarget(stage.GetSessionLayer())
    return stage, joint


@pytest.mark.parametrize("kind", [P.RevoluteJoint, P.PrismaticJoint])
def test_locked_replaced_in_wrapper(kind):
    stage, j = source(0, 0, kind)
    j.CreateLocalPos0Attr((1, 2, 3))
    j.CreateLocalPos1Attr((1, 2, 3))
    original = stage.GetRootLayer().ExportToString()
    note, = normalize_joint_limits(stage, "asset")
    assert "root/Joint" in note and "locked-to-fixed" in note
    assert not j.GetPrim().IsActive()
    fixed = P.FixedJoint.Get(stage, "/root/fixed_Joint")
    assert fixed.GetBody0Rel().GetTargets() == ["/root/A"]
    assert fixed.GetBody1Rel().GetTargets() == ["/root/B"]
    assert fixed.GetLocalPos0Attr().Get() == fixed.GetLocalPos1Attr().Get() == (1, 2, 3)
    assert stage.GetRootLayer().ExportToString() == original


def test_locked_nonzero_and_off_axis():
    stage, _ = source(30, 30)
    UsdGeom.Xform.Get(stage, "/root/B").AddRotateXOp().Set(30)
    normalize_joint_limits(stage, "asset")
    fixed = P.FixedJoint.Get(stage, "/root/fixed_Joint")
    assert fixed.GetLocalRot1Attr().Get().GetImaginary()[0] == pytest.approx(-math.sin(math.pi / 12))
    stage, _ = source(30, 30)
    UsdGeom.Xform.Get(stage, "/root/B").AddRotateYOp().Set(30)
    with pytest.raises(ValueError, match="Misaligned"):
        normalize_joint_limits(stage, "asset")


@pytest.mark.parametrize("lo,hi,expected,rule", [
    (30, 0, (0, 30), "sorted-inverted"),
    (-math.inf, 65, (-294, 65), "one-sided-359"),
    (-40, math.inf, (-40, 319), "one-sided-359"),
])
def test_normalized_limits(lo, hi, expected, rule):
    stage, j = source(lo, hi)
    note, = normalize_joint_limits(stage, "asset")
    assert rule in note
    assert (j.GetLowerLimitAttr().Get(), j.GetUpperLimitAttr().Get()) == expected


def test_reviewed_tray_only():
    stage, j = source(60, math.inf, path="/root/E_Flipframe_2_1/RevoluteJoint_flip_shoe_cabinet_1_left_1")
    with pytest.raises(ValueError, match="outside"):
        normalize_joint_limits(stage, "other")
    note, = normalize_joint_limits(stage, "shoe_cabinet_flip_shoe_cabinet_1")
    assert "RevoluteJoint_flip_shoe_cabinet_1_left_2" in note
    assert (j.GetLowerLimitAttr().Get(), j.GetUpperLimitAttr().Get()) == (0, 60)


@pytest.mark.parametrize("lo,hi,kind", [
    (0, math.inf, P.PrismaticJoint), (math.nan, 0, P.RevoluteJoint),
    (math.inf, 1, P.RevoluteJoint), (-math.inf, -math.inf, P.RevoluteJoint),
    (-math.inf, 400, P.RevoluteJoint),
])
def test_unsupported_limits_held(lo, hi, kind):
    stage, _ = source(lo, hi, kind)
    with pytest.raises(ValueError):
        normalize_joint_limits(stage, "asset")


@pytest.mark.parametrize("lo,hi", [(0, 90), (-math.inf, math.inf)])
def test_control_joint_unchanged(lo, hi):
    stage, _ = source(lo, hi)
    assert not normalize_joint_limits(stage, "asset")
    assert stage.GetSessionLayer().empty
