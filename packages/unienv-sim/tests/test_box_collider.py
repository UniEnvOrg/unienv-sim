"""Small, offline box refits in editable scratch packages."""

from dataclasses import replace
from xml.etree import ElementTree as ET

import numpy as np
import pytest

try:
    import tomllib
except ImportError:
    import tomli as tomllib

trimesh = pytest.importorskip('trimesh')
pytest.importorskip('scipy')
pytest.importorskip('shapely', minversion='2')

from unienv_sim import Asset
from unienv_sim.assets._kinematics import compose, matrix
from unienv_sim.assets.box_collider import BoxFit, Hold, apply, fit, fit_colliders
from unienv_sim.assets.ir import Box


def _plate():
    plate = trimesh.creation.box([.22, .14, .001])
    plate.apply_transform(trimesh.transformations.euler_matrix(.17, .31, -.74))
    return plate.apply_translation([.12, -.07, .2])


def test_true_thickness_and_collider_local_pose():
    plate = _plate()
    box = fit(plate.vertices, plate.faces)
    assert isinstance(box, BoxFit)
    assert sorted(box.size) == pytest.approx([.001, .14, .22], abs=1e-12)
    pose = matrix(box.pose)
    local = (plate.vertices - pose[:3, 3]) @ pose[:3, :3]
    assert np.max(np.abs(np.abs(local) - np.array(box.size) / 2)) < 1e-12
    assert len(box.corner_residuals) == 8
    assert max(box.corner_residuals) < 1e-12
    assert box == fit(plate.vertices.tolist(), plate.faces.tolist())


def test_bevels_use_clipped_layer_not_nearest_3d_point_or_footprint():
    # Across thickness the walls reach the full rectangle at mid-height,
    # but roll inward on the broad faces. Compare two bevel depths.
    def bevel(inset):
        points = [(i * (.1 - abs(k) * inset), j * .06, k * .0005)
                  for i in (-1, 1) for j in (-1, 1) for k in (-1, 0, 1)]
        mesh = trimesh.Trimesh(points).convex_hull
        return fit(mesh.vertices, mesh.faces)

    # Nearest point at a corner is >0.1 mm below the face, but in the
    # 0.1 mm layer a point is within 1.2 mm (limit 2% of 120 mm = 2.4 mm).
    assert bevel(.0015).corner_residuals == pytest.approx([.0012] * 8)
    assert bevel(.0035) == Hold('not box-like')


def test_planar_limit_does_not_grow_with_strip_length():
    strip = trimesh.creation.cylinder(.02, .001, sections=32)
    strip.apply_scale([200, 1, 1])
    assert fit(strip.vertices, strip.faces) == Hold('not box-like')
    assert fit([[0, 0, 0], [1, 0, 0], [1, 1, 0]], [[0, 1, 2]]) == Hold('degenerate hull')
    with pytest.raises(ValueError, match='triangles'):
        fit(strip.vertices, [[0, 1, 1000]])


def _recipe(path, source):
    (path / 'package.toml').write_text(f'[sources]\n"*" = "{source}"\n[attribution]\ntext = "retained"\n')
    return path / source


def _check_attribution(path, box):
    attribution = tomllib.loads((path / 'package.toml').read_text())['attribution']
    assert attribution['text'] == 'retained'
    generated = attribution['physics']['generated']
    assert generated['tool'] == 'box_collider' and generated['version']
    assert generated['source_mesh_digest'] == box.source_mesh_digest
    assert generated['obb_method'] == box.obb_method
    assert generated['tolerances']['thin_m'] == .0001


def _check_box(old, new, box):
    assert isinstance(new.geometry, Box)
    assert new.geometry.size == pytest.approx(box.size, rel=0., abs=1e-9)
    expected = compose(old.origin, box.pose)
    np.testing.assert_allclose(matrix(new.origin), matrix(expected), rtol=0, atol=1e-9)
    assert replace(new, geometry=old.geometry, origin=old.origin, mesh_approximation=old.mesh_approximation) == old


