import numpy as np
import pytest

pytest.importorskip("pxr.Usd")
pytest.importorskip("igl")
from pxr import Usd, UsdGeom, UsdPhysics as P

from library.objects.simready.contact_groups import contact_packages, _touching


def assembly(*parts):
    stage = Usd.Stage.CreateInMemory()
    UsdGeom.SetStageMetersPerUnit(stage, 1)
    UsdGeom.SetStageUpAxis(stage, 'Z')
    root = UsdGeom.Xform.Define(stage, '/Root')
    stage.SetDefaultPrim(root.GetPrim())
    root.AddTranslateOp().Set((3, 1, 4))
    for name, x, size in parts:
        body = UsdGeom.Xform.Define(stage, '/Root/' + name)
        body.AddTranslateOp().Set((x, 0, 0))
        P.RigidBodyAPI.Apply(body.GetPrim())
        P.MassAPI.Apply(body.GetPrim()).CreateMassAttr(1)
        mesh = UsdGeom.Mesh.Define(stage, body.GetPath().AppendChild('mesh'))
        mesh.CreatePointsAttr([(0, 0, 0), (size, 0, 0), (0, size, 0), (0, 0, size)])
        mesh.CreateFaceVertexCountsAttr([3]*4)
        mesh.CreateFaceVertexIndicesAttr([0, 2, 1, 0, 1, 3, 0, 3, 2, 1, 2, 3])
    stage.SetEditTarget(stage.GetSessionLayer())
    return stage


def test_transitive_contact_weld_bfs():
    stage = assembly(('base', 0, .04), ('middle', .041, .02), ('end', .062, .01))
    source = stage.GetRootLayer().ExportToString()
    component, = contact_packages(stage, 'chain', 'source.usda')
    assert component.package_id == 'chain'
    assert all('contact-chain weld' in note for note in component.notes)
    paths = component.apply(stage)
    assert len(paths) == 2
    for path, parent, child in zip(paths, ('base', 'middle'), ('middle', 'end')):
        joint = P.FixedJoint.Get(stage, path)
        assert joint.GetBody0Rel().GetTargets() == ['/Root/' + parent]
        assert joint.GetBody1Rel().GetTargets() == ['/Root/' + child]
    assert stage.GetRootLayer().ExportToString() == source


def test_split_masks_and_translates_only_sibling():
    stage = assembly(('base', 0, .04), ('rightClog_01_obj_00', .07, .01))
    original = stage.GetRootLayer().ExportToString()
    main, other = contact_packages(stage, 'clogs', 'source.usda')
    assert main.package_id == 'clogs' and main.offset is None
    assert other.package_id == 'clogs_right_clog_01' and other.package_id in main.notes[-1]
    assert '30.000 mm' in other.notes[0]
    main.apply(stage)
    assert not stage.GetPrimAtPath('/Root/rightClog_01_obj_00').IsActive()
    stage.GetSessionLayer().Clear()
    other.apply(stage)
    assert not stage.GetPrimAtPath('/Root/base').IsActive()
    body = stage.GetPrimAtPath('/Root/rightClog_01_obj_00')
    assert P.MassAPI(body).GetMassAttr().Get() == 1
    box = UsdGeom.BBoxCache(Usd.TimeCode.Default(), ['default']).ComputeWorldBound(body).ComputeAlignedRange()
    assert np.array(box.GetMin()) == pytest.approx([-.005, -.005, 0], abs=1e-8)
    assert stage.GetRootLayer().ExportToString() == original


def test_split_ids_tied_after_stripping_obj_suffix():
    stage = assembly(('base', 0, .04), ('cap_obj_00', .07, .01), ('cap_obj_01', .12, .01), ('cap_obj_02', .16, .01))
    plans = contact_packages(stage, 'meter', 'source.usda')
    assert [p.package_id for p in plans] == ['meter', 'meter_cap', 'meter_cap_2', 'meter_cap_3']


def test_contact_requires_surfaces_not_boxes_or_vertices():
    face = np.array([[[0., 0, 0], [1, 0, 0], [0, 1, 0]]])
    inside = np.array([[[.2, .2, 0], [.4, .2, 0], [.2, .4, 0]]])
    assert _touching(face, inside + [0, 0, .002])
    assert not _touching(face, inside + [0, 0, .002001])
    assert not _touching(face, inside + [.5, .5, 0])


def test_proximity_weld_is_not_reclassified_as_a_split():
    stage = assembly(('base', 0, .1), ('lid', .107, .04))
    with pytest.raises(ValueError, match='existing weld rule'):
        contact_packages(stage, 'jar', 'source.usda')


@pytest.mark.parametrize('path', ['/root/demo.usd', '../demo.usd', 'C:\\demo.usd'])
def test_split_attribution_requires_relative_source(path):
    stage = assembly(('base', 0, .04), ('lid', .07, .01))
    with pytest.raises(ValueError, match='root-relative'):
        contact_packages(stage, 'jar', path)


@pytest.mark.parametrize('world_end', [0, 1])
def test_world_anchored_joint_is_an_explicit_hold(world_end):
    stage = assembly(('base', 0, .04), ('lid', .07, .01))
    anchor = P.FixedJoint.Define(stage, '/Root/anchor')
    body = anchor.CreateBody1Rel() if world_end == 0 else anchor.CreateBody0Rel()
    body.SetTargets(['/Root/base'])
    with pytest.raises(ValueError, match='world-anchored joint'):
        contact_packages(stage, 'jar', 'source.usda')
