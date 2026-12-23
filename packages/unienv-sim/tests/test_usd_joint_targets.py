from dataclasses import replace

import numpy as np
import pytest

from unienv_sim.assets import Asset
from unienv_sim.assets.loaded_parity import Audit, ParityTolerances
from unienv_sim.assets._usd_joint_audit import compare_source_joint_owners


@pytest.fixture
def mesh_target(tmp_path):
    pytest.importorskip('pxr.Usd')
    from pxr import Gf, Usd, UsdGeom as G, UsdPhysics as P

    path = tmp_path / 'tool.usda'
    stage = Usd.Stage.CreateNew(str(path))
    G.SetStageMetersPerUnit(stage, .01)
    G.SetStageUpAxis(stage, 'Y')
    stage.SetDefaultPrim(G.Xform.Define(stage, '/Tool').GetPrim())
    handle = G.Xform.Define(stage, '/Tool/Handle').GetPrim()
    jaw = G.Xform.Define(stage, '/Tool/Jaw').GetPrim()
    for body in (handle, jaw):
        P.RigidBodyAPI.Apply(body)
    a = G.Xform.Define(stage, '/Tool/Handle/Locator')
    b = G.Cube.Define(stage, '/Tool/Jaw/Surface')
    for target in (a, b):
        xf = G.Xformable(target)
        xf.AddTranslateOp().Set((10., 20., 30.))
        xf.AddRotateZOp().Set(90.)
    joint = P.RevoluteJoint.Define(stage, '/Tool/Hinge')
    joint.CreateBody0Rel().SetTargets([a.GetPath()])
    joint.CreateBody1Rel().SetTargets([b.GetPath()])
    joint.CreateLocalPos0Attr(Gf.Vec3f(10., 0., 0.))
    joint.CreateLocalPos1Attr(Gf.Vec3f(10., 0., 0.))
    joint.CreateAxisAttr('X')
    joint.CreateLowerLimitAttr(-45.)
    joint.CreateUpperLimitAttr(45.)
    stage.GetRootLayer().Save()
    return path


def test_nested_joint_targets_resolve_to_body_and_rebase_anchor(mesh_target):
    asset = Asset.load(mesh_target)
    assert {x.name for x in asset.ir.links} == {'world', 'Handle', 'Jaw'}
    joint = next(j for j in asset.ir.joints if j.name == 'Hinge')
    assert (joint.parent, joint.child) == ('Handle', 'Jaw')
    assert np.allclose(joint.axis, (0., 1., 0.))
    assert np.allclose(joint.pivot, (.1, .3, .3))
    assert {v.source.element_path for v in next(link for link in asset.ir.links if link.name == 'Jaw').visuals} == {'/Tool/Jaw/Surface'}
    assert joint.default_position == pytest.approx(0.)
    audit = Audit('mujoco', asset.ir, ParityTolerances())
    compare_source_joint_owners(audit, asset)
    assert audit.result()['checks']['source_joint_ownership'] == {'passed': 1}


def test_loaded_parity_rejects_wrong_tree_before_native_build(mesh_target):
    from unienv_sim.assets.loaded_parity import run_loaded

    asset = Asset.load(mesh_target)
    # Simulate an old or otherwise broken canonical importer. The scalar joint
    # still exists but the wrong source body now owns its moving coordinate.
    asset._canonical_ir = replace(asset.ir, joints=tuple(replace(j, child='Handle') if j.name == 'Hinge' else j
                                                        for j in asset.ir.joints))
    asset.__dict__.pop('_patched', None)
    report = run_loaded(asset, 'mujoco', device='cpu')
    assert report['checks'] == {'source_joint_ownership': {'failed': 1}}
    assert report['status'] == 'failed'
    assert report['items'][0]['expected'] == ['/Tool/Handle', '/Tool/Jaw']


