import math

import numpy as np
import pytest

pytest.importorskip("pxr.Usd")
from pxr import Gf, Usd, UsdGeom, UsdPhysics as P

from library.objects.simready.assembly_recovery import recover


def _source(tmp_path):
    path = tmp_path / "source.usda"
    stage = Usd.Stage.CreateNew(str(path))
    stage.SetDefaultPrim(UsdGeom.Xform.Define(stage, "/Root").GetPrim())
    for name, x, angle, size in [("Bin", 5, -20, 1), ("Trolley", 1, 45, 2)]:
        body = UsdGeom.Xform.Define(stage, "/Root/" + name)
        body.AddTranslateOp().Set((x, 2, 1))
        body.AddRotateXYZOp().Set((angle, 10, -angle))
        P.RigidBodyAPI.Apply(body.GetPrim())
        UsdGeom.Cube.Define(stage, body.GetPath().AppendChild("Mesh")).CreateSizeAttr(size)
    P.MassAPI.Apply(stage.GetPrimAtPath("/Root/Bin")).CreateMassAttr(3)
    stage.GetRootLayer().Save()
    return path, stage


def _matrices(stage):
    cache = UsdGeom.XformCache()
    return {p.GetPath(): cache.GetLocalToWorldTransform(p) for p in stage.Traverse() if p.HasAPI(P.RigidBodyAPI)}


def test_weld_disjoint_bodies_preserves_authored_world_pose_and_mass(tmp_path):
    path, native = _source(tmp_path)
    before = _matrices(native)
    data = path.read_bytes()
    note = recover(path, roles={"Bin": "payload bin"})
    assert "Bin (payload bin)" in note and "not separable" in note
    assert path.read_bytes() == data
    stage = Usd.Stage.Open(str(tmp_path / "recovery.usda"))
    assert _matrices(stage) == before
    joint, = [P.FixedJoint(p) for p in stage.Traverse() if p.IsA(P.Joint)]
    assert joint and joint.GetJointEnabledAttr().Get()
    parent, = joint.GetBody0Rel().GetTargets()
    child, = joint.GetBody1Rel().GetTargets()
    assert (parent.name, child.name) == ("Trolley", "Bin")
    assert P.MassAPI(stage.GetPrimAtPath(child)).GetMassAttr().Get() == 3
    assert not stage.GetPrimAtPath(parent).HasAPI(P.MassAPI)
    anchor = Gf.Matrix4d(1).SetRotate(Gf.Quatd(joint.GetLocalRot0Attr().Get()))
    anchor.SetTranslateOnly(Gf.Vec3d(joint.GetLocalPos0Attr().Get()))
    np.testing.assert_allclose(np.asarray(anchor * before[parent]), np.asarray(before[child]), atol=1e-6)


@pytest.mark.parametrize("kind, limit", [(P.RevoluteJoint, 30), (P.PrismaticJoint, 0.4)])
def test_locked_joint_is_fixed_without_moving_child(tmp_path, kind, limit):
    path, stage = _source(tmp_path)
    parent = stage.GetPrimAtPath("/Root/Trolley")
    child = stage.GetPrimAtPath("/Root/Bin")
    parent.GetAttribute("xformOp:translate").Set((0, 0, 0))
    parent.GetAttribute("xformOp:rotateXYZ").Set((0, 0, 0))
    child.GetAttribute("xformOp:translate").Set((0, 0, limit if kind == P.PrismaticJoint else 0))
    child.GetAttribute("xformOp:rotateXYZ").Set((0, 0, limit if kind == P.RevoluteJoint else 0))
    joint = kind.Define(stage, "/Root/locked")
    joint.CreateBody0Rel().SetTargets([parent.GetPath()])
    joint.CreateBody1Rel().SetTargets([child.GetPath()])
    joint.CreateAxisAttr("Z")
    joint.CreateLowerLimitAttr(limit)
    joint.CreateUpperLimitAttr(limit)
    stage.GetRootLayer().Save()
    note = recover(path, fix_locked=True)
    assert "locked had zero-width limits" in note and f"authored {limit}" in note
    out = Usd.Stage.Open(str(tmp_path / "recovery.usda"))
    fixed = P.FixedJoint.Get(out, joint.GetPath())
    assert fixed and fixed.GetBody1Rel().GetTargets() == joint.GetBody1Rel().GetTargets()
    assert _matrices(out) == _matrices(stage)
    anchor = Gf.Matrix4d(1).SetRotate(Gf.Quatd(fixed.GetLocalRot1Attr().Get()))
    anchor.SetTranslateOnly(Gf.Vec3d(fixed.GetLocalPos1Attr().Get()))
    np.testing.assert_allclose(np.asarray(anchor * _matrices(out)[child.GetPath()]), np.eye(4), atol=1e-6)


