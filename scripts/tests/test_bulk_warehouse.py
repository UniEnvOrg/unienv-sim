"""Offline checks for Warehouse intake. No network resolver or MDL runtime."""
from pathlib import Path
import sys

import pytest

pytest.importorskip('pxr')
from pxr import Sdf, Usd, UsdGeom, UsdPhysics

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from _bulk_usd_sources import closure
from _bulk_artvip import replace_colliders
from _bulk_usd_wrapper import _check_colliders, _density_screen, _warehouse_units
from _bulk_warehouse import ONLINE, Warehouse, block_online, package_name, planar_colliders, tiles, warehouse_index
from _warehouse_mdl import parse_wrapper
sys.path.pop(0)


def test_csv_roots(tmp_path):
    glasses = 'sm_accessory_eyeglasses_a01_simready_01'
    csv = ('asset_name,relative_path,classification,label,mass\n'
           f'{glasses},Props/general/hand/{glasses},Prop general hand manipulation,specs,\n'
           'SM_Test_01_physics,Props/general/SM_Test_01_physics.usd,Prop general,Hand Truck,15\n'
           'Scene,Props/general/Scene.usda,Assembly,warehouse,\n')
    index = warehouse_index(csv.encode())
    assert list(index) == [glasses, 'sm_test_01_physics']
    assert index[glasses][1].name == glasses + '.usd'
    assert index['sm_test_01_physics'][::2] == ('hand_truck', '15')
    assert package_name('sm_convertiblesteelhandtruck_a02_red_01_physics', tmp_path) == 'convertible_steel_hand_truck_a02_red'
    adapter = Warehouse.__new__(Warehouse)
    adapter.index = index
    with pytest.raises(ValueError, match='scope'):
        adapter.entry(glasses)
    with pytest.raises(ValueError, match='Invalid'):
        warehouse_index(csv.replace('Props/general/SM', 'Props/general/../SM').encode())


CALL = ('export material Metal(*) = ::OmniPBR(diffuse_texture: texture_2d("./x.png"), '
        'diffuse_tint: color(1., .5, 0), metallic_constant: 1, enable_opacity: false);')


def test_named_literal_omnipbr_only():
    args = parse_wrapper(CALL, 'Metal')
    assert args['diffuse_texture'].path == './x.png'
    assert args['diffuse_tint'] == (1., .5, 0.)
    assert args['enable_opacity'] is False
    assert args['metallic_constant'] == 1.
    for bad in (CALL + CALL, CALL.replace('OmniPBR', 'Other'), CALL.replace('false', 'f()'),
                CALL.replace('Metal', 'Plastic'), CALL.replace('1.', '1e999'), CALL + 'execute();',
                CALL.replace('texture_2d', 'map'), 'import ::other::*;' + CALL):
        with pytest.raises(ValueError, match='mdl-wrapper'):
            parse_wrapper(bad, 'Metal')


def test_exact_reference_only(tmp_path):
    path = tmp_path / 'scene.usda'
    site = '/RootNode/Materials/physics_metal'
    url = ONLINE + 'physics_metal.usda'
    layer = Sdf.Layer.CreateNew(str(path))
    prim = Sdf.CreatePrimInLayer(layer, site)
    prim.referenceList.prependedItems = [Sdf.Reference(url)]
    other = Sdf.CreatePrimInLayer(layer, site + '_copy')
    other.referenceList.prependedItems = [Sdf.Reference(url)]
    layer.Save()
    assert block_online(path) == {site: url}
    assert not prim.referenceList.GetAppliedItems()
    assert other.referenceList.GetAppliedItems()[0].assetPath == url
    with pytest.raises(ValueError, match='Forbidden'):
        closure(path)


def test_expand_before_prefetch(tmp_path):
    root = tmp_path / 'tiles.usda'
    root.write_text('#usda 1.0\ndef Xform "X" {\n    asset a = @t.<UDIM>.png@\n}\n')
    fetched = []

    def expand(pattern):
        return [pattern.with_name(name) for name in tiles(pattern.name, ['t.1001.png', 't.1002.png', 'u.1003.png'])]

    def fetch(path):
        fetched.append(path.name)
        path.touch()

    closure(root, fetch, expand=expand)
    assert sorted(fetched) == ['t.1001.png', 't.1002.png']
    with pytest.raises(ValueError, match='Missing'):
        tiles('x.<UDIM>.png', ['x.01.png'])


def test_dynamic_collider_required():
    stage = Usd.Stage.CreateInMemory()
    root = UsdGeom.Xform.Define(stage, '/Body').GetPrim()
    with pytest.raises(ValueError, match='no dynamic owner'):
        _check_colliders(stage, dynamic=True)
    UsdPhysics.RigidBodyAPI.Apply(root)
    box = UsdGeom.Cube.Define(stage, '/Body/Box').GetPrim()
    enabled = UsdPhysics.CollisionAPI.Apply(box).CreateCollisionEnabledAttr(False)
    with pytest.raises(ValueError, match='no-collider'):
        _check_colliders(stage, dynamic=True)
    enabled.Set(True)
    _check_colliders(stage, dynamic=True)


def test_density_bounds():
    assert _density_screen(27, 1, 'wood')
    assert _density_screen(3300, 1, 'wood')
    assert not _density_screen(3301, 1, 'wood')
    assert _density_screen(11000, 1, 'steel')
    assert not _density_screen(26, 1, 'steel')
    assert not _density_screen(10, 0, 'steel')


