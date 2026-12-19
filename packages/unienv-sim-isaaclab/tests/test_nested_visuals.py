"""Standalone USD attachment; no Kit or GPU needed."""
from types import SimpleNamespace

import numpy as np
import pytest


@pytest.fixture
def visual_stage(tmp_path):
    pytest.importorskip('pxr.Usd')
    from pxr import Usd, UsdGeom
    from unienv_sim.assets.ir import AssetIR, Link
    from unienv_sim_isaaclab._usd import attach_visuals

    path = str(tmp_path / 'source.usda')
    src = Usd.Stage.CreateNew(path)
    src.SetDefaultPrim(UsdGeom.Xform.Define(src, '/Asset').GetPrim())
    UsdGeom.SetStageUpAxis(src, UsdGeom.Tokens.z)
    UsdGeom.SetStageMetersPerUnit(src, 1.)
    dst = Usd.Stage.CreateInMemory()
    body = UsdGeom.Xform.Define(dst, '/Render')
    for frame in (UsdGeom.Xform.Define(src, '/Asset/body'), body):
        frame.AddTranslateOp().Set((1., 2., -3.))
        frame.AddRotateXOp().Set(30.)
    labels = []
    handle = SimpleNamespace(ir=AssetIR('sample', 'body', (Link('body'),)), body_map={}, native=True,
                             file=lambda target: path)

    def attach():
        src.GetRootLayer().Save()
        attach_visuals(dst, handle, {'body': body.GetPrim()},
                       label=lambda p, key, name: labels.append((str(p.GetPath()), key, name)))

    return src, dst, labels, attach


def test_nested_visual_pose_and_direct_child_indices(visual_stage):
    from pxr import UsdGeom, UsdShade

    src, dst, labels, attach = visual_stage
    xf = UsdGeom.Xform.Define(src, '/Asset/body/group')
    xf.AddTranslateOp().Set((.4, .2, .1))
    xf.AddRotateZOp().Set(47.)
    scope = UsdGeom.Scope.Define(src, '/Asset/body/group/more')
    material = UsdShade.Material.Define(src, '/Asset/Looks/paint')
    UsdShade.MaterialBindingAPI.Apply(scope.GetPrim()).Bind(material)
    a = UsdGeom.Cube.Define(src, '/Asset/body/group/more/a')
    a.AddTranslateOp().Set((.25, -.1, .7))
    b = UsdGeom.Sphere.Define(src, '/Asset/body/group/more/b')
    direct = UsdGeom.Cube.Define(src, '/Asset/body/direct')
    direct.AddTranslateOp().Set((1., 0., 0.))
    attach()
    paths = ['/Render/Visual_2/mesh', '/Render/Visual_3/mesh', '/Render/Visual_1']
    assert sorted(labels) == sorted(zip(paths, ['body'] * 3, ['a', 'b', 'direct']))
    cache = UsdGeom.XformCache()
    for path, expected in zip(paths, (a, b, direct)):
        target = dst.GetPrimAtPath(path)
        assert target.GetTypeName() == expected.GetPrim().GetTypeName()
        np.testing.assert_allclose(cache.GetLocalToWorldTransform(target),
                                   cache.GetLocalToWorldTransform(expected.GetPrim()), rtol=0., atol=1e-9)
        if path.endswith('/mesh'):
            ops = UsdGeom.Xformable(target.GetParent()).GetOrderedXformOps()
            assert len(ops) == 1 and ops[0].GetOpType() == UsdGeom.XformOp.TypeTransform
            assert UsdShade.MaterialBindingAPI(target).ComputeBoundMaterial()[0]
    assert not dst.GetPrimAtPath('/Render/Visual_0')
    assert not dst.GetPrimAtPath('/Render/Visual_1/mesh')