@pytest.mark.parametrize("offset, angle", [(0.001, 0), (0, 10)])
def test_misaligned_locked_joint_is_held(tmp_path, offset, angle):
    path, stage = _source(tmp_path)
    joint = P.RevoluteJoint.Define(stage, "/Root/locked")
    for name, x, degrees in [("Bin", offset, angle), ("Trolley", 0, 0)]:
        body = stage.GetPrimAtPath("/Root/" + name)
        body.GetAttribute("xformOp:translate").Set((x, 0, 0))
        body.GetAttribute("xformOp:rotateXYZ").Set((degrees, 0, 0))
    joint.CreateBody0Rel().SetTargets(["/Root/Trolley"])
    joint.CreateBody1Rel().SetTargets(["/Root/Bin"])
    joint.CreateAxisAttr("Z")
    joint.CreateLowerLimitAttr(0)
    joint.CreateUpperLimitAttr(0)
    stage.GetRootLayer().Save()
    with pytest.raises(ValueError, match="Misaligned"):
        recover(path, fix_locked=True)
    assert not (tmp_path / "recovery.usda").exists()


def test_break_thresholds_only(tmp_path):
    path, stage = _source(tmp_path)
    joint = P.RevoluteJoint.Define(stage, "/Root/hinge")
    joint.CreateBreakForceAttr(15)
    joint.CreateBreakTorqueAttr(50)
    joint.CreateUpperLimitAttr(40)
    stage.GetRootLayer().Save()
    assert "breakForce/breakTorque not represented" in recover(path, omit_breaks=True)
    out = Usd.Stage.Open(str(tmp_path / "recovery.usda"))
    hinge = P.RevoluteJoint.Get(out, joint.GetPath())
    assert hinge.GetBreakForceAttr().Get() == hinge.GetBreakTorqueAttr().Get() == math.inf
    assert hinge.GetUpperLimitAttr().Get() == 40


def test_larger_group_wins_even_when_its_bounds_are_smaller(tmp_path):
    path, stage = _source(tmp_path)
    parent = UsdGeom.Xform.Define(stage, "/Root/Plate").GetPrim()
    P.RigidBodyAPI.Apply(parent)
    hinge = P.RevoluteJoint.Define(stage, "/Root/hinge")
    hinge.CreateBody0Rel().SetTargets(["/Root/Plate"])
    hinge.CreateBody1Rel().SetTargets(["/Root/Bin/Mesh"])
    stage.GetRootLayer().Save()
    recover(path, roles={"Trolley": "separate cart"})
    out = Usd.Stage.Open(str(tmp_path / "recovery.usda"))
    weld = P.FixedJoint.Get(out, "/Root/weld_Trolley")
    assert weld.GetBody0Rel().GetTargets() == [parent.GetPath()]
    assert P.RevoluteJoint.Get(out, hinge.GetPath())


def test_reviewed_hinge_reexpresses_child_anchor_only(tmp_path):
    path, stage = _source(tmp_path)
    hinge = P.RevoluteJoint.Define(stage, "/Root/switch")
    hinge.CreateBody0Rel().SetTargets(["/Root/Trolley"])
    hinge.CreateBody1Rel().SetTargets(["/Root/Bin"])
    hinge.CreateAxisAttr("X")
    hinge.CreateLowerLimitAttr(-0.262)
    hinge.CreateUpperLimitAttr(0.262)
    for name, angle in [("Trolley", 0), ("Bin", 20)]:
        body = stage.GetPrimAtPath("/Root/" + name)
        body.GetAttribute("xformOp:translate").Set((0, 0, 0))
        body.GetAttribute("xformOp:rotateXYZ").Set((angle, 0, 0))
    stage.GetRootLayer().Save()
    with pytest.raises(ValueError, match="Unmatched"):
        recover(path, align_joints=("/Root/unreviewed",))
    note = recover(path, align_joints=("/Root/switch",))
    assert "about-axis 20°, off-axis 0°" in note and "outside" in note
    out = Usd.Stage.Open(str(tmp_path / "recovery.usda"))
    fixed = P.RevoluteJoint.Get(out, hinge.GetPath())
    assert fixed and fixed.GetAxisAttr().Get() == "X"
    assert fixed.GetUpperLimitAttr().Get() == hinge.GetUpperLimitAttr().Get()
    assert fixed.GetLowerLimitAttr().Get() == hinge.GetLowerLimitAttr().Get()
    assert fixed.GetLocalPos0Attr().Get() == hinge.GetLocalPos0Attr().Get()
    assert fixed.GetLocalRot0Attr().Get() == hinge.GetLocalRot0Attr().Get()
    assert _matrices(out) == _matrices(stage)
    anchor = Gf.Matrix4d(1).SetRotate(Gf.Quatd(fixed.GetLocalRot1Attr().Get()))
    child, = fixed.GetBody1Rel().GetTargets()
    np.testing.assert_allclose(np.asarray(anchor * _matrices(out)[child]), np.eye(4), atol=1e-6)