@pytest.mark.parametrize(('unit', 'correction'), [(.01, 1.), (1., .1)])
def test_reference_scaled_once(unit, correction):
    source = Usd.Stage.CreateInMemory()
    UsdGeom.SetStageMetersPerUnit(source, unit)
    root = UsdGeom.Xform.Define(source, '/Root')
    root.AddTranslateOp().Set((100, 0, 0))
    source.SetDefaultPrim(root.GetPrim())
    mesh = UsdGeom.Mesh.Define(source, '/Root/P')
    mesh.AddTranslateOp().Set((0, 50, 0))
    wrapper = Usd.Stage.CreateInMemory()
    placement = UsdGeom.Xform.Define(wrapper, '/Link/Source').GetPrim()
    placement.GetReferences().AddReference(source.GetRootLayer().identifier)
    _warehouse_units(source, wrapper, placement, correction)
    assert UsdGeom.GetStageMetersPerUnit(wrapper) == 1.
    assert UsdGeom.GetStageMetersPerUnit(source) == unit
    assert len(root.GetOrderedXformOps()) == 1
    point = wrapper.GetPrimAtPath('/Link/Source/P')
    matrix = UsdGeom.XformCache().GetLocalToWorldTransform(point)
    factor = unit * correction
    assert list(matrix.ExtractTranslation()) == pytest.approx([100 * factor, 50 * factor, 0.])
    assert matrix[2][2] == pytest.approx(factor)


@pytest.mark.parametrize('dynamic', [True, False])
@pytest.mark.parametrize('gap', [.001, .003])
def test_decal_backed_or_slab(dynamic, gap):
    trimesh = pytest.importorskip('trimesh')
    stage = Usd.Stage.CreateInMemory()
    UsdGeom.SetStageMetersPerUnit(stage, 1.)
    root = UsdGeom.Xform.Define(stage, '/Body').GetPrim()
    stage.SetDefaultPrim(root)
    if dynamic:
        UsdPhysics.RigidBodyAPI.Apply(root)

    def collider(name, points, indices):
        mesh = UsdGeom.Mesh.Define(stage, '/Body/' + name)
        mesh.CreatePointsAttr(points)
        mesh.CreateFaceVertexCountsAttr([3] * (len(indices) // 3))
        mesh.CreateFaceVertexIndicesAttr(indices)
        api = UsdPhysics.CollisionAPI.Apply(mesh.GetPrim())
        UsdPhysics.MeshCollisionAPI.Apply(mesh.GetPrim()).CreateApproximationAttr('convexHull')
        return api

    box = trimesh.creation.box(extents=(2, 2, .1))
    panel = collider('panel', box.vertices.tolist(), box.faces.flatten().tolist())
    decal = collider('decal', [(x, y, .05 + gap) for x, y in ((0, 0), (1, 0), (1, 1), (0, 1))],
                     [0, 1, 2, 0, 2, 3])
    stats = {}
    slabs = planar_colliders(stage, stats)
    assert bool(slabs) == (gap > .002)
    assert bool(stats.get('backed_planar_colliders')) == (gap <= .002)
    _, n, _, _ = replace_colliders(stage, stats=stats, static_slabs=slabs)
    assert panel.GetCollisionEnabledAttr().Get()
    assert not decal.GetCollisionEnabledAttr().Get()
    assert n == int(gap > .002)
    if n:
        piece = UsdGeom.Mesh.Get(stage, '/Body/UniEnvConvex_0000')
        z = [p[2] for p in piece.GetPointsAttr().Get()]
        assert max(z) - min(z) == pytest.approx(.002, abs=1e-7)


def test_marker_hulls_by_authored_subtree():
    import numpy as np
    import trimesh
    from _bulk_warehouse import marker_hulls

    stage = Usd.Stage.CreateInMemory()
    root = UsdGeom.Xform.Define(stage, '/Root')
    stage.SetDefaultPrim(root.GetPrim())
    root.AddTranslateOp().Set((42, 0, 0))
    UsdPhysics.RigidBodyAPI.Apply(root.GetPrim())
    cube = trimesh.creation.box()
    meshes = []
    for i, name in enumerate(['box'] + list('abcdefghijkl')):
        prefix = f'/Root/Geometry/sm_stationery_markers_alcohol_{name}_a01_01'
        UsdGeom.Xform.Define(stage, prefix).AddTranslateOp().Set((i, 0, 0))
        for j in range(2 if i == 0 else 6):
            mesh = UsdGeom.Mesh.Define(stage, f'{prefix}/cap/part_{j}')
            mesh.AddTranslateOp().Set((0, j, 0))
            mesh.CreatePointsAttr(cube.vertices.tolist())
            mesh.CreateFaceVertexCountsAttr([3] * len(cube.faces))
            mesh.CreateFaceVertexIndicesAttr(cube.faces.ravel().tolist())
            meshes.append(UsdPhysics.CollisionAPI.Apply(mesh.GetPrim()))
    meshes[-1].CreateCollisionEnabledAttr(False)
    with pytest.raises(ValueError, match='twelve'):
        marker_hulls(stage, {})
    meshes[-1].CreateCollisionEnabledAttr(True)
    stats = {}
    assert len(marker_hulls(stage, stats)) == 74
    assert stats['marker_hulls'] == 13
    assert not any(m.GetCollisionEnabledAttr().Get() for m in meshes)
    for i in range(13):
        mesh = UsdGeom.Mesh.Get(stage, f'/Root/UniEnvConvex_{i:04d}')
        points = np.asarray(mesh.GetPointsAttr().Get())
        assert points.min(axis=0).tolist() == [i - .5, -.5, -.5]
        assert points.max(axis=0).tolist() == [i + .5, 5.5 if i else 1.5, .5]