def test_implicit_free_articulation_is_scene_placement_not_an_internal_joint():
    from pathlib import Path
    from unienv_sim.assets.loaded_parity import run_loaded

    pytest.importorskip('pxr.Usd')
    pytest.importorskip('mujoco')
    asset = Asset.load(Path(__file__).parent / 'fixtures' / 'free_articulation.usda')
    base = asset.ir.scene_base_joint
    assert base.parent == asset.ir.root and base.child == 'Handle'
    assert [j.name for j in asset.ir.movable_joints if j is not base] == ['Hinge']
    result = run_loaded(asset, 'mujoco', device='cpu', samples=3)
    assert result['status'] == 'passed', result['items']
    assert result['checks']['source_joint_ownership'] == {'passed': 1}


@pytest.mark.parametrize(('kind', 'axis', 'factor'), [('Revolute', 'angular', 2e-4), ('Prismatic', 'linear', .02)])
def test_scalar_friction_transport_preserves_absolute_effort(mesh_target, tmp_path, kind, axis, factor):
    from pxr import Sdf, Usd, UsdPhysics as P
    from unienv_sim.assets.loaded_parity import run_loaded

    pytest.importorskip('mujoco')
    stage = Usd.Stage.Open(str(mesh_target))
    P.SetStageKilogramsPerUnit(stage, 2.)
    prim = stage.GetPrimAtPath('/Tool/Hinge')
    prim.SetTypeName('Physics' + kind + 'Joint')
    prim.AddAppliedSchema(f'PhysxJointAxisAPI:{axis}')
    for key in ('static', 'dynamic'):
        prim.CreateAttribute(f'physxJointAxis:{axis}:{key}FrictionEffort', Sdf.ValueTypeNames.Float).Set(2.)
    stage.GetRootLayer().Save()
    asset = Asset.load(mesh_target)
    friction = next(j.friction for j in asset.ir.joints if j.name == 'Hinge')
    assert friction == pytest.approx(2. * factor)
    usda = asset.export('usd', tmp_path / 'usd').path
    reimported = Asset.load(usda)
    assert next(j.friction for j in reimported.ir.joints if j.name == 'Hinge') == pytest.approx(friction)
    report = run_loaded(asset, 'mujoco', device='cpu', samples=2)
    assert report['checks']['joint_friction'] == {'passed': 1}, report['items']


def test_legacy_coefficient_and_unequal_efforts_are_not_portable_friction(mesh_target):
    from pxr import Sdf, Usd

    stage = Usd.Stage.Open(str(mesh_target))
    prim = stage.GetPrimAtPath('/Tool/Hinge')
    prim.CreateAttribute('physxJoint:jointFriction', Sdf.ValueTypeNames.Float).Set(.2)
    for mode, amount in (('static', 2.), ('dynamic', 1.)):
        prim.CreateAttribute(f'physxJointAxis:angular:{mode}FrictionEffort', Sdf.ValueTypeNames.Float).Set(amount)
    stage.GetRootLayer().Save()
    asset = Asset.load(mesh_target)
    assert next(j.friction for j in asset.ir.joints if j.name == 'Hinge') == 0.
    notes = [loss for loss in asset._imports[asset._canonical].loss.entries if loss.feature == 'joint_friction']
    assert len(notes) == 2 and all(loss.collision_exact is True for loss in notes)


def test_friction_audit_fails_if_the_native_static_or_dynamic_value_is_wrong(mesh_target):
    from unienv_sim.assets.loaded_parity import _static

    asset = Asset.load(mesh_target)
    ir = replace(asset.ir, joints=tuple(replace(j, friction=.15) if j.name == 'Hinge' else j for j in asset.ir.joints))
    audit = Audit('ovphysx', ir, ParityTolerances())
    _static(audit, {'joint_friction': {'Hinge': [.15, 0.]}, 'unavailable': {'inertia': 'not part of this test'}})
    row = next(i for i in audit.result()['items'] if i['check'] == 'joint_friction')
    assert row['status'] == 'failed'
    assert row['expected'] == [.15, .15] and row['actual'] == [.15, 0.]


