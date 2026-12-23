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
    backend = "isaaclab-newton" if newton else "ovphysx"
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


@pytest.mark.parametrize("backend", ["isaaclab-newton", "ovphysx"])
@pytest.mark.parametrize(("fixed", "authored_free_root"), [(False, False), (True, False), (False, True)])
def test_welded_rigid_admission(backend, fixed, authored_free_root, tmp_path, monkeypatch):
    usd = pytest.importorskip("pxr.Usd")
    physics = pytest.importorskip("pxr.UsdPhysics")
    pytest.importorskip("mujoco")
    from unienv_sim import Asset, ObjectSpec, Pose, SceneSpec
    from unienv_sim.world._asset_plan import _sources
    from unienv_sim_isaaclab._usd import spawn_physics

    monkeypatch.setenv("UNIENV_SIM_CACHE", str(tmp_path / "cache"))
    free = "<freejoint/>" if authored_free_root else ""
    path = tmp_path / "box.xml"
    path.write_text(f'<mujoco model="box"><worldbody><body name="box">{free}'
                    '<geom type="box" size=".1 .1 .1"/></body></worldbody></mujoco>')
    asset = Asset.load(path)
    assert len(asset.ir.links) == (1 if authored_free_root else 2)
    # Resolve the same ObjectSpec placement that all adapters consume, without launching the simulator.
    scene = SceneSpec(.01, objects=[ObjectSpec("box", asset, fixed=fixed)])
    handle = _sources(scene, physics=backend)["box"].handle(backend, "physics")
    stage = usd.Stage.CreateInMemory()
    pose = Pose()
    links, joints, *_ = spawn_physics(stage, "/Box", handle, (*pose.position, *pose.quat), fixed,
                                     consumer=backend, newton=backend == "isaaclab-newton")
    rigid = physics.RigidBodyAPI(links[handle.ir.root])
    assert not joints and rigid and rigid.GetKinematicEnabledAttr().Get() == fixed
    if not fixed:
        assert set(links) == {"box"}
        assert not any(p.IsA(physics.FixedJoint) for p in stage.Traverse())


@pytest.mark.parametrize("backend", ["isaaclab-newton", "ovphysx"])
def test_fixed_outer_wrapper_reports_welded_mobile_subtree_remedy(backend, tmp_path):
    usd = pytest.importorskip("pxr.Usd")
    pytest.importorskip("mujoco")
    from types import SimpleNamespace

    from unienv_sim import Asset, Pose
    from unienv_sim.errors import UnsupportedError
    from unienv_sim_isaaclab._usd import spawn_physics

    path = tmp_path / "scene.xml"
    path.write_text('''<mujoco model="scene"><worldbody>
        <geom type="plane" size="1 1 .01"/>
        <body name="base" pos="0 0 .25"><freejoint name="loose"/>
            <geom type="box" size=".1 .1 .1"/>
            <body name="welded" pos="0 0 .15"><geom type="box" size=".05 .05 .05"/></body>
        </body>
        </worldbody></mujoco>''')
    ir = Asset.load(path).ir
    assert ir.scene_base_joint.name == "loose" and ir.mobile_links == {"base", "welded"}
    stage = usd.Stage.CreateInMemory()
    before = stage.GetRootLayer().ExportToString()
    pose = Pose()
    with pytest.raises(UnsupportedError, match="remove or weld the inner free joint 'loose'") as exc:
        spawn_physics(stage, "/Fixture", SimpleNamespace(ir=ir), (*pose.position, *pose.quat), True,
                      newton=backend == "isaaclab-newton", consumer=backend)
    assert exc.value.items[0].rule_id == "physics.isaac.dynamic_weld.unsupported"
    assert "fixed=True" not in str(exc.value)
    assert stage.GetRootLayer().ExportToString() == before


