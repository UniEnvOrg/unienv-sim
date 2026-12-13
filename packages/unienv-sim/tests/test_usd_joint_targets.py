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
    exported = Asset.load(asset.export('usd', tmp_path / 'usd').path)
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