@pytest.mark.parametrize('kind,default', [('Revolute', 'continuous'), ('Prismatic', 'prismatic')])
def test_typed_usd_joint_refuses_inverted_limits_instead_of_opening_travel(mesh_target, kind, default):
    from pxr import Usd, UsdPhysics as P
    from unienv_sim.assets import AssetError, get_importer

    stage = Usd.Stage.Open(str(mesh_target))
    prim = next(p for p in stage.Traverse() if p.IsA(P.RevoluteJoint))
    prim.SetTypeName(f'Physics{kind}Joint')
    api = getattr(P, f'{kind}Joint')(prim)
    api.GetLowerLimitAttr().Set(1.)
    api.GetUpperLimitAttr().Set(-1.)
    stage.GetRootLayer().Save()
    with pytest.raises(AssetError, match=f'inverted {kind.lower()} limits') as exc:
        get_importer('usd').load(mesh_target)
    assert any(d.code == 'USD_SCALAR_LIMITS_INVERTED' for d in exc.value.diagnostics)
    api.GetLowerLimitAttr().Set(-float('inf'))
    api.GetUpperLimitAttr().Set(float('inf'))
    stage.GetRootLayer().Save()
    j, = (j for j in get_importer('usd').load(mesh_target).ir.movable_joints if j.name == prim.GetName())
    assert (j.type, j.limits) == (default, None)


@pytest.mark.parametrize(('kind', 'axis', 'factor'), [('Revolute', 'angular', 2e-4), ('Prismatic', 'linear', 2.)])
@pytest.mark.parametrize(('axis_opinion', 'raw'), [(None, 3.), (0., 3.), (7., 7.)])
def test_scalar_physx_armature_round_trips_in_si(mesh_target, tmp_path, kind, axis, factor, axis_opinion, raw):
    from pxr import Sdf, Usd, UsdPhysics as P

    stage = Usd.Stage.Open(str(mesh_target))
    P.SetStageKilogramsPerUnit(stage, 2.)
    prim = stage.GetPrimAtPath('/Tool/Hinge')
    prim.SetTypeName(f'Physics{kind}Joint')
    prim.AddAppliedSchema('PhysxJointAPI')
    prim.CreateAttribute('physxJoint:armature', Sdf.ValueTypeNames.Float, custom=False).Set(3.)
    if axis_opinion is not None:
        prim.AddAppliedSchema(f'PhysxJointAxisAPI:{axis}')
        prim.CreateAttribute(f'physxJointAxis:{axis}:armature', Sdf.ValueTypeNames.Float, custom=False).Set(axis_opinion)
    stage.GetRootLayer().Save()
    asset = Asset.load(mesh_target)
    armature = next(j.armature for j in asset.ir.joints if j.name == 'Hinge')
    assert armature == pytest.approx(raw * factor)
    from unienv_sim.assets.exporters.usd import USDExporter

    assert 'newton-armature-v1' in USDExporter().cache_tags(asset.ir, 'physics')
    assert not USDExporter().cache_tags(asset.ir, 'render')
    path = asset.export('usd', tmp_path / 'usd').path
    text = path.read_text()
    assert 'NewtonJointAPI' in text and 'newton:armature' in text and 'physxJoint:armature' not in text
    exported = Asset.load(path)
    assert next(j.armature for j in exported.ir.joints if j.name == 'Hinge') == pytest.approx(armature)


@pytest.mark.parametrize('hold', [False, True])
def test_scalar_friction_hold_marker_round_trips(mesh_target, tmp_path, hold):
    from pxr import Usd

    ir = Asset.load(mesh_target).ir
    asset = Asset(replace(ir, joints=tuple(replace(j, friction=.003, friction_hold=hold) if j.name == 'Hinge'
                                           else j for j in ir.joints)))
    path = asset.export('usd', tmp_path / 'usd').path
    stage = Usd.Stage.Open(str(path))
    hinge = next(p for p in stage.Traverse() if p.GetDisplayName() == 'Hinge')
    assert hinge.GetCustomDataByKey('unienvSimFrictionHold') is (True if hold else None)
    result = Asset.load(path).ir
    assert (int(result.provenance.importer_version) >= 31) is hold
    reloaded = next(j for j in result.joints if j.name == 'Hinge')
    assert reloaded.friction_hold is hold
    assert reloaded.friction == pytest.approx(.003)