def test_nested_mesh_subset_binding(visual_stage):
    from pxr import UsdGeom, UsdShade

    src, dst, labels, attach = visual_stage
    UsdGeom.Scope.Define(src, '/Asset/body/group')
    mesh = UsdGeom.Mesh.Define(src, '/Asset/body/group/shape')
    mesh.CreatePointsAttr([(0., 0., 0.), (1., 0., 0.), (0., 1., 0.)])
    mesh.CreateFaceVertexCountsAttr([3])
    mesh.CreateFaceVertexIndicesAttr([0, 1, 2])
    paint = UsdShade.Material.Define(src, '/Asset/Looks/paint')
    subset = UsdShade.MaterialBindingAPI.Apply(mesh.GetPrim()).CreateMaterialBindSubset('part', [0])
    UsdShade.MaterialBindingAPI.Apply(subset.GetPrim()).Bind(paint)
    attach()
    assert labels == [('/Render/Visual_1/mesh', 'body', 'shape')]
    part = dst.GetPrimAtPath('/Render/Visual_1/mesh/part')
    assert UsdShade.MaterialBindingAPI(part).ComputeBoundMaterial()[0]


@pytest.mark.parametrize('api,enabled,collider', [
    (False, None, False), (True, False, False), (True, True, True), (True, None, True),
])
def test_collision_api_visual_role(visual_stage, api, enabled, collider):
    from pxr import UsdGeom, UsdPhysics
    from unienv_sim_isaaclab._usd import _hide_physics_visuals, _is_collider

    src, dst, labels, attach = visual_stage
    mesh = UsdGeom.Mesh.Define(src, '/Asset/body/shape').GetPrim()
    if api:
        collision = UsdPhysics.CollisionAPI.Apply(mesh)
        if enabled is not None:
            collision.CreateCollisionEnabledAttr(enabled)
    assert _is_collider(mesh) is collider
    attach()
    assert labels == ([] if collider else [('/Render/Visual_0', 'body', 'shape')])
    # Hide the physics copy only. Check the composed value through a reference.
    physics = dst.DefinePrim('/Physics')
    physics.GetReferences().AddReference(src.GetRootLayer().identifier, mesh.GetPath())
    _hide_physics_visuals([physics])
    assert (UsdGeom.Imageable(physics).ComputeVisibility() == UsdGeom.Tokens.invisible) is not collider
    assert _is_collider(physics) is collider


def test_skip_nonvisual_branches(visual_stage):
    from pxr import UsdGeom, UsdPhysics

    src, dst, labels, attach = visual_stage
    body = src.GetPrimAtPath('/Asset/body')
    UsdPhysics.RigidBodyAPI.Apply(body)
    body.SetCustomDataByKey('unienvSimLink', 'body')
    for name in ('link', 'rigid', 'collision', 'guide', 'proxy', 'hidden', 'visual'):
        path = '/Asset/body/' + name
        parent = UsdGeom.Xform.Define(src, path)
        UsdGeom.Cube.Define(src, path + '/box')
        if name == 'link':
            parent.GetPrim().SetCustomDataByKey('unienvSimLink', 'next')
        elif name == 'rigid':
            UsdPhysics.RigidBodyAPI.Apply(parent.GetPrim())
        elif name == 'collision':
            UsdPhysics.CollisionAPI.Apply(parent.GetPrim())
        elif name in ('guide', 'proxy'):
            parent.CreatePurposeAttr(name)
        elif name == 'hidden':
            parent.MakeInvisible()
    collider = UsdGeom.Cube.Define(src, '/Asset/body/collider')
    UsdPhysics.CollisionAPI.Apply(collider.GetPrim()).CreateCollisionEnabledAttr(True)
    attach()
    assert labels == [('/Render/Visual_8/mesh', 'body', 'box')]
    assert len(dst.GetPrimAtPath('/Render').GetChildren()) == 1