def test_usd_referenced_layer_keeps_binding_and_collision_api(tmp_path):
    pytest.importorskip('pxr.Usd')
    from pxr import Usd, UsdGeom, UsdPhysics

    path = _recipe(tmp_path, 'asset.usda')
    with (tmp_path / 'package.toml').open('a') as stream:
        stream.write('[attribution.physics.generated]\ntool = "prior"\n[metadata]\nlabel = "kept"\n')
    layer = tmp_path / 'collision.usda'
    stage = Usd.Stage.CreateNew(str(layer))
    scope = UsdGeom.Scope.Define(stage, '/Pieces')
    scope.CreateVisibilityAttr('invisible')
    plate = _plate()
    mesh = UsdGeom.Mesh.Define(stage, '/Pieces/plate')
    mesh.CreatePointsAttr(plate.vertices.tolist())
    mesh.CreateFaceVertexCountsAttr([3] * len(plate.faces))
    mesh.CreateFaceVertexIndicesAttr(plate.faces.ravel().tolist())
    mesh.CreateSubdivisionSchemeAttr('none')
    mesh.AddTranslateOp().Set((.11, .21, .34))
    UsdPhysics.CollisionAPI.Apply(mesh.GetPrim()).CreateCollisionEnabledAttr(True)
    UsdPhysics.MeshCollisionAPI.Apply(mesh.GetPrim()).CreateApproximationAttr('convexHull')
    stage.GetRootLayer().Save()
    del mesh, scope, stage
    path.write_text('''#usda 1.0
(
    defaultPrim = "Body"
    metersPerUnit = 1
    upAxis = "Z"
)
def Xform "Body" (prepend apiSchemas = ["PhysicsRigidBodyAPI", "PhysicsMassAPI"])
{
    float physics:mass = 0.2
    point3f physics:centerOfMass = (0, 0, 0.05)
    float3 physics:diagonalInertia = (0.01, 0.01, 0.01)
    quatf physics:principalAxes = (1, 0, 0, 0)
    def Cube "Visual" {
        double size = 0.05
    }
    def Material "Mat" (prepend apiSchemas = ["PhysicsMaterialAPI"])
    {
        float physics:dynamicFriction = 0.42
        float physics:restitution = 0.2
    }
    def Scope "Pieces" (prepend references = @./collision.usda@</Pieces>)
    {
        over "plate" (prepend apiSchemas = ["MaterialBindingAPI"])
        {
            rel material:binding:physics = </Body/Mat>
        }
    }
}
''')
    data = path.read_bytes()
    before = Asset.load(path).intrinsic_ir
    mapping = fit_colliders(before)
    after = apply(tmp_path, mapping)
    assert path.read_bytes() == data
    assert before.links[0].visuals == after.links[0].visuals
    assert before.links[0].inertial == after.links[0].inertial
    old, = before.links[0].collisions
    new, = after.links[0].collisions
    assert new.contact.friction == pytest.approx(.42)
    _check_box(old, new, mapping['plate'])
    stage = Usd.Stage.Open(str(layer))
    prim = stage.GetPrimAtPath('/Pieces/plate')
    assert prim.IsA(UsdGeom.Cube) and UsdGeom.Cube(prim).GetSizeAttr().Get() == 1
    np.testing.assert_array_equal(UsdGeom.Cube(prim).GetExtentAttr().Get(), [[-.5] * 3, [.5] * 3])
    assert prim.HasAPI(UsdPhysics.CollisionAPI) and not prim.HasAPI(UsdPhysics.MeshCollisionAPI)
    assert not prim.HasProperty('points') and not prim.HasProperty('physics:approximation')
    _check_attribution(tmp_path, mapping['plate'])
    assert tomllib.loads((tmp_path / 'package.toml').read_text())['metadata']['label'] == 'kept'