def _reflected_stage():
    pytest.importorskip('pxr.Usd')
    from pxr import Usd, UsdGeom as G, UsdPhysics as P

    stage = Usd.Stage.CreateInMemory()
    G.SetStageMetersPerUnit(stage, 1.)
    G.SetStageUpAxis(stage, 'Z')
    stage.SetDefaultPrim(G.Xform.Define(stage, '/Tool').GetPrim())
    child = G.Xform.Define(stage, '/Tool/Child')
    child.AddTranslateOp().Set((1., 2., 3.))
    child.AddScaleOp().Set((-1., 1., 1.))
    P.RigidBodyAPI.Apply(child.GetPrim())
    mass = P.MassAPI.Apply(child.GetPrim())
    mass.CreateMassAttr(1.)
    mass.CreateCenterOfMassAttr((.25, .5, .125))
    mass.CreateDiagonalInertiaAttr((1., 2., 2.))
    mesh = G.Mesh.Define(stage, '/Tool/Child/Tetra')
    mesh.CreatePointsAttr([(0, 0, 0), (1, 0, 0), (0, 2, 0), (0, 0, .5)])
    mesh.CreateFaceVertexCountsAttr([3] * 4)
    mesh.CreateFaceVertexIndicesAttr([0, 2, 1, 0, 1, 3, 0, 3, 2, 1, 2, 3])
    mesh.CreateSubdivisionSchemeAttr('none')
    P.CollisionAPI.Apply(mesh.GetPrim())
    P.MeshCollisionAPI.Apply(mesh.GetPrim()).CreateApproximationAttr('convexHull')
    return stage


def test_reflected_revolute_body_matches_usd_at_home_and_after_quarter_turn():
    from unienv_sim.assets._kinematics import matrix
    from unienv_sim.assets.importers.usd import read_stage
    from unienv_sim.state.kinematics import link_pose_map

    stage = _reflected_stage()
    from pxr import Gf, UsdGeom as G, UsdPhysics as P

    P.RigidBodyAPI.Apply(G.Xform.Define(stage, '/Tool/Parent').GetPrim())
    hinge = P.RevoluteJoint.Define(stage, '/Tool/Hinge')
    hinge.CreateAxisAttr('Z')
    hinge.CreateBody0Rel().SetTargets(['/Tool/Parent'])
    hinge.CreateBody1Rel().SetTargets(['/Tool/Child'])
    hinge.CreateLocalPos0Attr((.5, 2., 3.))
    hinge.CreateLocalPos1Attr((.5, 0., 0.))
    # A reflection of X is a half-turn around X with all three scales negative.
    hinge.CreateLocalRot1Attr(Gf.Quatf(0, 1, 0, 0))
    ir = read_stage(stage)
    assert ir.provenance.importer_version == '33'
    joint = next(j for j in ir.joints if j.name == 'Hinge')
    assert abs(joint.default_position) < 1e-6
    child = next(link for link in ir.links if link.name == 'Child')
    home = matrix(link_pose_map(ir)['Child'])
    anchor = np.diag([1., -1., -1., 1.])
    anchor[:3, 3] = joint.pivot
    expected = np.eye(4)
    expected[:3, 3] = (.5, 2., 3.)
    np.testing.assert_allclose(home @ anchor, expected, atol=1e-6)
    np.testing.assert_allclose(home @ [*child.inertial.com, 1], [.75, 2.5, 3.125, 1], atol=1e-6)
    turn = matrix(link_pose_map(ir, {'Hinge': np.pi/2})['Child'])
    vertices = np.array([[1., 2., 3.], [0., 2., 3.], [1., 4., 3.], [1., 2., 3.5]])
    spun = np.array([[.5, 2.5, 3.], [.5, 1.5, 3.], [-1.5, 2.5, 3.], [.5, 2.5, 3.5]])
    for geom in (child.visuals[0], child.collisions[0]):
        for pose, points in ((home, vertices), (turn, spun)):
            world = pose @ matrix(geom.origin)
            actual = np.asarray(geom.geometry.vertices) @ world[:3, :3].T + world[:3, 3]
            np.testing.assert_allclose(actual, points, atol=1e-6)

    # Adding a crossed visual quad selects v34 even with a reflected endpoint.
    quad = G.Mesh.Define(stage, '/Tool/Parent/Quad')
    quad.CreateSubdivisionSchemeAttr('none')
    quad.CreatePointsAttr([(0, 0, 0), (1, 1, 0), (0, 1, 0), (1, 0, 0)])
    quad.CreateFaceVertexCountsAttr([4])
    quad.CreateFaceVertexIndicesAttr([0, 1, 2, 3])
    updated = read_stage(stage)
    assert updated.provenance.importer_version == '34'
    np.testing.assert_allclose(matrix(link_pose_map(updated)['Child']), home, atol=1e-6)