@pytest.mark.parametrize('backend', ['ovphysx', 'isaaclab-newton'])
@pytest.mark.parametrize(('fixed', 'articulated'), [(True, False), (False, False), (True, True)])
def test_usd_triangle_colliders_require_an_unarticulated_fixed_body(backend, fixed, articulated, tmp_path, monkeypatch):
    usd = pytest.importorskip('pxr.Usd')
    physics = pytest.importorskip('pxr.UsdPhysics')
    from unienv_sim import Asset, Pose
    from unienv_sim.assets import AssetIR, CollisionGeom, Inertial, Joint, JointLimits, Link
    from unienv_sim.assets.ir import TriangleMesh
    from unienv_sim.scene.alternatives import SelectionError
    from unienv_sim_isaaclab._usd import spawn_physics

    monkeypatch.setenv('UNIENV_SIM_CACHE', str(tmp_path / 'cache'))
    shape = TriangleMesh(((0., 0., 0.), (1., 0., 0.), (0., 1., 0.)), ((0, 1, 2),))
    inertia = Inertial(1., inertia=(.1, .1, .1, 0., 0., 0.))
    root = Link('body', inertia, collisions=(CollisionGeom('floor', shape, mesh_approximation='mesh'),))
    links = (root, Link('moving', inertia)) if articulated else (root,)
    joints = (Joint('axis', 'revolute', 'body', 'moving', limits=JointLimits(-1., 1.)),) if articulated else ()
    asset = Asset(AssetIR('mesh', 'body', links, joints))
    handle = asset.handle(backend, 'physics')
    stage = usd.Stage.CreateInMemory()
    pose = Pose()
    args = (stage, '/Mesh', handle, (*pose.position, *pose.quat), fixed)
    kwargs = {'newton': backend == 'isaaclab-newton', 'consumer': backend}
    if fixed and not articulated:
        links, *_ = spawn_physics(*args, **kwargs)
        assert physics.RigidBodyAPI(links['body']).GetKinematicEnabledAttr().Get()
        colliders = [prim for prim in stage.Traverse() if prim.HasAPI(physics.MeshCollisionAPI)]
        collider, = colliders
        assert physics.MeshCollisionAPI(collider).GetApproximationAttr().Get() == 'none'
    else:
        with pytest.raises(SelectionError, match='triangle mesh collider .* requires an unarticulated fixed body') as exc:
            spawn_physics(*args, **kwargs)
        assert exc.value.items[0].rule_id == 'physics.isaac.triangle_mesh.unsupported'


@pytest.mark.parametrize('native', [False, True])
def test_ovphysx_lowers_implicit_free_usd_root_to_the_actor(tmp_path, monkeypatch, native):
    import json
    from pathlib import Path
    from shutil import copyfile
    usd = pytest.importorskip('pxr.Usd')
    physics = pytest.importorskip('pxr.UsdPhysics')
    from unienv_sim import Asset
    from unienv_sim_isaaclab._usd import spawn_physics

    monkeypatch.setenv('UNIENV_SIM_CACHE', str(tmp_path / 'cache'))
    path = Path(__file__).parents[2] / 'unienv-sim/tests/fixtures/free_articulation.usda'
    if native:
        copyfile(path, tmp_path / path.name)
        path = tmp_path / 'manifest.json'
        path.write_text(json.dumps({'sources': {'*': 'free_articulation.usda', 'ovphysx': 'free_articulation.usda'}}))
    handle = Asset.load(path).handle('ovphysx', 'physics')
    stage = usd.Stage.CreateInMemory()
    links, joints, *_ = spawn_physics(stage, '/Tool', handle, (0., 0., 0., 1., 0., 0., 0.), True, consumer='ovphysx')
    assert handle.native is native
    assert set(joints) == {'Hinge'}
    assert stage.GetPrimAtPath('/Tool').HasAPI(physics.ArticulationRootAPI)
    assert links['Handle'].HasAPI(physics.RigidBodyAPI)
    assert not links['world'].HasAPI(physics.RigidBodyAPI)
    anchor, = (physics.FixedJoint(p) for p in stage.Traverse() if p.IsA(physics.FixedJoint))
    assert not anchor.GetBody0Rel().GetTargets()
    assert anchor.GetBody1Rel().GetTargets() == [links['Handle'].GetPath()]


def test_ovphysx_refuses_native_scalar_excluded_from_articulation(tmp_path, monkeypatch):
    import json
    from pathlib import Path
    usd = pytest.importorskip('pxr.Usd')
    from unienv_sim import Asset
    from unienv_sim.errors import SelectionError
    from unienv_sim_isaaclab._usd import spawn_physics

    monkeypatch.setenv('UNIENV_SIM_CACHE', str(tmp_path / 'cache'))
    fixture = Path(__file__).parents[2] / 'unienv-sim/tests/fixtures/free_articulation.usda'
    supplied = tmp_path / 'tool.usda'
    supplied.write_text(fixture.read_text().replace('float physics:lowerLimit = -60',
                         'uniform bool physics:excludeFromArticulation = true\n        float physics:lowerLimit = -60'))
    manifest = tmp_path / 'manifest.json'
    manifest.write_text(json.dumps({'sources': {'*': supplied.name, 'ovphysx': supplied.name}}))
    handle = Asset.load(manifest).handle('ovphysx', 'physics')
    assert any(j.name == 'Hinge' for j in handle.ir.movable_joints)
    stage = usd.Stage.CreateInMemory()
    with pytest.raises(SelectionError, match='is excluded from the articulation'):
        spawn_physics(stage, '/Tool', handle, (0., 0., 0., 1., 0., 0., 0.), True, consumer='ovphysx')
    assert handle.native and 'excludeFromArticulation = true' in supplied.read_text()