def _mjcf(tmp_path, second=None, visible=False):
    pytest.importorskip('mujoco')
    path = _recipe(tmp_path, 'model.xml')
    _plate().export(tmp_path / 'plate.obj')
    assets, extra = '', ''
    if second is not None:
        second.export(tmp_path / 'other.obj')
        assets = '<mesh name="other" file="other.obj"/>'
        extra = '<geom name="other" class="col" type="mesh" mesh="other"/>'
    path.write_text(f'''<mujoco>
  <compiler inertiafromgeom="false"/>
  <default><default class="col"><geom friction=".8 .003 .001" group="{2 if visible else 3}"/></default></default>
  <asset><mesh name="plate" file="plate.obj"/>{assets}</asset>
  <worldbody><body name="part">
    <freejoint/>
    <inertial pos="0 .01 0" mass=".250" diaginertia=".01 .01 .01"/>
    <geom type="sphere" size=".05" contype="0" conaffinity="0"/>
    <geom name="piece" class="col" type="mesh" mesh="plate" axisangle="1 0 0 20"
          pos=".03 .04 .05" contype="2" conaffinity="3"/>
    {extra}
  </body></worldbody>
</mujoco>
''')
    return path


def test_mjcf_round_trip(tmp_path):
    path = _mjcf(tmp_path)
    before = Asset.load(path).intrinsic_ir
    mapping = fit_colliders(before)
    after = apply(tmp_path, mapping)
    assert before.links[0].inertial == after.links[0].inertial
    assert before.collision_filter == after.collision_filter
    assert before.links[0].visuals == after.links[0].visuals
    assert '<inertial pos="0 .01 0" mass=".250" diaginertia=".01 .01 .01"/>' in path.read_text()
    geom = ET.parse(path).find('.//geom[@name="piece"]')
    assert geom.get('class') == 'col' and geom.get('type') == 'box'
    assert geom.get('contype') == '2' and geom.get('conaffinity') == '3'
    assert 'mesh' not in geom.attrib and 'axisangle' not in geom.attrib
    _check_box(before.links[0].collisions[0], after.links[0].collisions[0], mapping['piece'])
    _check_attribution(tmp_path, mapping['piece'])


def test_incomplete_and_stale_fits_do_not_edit_files(tmp_path):
    path = _mjcf(tmp_path, trimesh.creation.icosphere())
    before = path.read_bytes(), (tmp_path / 'package.toml').read_bytes()
    mapping = fit_colliders(Asset.load(path).intrinsic_ir)
    assert isinstance(mapping['other'], Hold)
    assert isinstance(apply(tmp_path, mapping), Hold)
    assert isinstance(apply(tmp_path, {'piece': mapping['piece']}), Hold)
    with pytest.raises(ValueError, match='Stale'):
        apply(tmp_path, {**mapping, 'piece': replace(mapping['piece'], size=(1., 1., 1.))})
    assert before == (path.read_bytes(), (tmp_path / 'package.toml').read_bytes())


def test_reject_and_restore_on_visual_change(tmp_path):
    path = _mjcf(tmp_path, visible=True)
    before = path.read_bytes(), (tmp_path / 'package.toml').read_bytes()
    mapping = fit_colliders(Asset.load(path).intrinsic_ir)
    with pytest.raises(ValueError, match='unrelated IR fields'):
        apply(tmp_path, mapping)
    assert before == (path.read_bytes(), (tmp_path / 'package.toml').read_bytes())


def test_multiple_boxes_are_one_edit_without_writing_through_links(tmp_path):
    path = _mjcf(tmp_path, trimesh.creation.box([.14, .16, .002]))
    original = path.read_bytes()
    linked = tmp_path / 'original.xml'
    linked.hardlink_to(path)
    before = Asset.load(path).intrinsic_ir
    mapping = fit_colliders(before)
    after = apply(tmp_path, mapping)
    assert linked.read_bytes() == original
    assert len(after.links[0].collisions) == 2
    for old, new in zip(before.links[0].collisions, after.links[0].collisions, strict=True):
        _check_box(old, new, mapping[old.name])
    attribution = tomllib.loads((tmp_path / 'package.toml').read_text())['attribution']
    assert attribution['physics']['generated']['source_mesh_digest'] == {
        name: box.source_mesh_digest for name, box in mapping.items()}
