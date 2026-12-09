"""Stage-only articulated graft checks (no simulator launch)."""
from dataclasses import replace

import pytest


@pytest.mark.parametrize("newton", [False, True])
def test_static_adapter_grafted_between_articulated_parts(newton, tmp_path, monkeypatch):
    physics = pytest.importorskip("pxr.UsdPhysics")
    from unienv_sim import Asset, Pose
    from unienv_sim.assets import AssetIR, Box, CollisionGeom, Frame, Inertial, Joint, JointLimits, Link
    from unienv_sim.assets.composition import Composition, Mount, PartInterface
    from unienv_sim_isaaclab._composition import composed_stage

    monkeypatch.setenv("UNIENV_SIM_CACHE", str(tmp_path / "cache"))
    shape = Box((.02, .02, .02))
    inertia = Inertial(1., inertia=(.001, .001, .001, 0., 0., 0.))
    root = Link("base", inertia, collisions=(CollisionGeom("box", shape),))
    moving = Link("wrist", inertia, collisions=(CollisionGeom("box", shape),))
    joint = Joint("axis", "revolute", "base", "wrist", Pose((0, 0, .1)), limits=JointLimits(-1., 1.))

    def part(name, links, joints, role, frames):
        model = Asset(AssetIR(name, links[0].name, links, joints))
        model._interface = PartInterface(role, {f.name: f for f in frames})
        return model

    arm = part("arm", (root, moving), (joint,), "arm", [Frame("flange", "wrist", Pose((0, 0, .05)))])
    plate = part("plate", (root,), (), "mount", [Frame("parent", "base"), Frame("child", "base", Pose((0, 0, .02)))])
    tool = part("tool", (replace(root, name="tool"),), (), "eef", [Frame("mount", "tool"), Frame("tcp", "tool")])
    asset = Asset.compose(Composition("arm", {"arm": arm, "plate": plate, "tool": tool}, (
        Mount("plate", "arm", "flange", prefix="adapter_"), Mount("tool", "plate", "child", prefix="eef_"))), name="pair")
    backend = "isaaclab-newton" if newton else "isaaclab"
    handle = asset.handle(backend, "physics")
    _, stage, colliders = composed_stage(handle, consumer=backend, newton=newton)
    assert handle.composition.realization == "verbatim"
    root = stage.GetDefaultPrim().GetPath()
    assert {key for _, key in colliders} == {(link.name, g.name) for link in handle.ir.links for g in link.collisions}
    assert all(physics.CollisionAPI(stage.GetPrimAtPath(root.AppendPath(path))) for path, _ in colliders)
    names = {p.GetDisplayName(): p for p in stage.Traverse() if p.GetDisplayName()}
    for key in ("adapter_base", "eef_tool"):
        rigid = physics.RigidBodyAPI(names[key])
        assert rigid and rigid.GetRigidBodyEnabledAttr().Get() and not rigid.GetKinematicEnabledAttr().Get()
    for key, endpoints in (("adapter_mount", ("wrist", "adapter_base")), ("eef_mount", ("adapter_base", "eef_tool"))):
        j = physics.FixedJoint(names[key])
        assert j.GetBody0Rel().GetTargets() == [names[endpoints[0]].GetPath()]
        assert j.GetBody1Rel().GetTargets() == [names[endpoints[1]].GetPath()]
