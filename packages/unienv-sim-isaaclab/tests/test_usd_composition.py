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


@pytest.mark.parametrize(("fixed", "authored_free_root"), [(False, False), (True, False), (False, True)])
def test_kit_welded_rigid_admission(fixed, authored_free_root, tmp_path, monkeypatch):
    usd = pytest.importorskip("pxr.Usd")
    physics = pytest.importorskip("pxr.UsdPhysics")
    pytest.importorskip("mujoco")
    from unienv_sim import Asset, Pose
    from unienv_sim.errors import UnsupportedError
    from unienv_sim_isaaclab._usd import spawn_physics

    monkeypatch.setenv("UNIENV_SIM_CACHE", str(tmp_path / "cache"))
    free = "<freejoint/>" if authored_free_root else ""
    path = tmp_path / "box.xml"
    path.write_text(f'<mujoco model="box"><worldbody><body name="box">{free}'
                    '<geom type="box" size=".1 .1 .1"/></body></worldbody></mujoco>')
    asset = Asset.load(path)
    assert len(asset.ir.links) == (1 if authored_free_root else 2)
    handle = asset.handle("isaaclab", "physics")
    stage = usd.Stage.CreateInMemory()
    base = "/Box"
    pose = Pose()
    args = (stage, base, handle, (*pose.position, *pose.quat), fixed)
    if not fixed and not authored_free_root:
        with pytest.raises(UnsupportedError, match="<freejoint/>") as exc:
            spawn_physics(*args)
        item, = exc.value.items
        assert item.rule_id == "physics.isaac.dynamic_weld.unsupported"
        assert item.consumer == "isaaclab:physics"
        assert "ObjectSpec(fixed=True)" in str(exc.value)
        assert not stage.GetPrimAtPath(base)
    else:
        links, joints, *_ = spawn_physics(*args)
        rigid = physics.RigidBodyAPI(links[asset.ir.root])
        assert not joints and rigid and rigid.GetKinematicEnabledAttr().Get() == fixed


@pytest.mark.parametrize("backend", ["isaaclab", "isaaclab-newton", "ovphysx"])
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


@pytest.mark.parametrize('backend', ['ovphysx', 'isaaclab', 'isaaclab-newton'])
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


def test_ovphysx_collision_only_triangle_keeps_source_mesh_and_has_no_body(tmp_path, monkeypatch):
    np = pytest.importorskip('numpy')
    usd = pytest.importorskip('pxr.Usd')
    geom = pytest.importorskip('pxr.UsdGeom')
    physics = pytest.importorskip('pxr.UsdPhysics')
    from unienv_sim import Asset, ObjectSpec, Pose
    from unienv_sim.assets import AssetIR, CollisionGeom, Inertial, Link
    from unienv_sim.assets.ir import TriangleMesh
    from unienv_sim.scene.alternatives import SelectionError
    from unienv_sim_isaaclab._static import validate
    from unienv_sim_isaaclab._usd import spawn_physics

    monkeypatch.setenv('UNIENV_SIM_CACHE', str(tmp_path / 'cache'))
    coords = ((0., 0., 0.), (1., 0., 0.), (0., 1., 0.))
    shape = TriangleMesh(coords, ((0, 1, 2),))
    link = Link('body', Inertial(7., source='computed'),
                collisions=(CollisionGeom('floor', shape, origin=Pose((0., 0., .2)), mesh_approximation='mesh'),))
    asset = Asset(AssetIR('shell', 'body', (link,)))
    handle = asset.handle('ovphysx', 'physics')
    stage = usd.Stage.CreateInMemory()
    pose = Pose((2., 1., .5))
    spec = ObjectSpec('shell', asset, pose=pose, fixed=True)
    poses = np.asarray([(*pose.position, *pose.quat)])
    kwargs = {'batch_size': 1, 'in_slot': False, 'overrides': (), 'attached': False}
    validate('shell', spec, poses, handle, **kwargs)
    links, joints, _, _, _, paths, _ = spawn_physics(stage, '/Room', handle, poses[0], True,
                                                     consumer='ovphysx', collision_only=True)
    assert not joints
    (path, tag), = paths
    assert tag == ('body', 'floor')
    mesh = stage.GetPrimAtPath(path)
    assert physics.MeshCollisionAPI(mesh).GetApproximationAttr().Get() == 'none'
    assert physics.CollisionAPI(mesh).GetCollisionEnabledAttr().Get()
    assert not any(p.HasAPI(physics.RigidBodyAPI) or p.HasAPI(physics.MassAPI) for p in stage.Traverse())
    assert list(map(tuple, geom.Mesh(mesh).GetPointsAttr().Get())) == list(coords)
    assert tuple(geom.XformCache().GetLocalToWorldTransform(links['body']).ExtractTranslation()) == pose.position
    assert np.allclose(geom.XformCache().GetLocalToWorldTransform(mesh).ExtractTranslation(), (2., 1., .7))

    with pytest.raises(SelectionError, match='requires a fixed'):
        validate('shell', replace(spec, fixed=False), poses, handle, **kwargs)
    with pytest.raises(SelectionError, match='num_envs=1'):
        validate('shell', spec, np.repeat(poses, 2, axis=0), handle, **{**kwargs, 'batch_size': 2})
    with pytest.raises(SelectionError, match='sampled body/material'):
        validate('shell', replace(spec, friction=.4), poses, handle, **kwargs)
    dynamic_ir = replace(asset.ir, links=(replace(link, inertial=Inertial(7.)),))
    with pytest.raises(SelectionError, match='source-authored mass'):
        validate('shell', spec, poses, Asset(dynamic_ir).handle('ovphysx', 'physics'), **kwargs)
    assert asset.ir.links[0] == link  # source IR remains intact for every other adapter
