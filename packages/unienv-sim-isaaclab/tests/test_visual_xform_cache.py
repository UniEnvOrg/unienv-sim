"""Stage-only contracts for the split RTX pose writer; no Kit or GPU needed."""
from types import SimpleNamespace

import numpy as np
import pytest


def test_split_visual_pose_writes_match_cpu_reference_and_repair_order(monkeypatch):
    torch = pytest.importorskip("torch")
    Usd = pytest.importorskip("pxr.Usd")
    from pxr import Gf, UsdGeom

    from unienv_sim_isaaclab._usd import VisualPoseWriter
    from unienv_sim_isaaclab.world import IsaacWorld, _ENV

    def set_pose(prim, values):
        xf = UsdGeom.Xformable(prim)
        translate = xf.GetTranslateOp() or xf.AddTranslateOp()
        orient = xf.GetOrientOp() or xf.AddOrientOp(UsdGeom.XformOp.PrecisionDouble)
        translate.Set(Gf.Vec3d(*map(float, values[:3])))
        orient.Set(Gf.Quatd(*map(float, values[3:])))
        xf.SetXformOpOrder([translate, orient])

    def stage():
        s = Usd.Stage.CreateInMemory()
        for i in range(5):
            for suffix in ("/First", "/Second"):
                path = _ENV.format(i) + suffix
                set_pose(UsdGeom.Xform.Define(s, path).GetPrim(), (0., 0., 0., 1., 0., 0., 0.))
                UsdGeom.Xform.Define(s, path + "/child").AddTranslateOp().Set(Gf.Vec3d(.5, .25, 0.))
        return s

    expected, actual = stage(), stage()
    world = SimpleNamespace(device="cpu", _sim=SimpleNamespace(stage=actual), _visual_pose_writer=None)
    monkeypatch.setattr(VisualPoseWriter, "max_cached", 3)
    rng = np.random.default_rng(125)
    try:
        for rows in ([0, 2], [1, 4], [], [0, 2, 3, 4], [0]):
            if rows == [1, 4]:
                # Warm cached row 0. The next write to it must re-enable its ops.
                root = actual.GetPrimAtPath(_ENV.format(0) + "/First")
                path = root.GetPath()
                assert path in world._visual_pose_writer.ops
                UsdGeom.Xformable(root).ClearXformOpOrder()
                assert path not in world._visual_pose_writer.ops
                rows = [0, 1, 4]
            if rows == [0]:
                root = actual.GetPrimAtPath(_ENV.format(0) + "/First")
                assert root.RemoveProperty("xformOp:orient")
            updates = []
            for suffix in ("/First", "/Second"):
                pose = rng.normal(size=(len(rows), 7)).astype(np.float32)
                pose[:, 3:] /= np.linalg.norm(pose[:, 3:], axis=1, keepdims=True)
                updates.append((suffix, torch.from_numpy(pose)))
                for i, p in zip(rows, pose, strict=True):
                    set_pose(expected.GetPrimAtPath(_ENV.format(i) + suffix), p)
            IsaacWorld._write_visual_xforms(world, torch.tensor(rows, dtype=torch.long), updates)
            assert len(world._visual_pose_writer.ops) <= 3
            before, after = UsdGeom.XformCache(), UsdGeom.XformCache()
            for i in range(5):
                for suffix in ("/First", "/Second", "/First/child", "/Second/child"):
                    path = _ENV.format(i) + suffix
                    np.testing.assert_allclose(
                        after.GetLocalToWorldTransform(actual.GetPrimAtPath(path)),
                        before.GetLocalToWorldTransform(expected.GetPrimAtPath(path)), atol=1e-7,
                    )
    finally:
        if world._visual_pose_writer is not None:
            world._visual_pose_writer.close()
