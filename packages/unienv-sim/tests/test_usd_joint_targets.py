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