@pytest.mark.parametrize('on_shape', [False, True])
def test_reset_stack_refused(visual_stage, on_shape):
    from pxr import UsdGeom

    src, _, _, attach = visual_stage
    parent = UsdGeom.Xform.Define(src, '/Asset/body/group')
    child = UsdGeom.Cube.Define(src, '/Asset/body/group/box')
    (child if on_shape else parent).SetResetXformStack(True)
    with pytest.raises(ValueError, match='group/box.*resetXformStack'):
        attach()


def test_direct_child_reset_stack_unchanged(visual_stage):
    from pxr import UsdGeom

    src, dst, _, attach = visual_stage
    UsdGeom.Cube.Define(src, '/Asset/body/direct_reset').SetResetXformStack(True)
    attach()  # direct children keep the pre-existing reference path
    assert any(p.GetPath().name.startswith('Visual_') for p in dst.GetPrimAtPath('/Render').GetChildren())


@pytest.mark.parametrize('residual', [False, True])
def test_native_subset_visual_labels(tmp_path, monkeypatch, residual):
    from functools import partial
    from pathlib import Path

    pytest.importorskip('torch')
    pytest.importorskip('pxr.Usd')
    from pxr import Usd, UsdGeom
    from unienv_sim import Asset, ObjectSpec, SceneSpec
    from unienv_sim.world.segmentation import SegmentationTable
    from unienv_sim_isaaclab import _cameras
    from unienv_sim_isaaclab._usd import attach_visuals

    monkeypatch.setenv('UNIENV_SIM_CACHE', str(tmp_path))
    path = Path(__file__).resolve().parents[2] / 'unienv-sim/tests/fixtures/split_visual.usda'
    names = ['surface__amber', 'surface__zinc']
    if residual:
        # Add a face outside both subsets. An exact mesh-name hit must still report the merge.
        src = Usd.Stage.Open(str(path))
        src.SetEditTarget(src.GetSessionLayer())
        mesh = UsdGeom.Mesh.Get(src, '/panel/surface')
        mesh.GetPointsAttr().Set([*mesh.GetPointsAttr().Get(), (0, .6, 0)])
        mesh.GetFaceVertexCountsAttr().Set([3, 3, 3])
        mesh.GetFaceVertexIndicesAttr().Set([0, 1, 2, 0, 2, 3, 3, 2, 4])
        UsdGeom.Subset.SetFamilyType(mesh, 'materialBind', UsdGeom.Tokens.nonOverlapping)
        path = tmp_path / 'residual.usda'
        src.Export(str(path))
        names.insert(0, 'surface')
    asset = Asset.load({'*': path, 'isaaclab-newton:render': path})
    handle = asset.handle('isaaclab-newton', 'render', variant='ovrtx')
    scene = SceneSpec(.01, objects=[ObjectSpec('prop', asset, fixed=True)])
    table = SegmentationTable(scene, {'prop': handle})
    expected = ['background', *(f'prop/panel/{name}' for name in names)]
    assert table.labels['visual'] == dict(enumerate(expected))
    labels = []
    draw = SimpleNamespace(levels={'visual'}, configs=[], splats=False, ovrtx_async=False,
                           label_visual=lambda asset, prim, link, visual: labels.append((asset, link, visual)))
    monkeypatch.setattr(_cameras, 'CameraPass', lambda *args: draw)
    world = SimpleNamespace(segmentation=table, render_plan=SimpleNamespace(routes={'cam': [('seg_visual', 'ovrtx')]}))
    cameras = _cameras.Cameras(world, scene, None, '')
    stage = Usd.Stage.CreateInMemory()
    body = UsdGeom.Xform.Define(stage, '/Render').GetPrim()
    attach_visuals(stage, handle, {'panel': body}, label=partial(cameras.label_visual, 'prop'))
    assert handle.native
    assert labels == [('prop', 'panel', names[0])]
    assert cameras.usd_labels.merges == {1: (1, 2, 3) if residual else (1, 2)}
    with pytest.warns(UserWarning, match='prop/panel/unknown') as caught:
        for name in ('unknown', 'other'):
            cameras.label_visual('prop', body, 'panel', name)
    assert len(caught) == 1