@pytest.mark.parametrize('disabled_joint', [False, True])
def test_isolated_reflection_keeps_previous_ir(monkeypatch, disabled_joint):
    from unienv_sim.assets._resources import _ir_document
    from unienv_sim.assets.importers import usd

    stage = _reflected_stage()
    if disabled_joint:
        from pxr import UsdPhysics as P
        hinge = P.RevoluteJoint.Define(stage, '/Tool/Hinge')
        hinge.CreateBody1Rel().SetTargets(['/Tool/Child'])
        hinge.CreateJointEnabledAttr(False)

    ir = usd.read_stage(stage)
    assert ir.provenance.importer_version == '19'
    monkeypatch.setattr(usd, '_reflected_rotation', lambda *_: None)
    assert _ir_document(usd.read_stage(stage)) == _ir_document(ir)


def _shared_fixed_endpoint():
    pytest.importorskip('pxr.Usd')
    from pxr import Usd, UsdGeom as G, UsdPhysics as P

    stage = Usd.Stage.CreateInMemory()
    G.SetStageMetersPerUnit(stage, 1.)
    G.SetStageUpAxis(stage, 'Z')
    base = G.Xform.Define(stage, '/Mount')
    for name in ('Left', 'Right'):
        body = G.Xform.Define(stage, '/' + name)
        P.RigidBodyAPI.Apply(body.GetPrim())
        joint = P.RevoluteJoint.Define(stage, '/Hinge' + name)
        joint.CreateBody0Rel().SetTargets([base.GetPath()])
        joint.CreateBody1Rel().SetTargets([body.GetPath()])
    return stage


def test_shared_nonrigid_endpoint_is_added_once(monkeypatch):
    from unienv_sim.assets.importers import usd

    stage = _shared_fixed_endpoint()
    add_link = usd._Reader.add_link
    seen = []

    def record(reader, prim, names):
        seen.append(prim.GetName())
        return add_link(reader, prim, names)

    monkeypatch.setattr(usd._Reader, 'add_link', record)
    ir = usd.read_stage(stage)
    assert seen.count('Mount') == 1
    assert [link.name for link in ir.links].count('Mount') == 1
    assert {j.child for j in ir.joints if j.parent == 'Mount'} == {'Left', 'Right'}


def test_conflicting_armature_names_the_joint(mesh_target):
    from pxr import Sdf, Usd
    from unienv_sim.assets._usd_joint_dynamics import physx_armature

    stage = Usd.Stage.Open(str(mesh_target))
    prim = stage.GetPrimAtPath('/Tool/Hinge')
    for schema, name in [('PhysxJointAPI', 'physxJoint'), ('NewtonJointAPI', 'newton')]:
        prim.AddAppliedSchema(schema)
        prim.CreateAttribute(name + ':armature', Sdf.ValueTypeNames.Float).Set(2.)
    assert physx_armature(prim, 'revolute') == 2.
    prim.GetAttribute('newton:armature').Set(3.)
    stage.GetRootLayer().Save()
    from unienv_sim.assets.convert import AssetError

    with pytest.raises(AssetError, match='/Tool/Hinge>: conflicting') as exc:
        Asset.load(mesh_target)
    assert any(d.code == 'USD_READ_ERROR' and d.element == '/Tool/Hinge'
               for d in exc.value.diagnostics)