def test_physx_armature_validation_checks_the_effective_axis_opinion():
    pytest.importorskip('pxr.Usd')
    from pxr import Sdf, Usd, UsdPhysics as P
    from unienv_sim.assets.ir import Joint
    from unienv_sim_isaaclab._usd import declared_joint_differences

    stage = Usd.Stage.CreateInMemory()
    prim = P.RevoluteJoint.Define(stage, '/Hinge').GetPrim()
    prim.AddAppliedSchema('PhysxJointAPI')
    prim.CreateAttribute('physxJoint:armature', Sdf.ValueTypeNames.Float).Set(3.)
    prim.AddAppliedSchema('PhysxJointAxisAPI:angular')
    prim.CreateAttribute('physxJointAxis:angular:armature', Sdf.ValueTypeNames.Float).Set(7.)
    assert not list(declared_joint_differences(prim, Joint('Hinge', 'revolute', 'a', 'b', armature=7.), newton=False))
    mismatches = list(declared_joint_differences(prim, Joint('Hinge', 'revolute', 'a', 'b', armature=3.), newton=False))
    assert len(mismatches) == 1 and 'authored 7.0' in mismatches[0]


@pytest.mark.parametrize('newton, hold, friction', [(True, True, .3), (True, False, .3),
                                                   (True, True, 0.), (False, True, .3)])
def test_newton_friction_hold_authors_only_active_dofs(newton, hold, friction):
    usd = pytest.importorskip('pxr.Usd')
    from unienv_sim.assets import Joint
    from unienv_sim_isaaclab._usd import _joint_dynamics

    stage = usd.Stage.CreateInMemory()
    prim = stage.DefinePrim('/slider', 'PhysicsPrismaticJoint')
    joint = Joint('slider', 'prismatic', 'base', 'hand', friction=friction, friction_hold=hold)
    _joint_dynamics(prim, joint, newton=newton)
    assert not prim.GetAttribute('mjc:solreffriction')
    imp = prim.GetAttribute('mjc:solimpfriction')
    if newton and hold and friction:
        assert list(imp.Get()) == [.9999, .9999, .001, .5, 2.]
        assert prim.GetAttribute('newton:friction').Get() == pytest.approx(friction)
    else:
        assert not imp


def test_internal_weld_is_not_a_world_attachment():
    usd = pytest.importorskip("pxr.Usd")
    from unienv_sim import Asset, ObjectSpec, SceneSpec
    from unienv_sim.assets import AssetIR, Joint, Link
    from unienv_sim.errors import UnsupportedError
    from unienv_sim.world._asset_plan import _sources
    from unienv_sim_isaaclab._usd import spawn_physics

    asset = Asset(AssetIR("pair", "world", (Link("world"), Link("base"), Link("plate")), (
        Joint("attach", "fixed", "world", "base"), Joint("internal", "fixed", "base", "plate"))))
    scene = SceneSpec(.01, objects=[ObjectSpec("pair", asset)])
    handle = _sources(scene, physics="ovphysx")["pair"].handle("ovphysx", "physics")
    assert [joint.name for joint in handle.ir.joints] == ["internal"]
    with pytest.raises(UnsupportedError, match="multiple welded links") as exc:
        spawn_physics(usd.Stage.CreateInMemory(), "/Pair", handle, (0., 0., 0., 1., 0., 0., 0.), False)
    assert exc.value.items[0].rule_id == "physics.isaac.dynamic_weld.unsupported"


@pytest.mark.parametrize('newton', [False, True])
def test_newton_angular_velocity_limit_is_in_degrees(newton):
    import math
    from unienv_sim.assets.ir import Joint, JointLimits

    usd = pytest.importorskip('pxr.Usd')
    from pxr import Sdf
    from unienv_sim_isaaclab._usd import declared_joint_differences

    stage = usd.Stage.CreateInMemory()
    prim = stage.DefinePrim('/hinge', 'PhysicsRevoluteJoint')
    prim.AddAppliedSchema('NewtonJointAPI')
    speed = prim.CreateAttribute('newton:velocityLimit', Sdf.ValueTypeNames.Float)
    joint = Joint('hinge', 'revolute', 'base', 'lid', limits=JointLimits(-1., 1., velocity=.37))
    speed.Set(math.degrees(.37))
    assert not list(declared_joint_differences(prim, joint, newton=newton))
    speed.Set(.37)
    mismatch, = declared_joint_differences(prim, joint, newton=newton)
    assert 'newton:velocityLimit' in mismatch
