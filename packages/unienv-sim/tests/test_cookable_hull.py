"""Offline recipe tests; no GPU or native cooking dependency."""

from dataclasses import replace

import numpy as np
import pytest

try:
    import tomllib
except ImportError:
    import tomli as tomllib

trimesh = pytest.importorskip('trimesh')
pytest.importorskip('scipy')
from scipy.spatial import ConvexHull

from unienv_sim import Asset
from unienv_sim.assets.cookable_hull import Hold, Reduced, apply, promote, reduce, reduce_colliders


def _sphere(r=.002):
    return trimesh.creation.icosphere(subdivisions=1, radius=r)


def test_planes_not_triangle_count():
    # 60 vertices, 116 triangles, 32 distinct supporting planes.
    points = trimesh.creation.cylinder(radius=.2, height=.04, sections=30).convex_hull.vertices
    result = reduce(points)
    assert not result.changed and result.hausdorff_m == 0.
    np.testing.assert_array_equal(result.points, points)


def test_vertex_limit_independent_of_face_budget():
    cylinder = trimesh.creation.cylinder(radius=.001, height=.1, sections=36).convex_hull
    result = reduce(cylinder.vertices)
    assert len(cylinder.vertices) == 72 and len(result.points) <= 64
    assert result.changed and not reduce(result.points).changed


def test_farthest_point_subset_and_exact_error():
    # 42 vertices, 80 faces: the face count, not the vertex count, drives reduction.
    points = _sphere().vertices
    result = reduce(points)
    assert isinstance(result, Reduced) and result.changed
    assert result == reduce(points.tolist())
    assert set(result.points) < set(map(tuple, points))
    np.testing.assert_array_equal(np.ptp(result.points, axis=0), np.ptp(points, axis=0))
    planes = ConvexHull(result.points).equations
    assert len(np.unique(planes.round(7), axis=0)) <= 64
    assert not reduce(result.points).changed
    assert result.hausdorff_m == pytest.approx(.000149349191648 * 2)


def test_coarse_and_degenerate_holds():
    assert reduce(_sphere(.05).vertices) == Hold('reduction too coarse')
    assert reduce(np.ones((12, 3))) == Hold('degenerate hull')
    with pytest.raises(ValueError, match='Nx3'):
        reduce([[1, 2, float('nan')]])


def _recipe(folder, source):
    (folder / 'package.toml').write_text(f'[sources]\n"*" = "{source}"\n[metadata]\nnoun = "retained"\n')
    return folder / source


def _check(folder, before, after, mapping):
    assert before.links[0].visuals == after.links[0].visuals
    assert before.links[0].inertial == after.links[0].inertial
    assert before.collision_filter == after.collision_filter
    old, = before.links[0].collisions
    new, = after.links[0].collisions
    np.testing.assert_allclose(new.origin.quat, old.origin.quat, rtol=0, atol=1e-14)
    np.testing.assert_allclose(new.origin.position, old.origin.position, rtol=0, atol=1e-14)
    assert replace(new, geometry=old.geometry, origin=old.origin) == old
    assert not reduce_colliders(after)[old.name].changed
    recipe = tomllib.loads((folder / 'package.toml').read_text())
    assert recipe['metadata'] == {'noun': 'retained'}
    row = recipe['attribution']['physics']['generated']
    assert row['tool'] == 'cookable_hull' and row['version']
    assert row['method'][old.name] == mapping[old.name].method
    assert row['source_mesh_digest'][old.name] == mapping[old.name].source_mesh_digest
    assert row['hausdorff_m'][old.name] == mapping[old.name].hausdorff_m


def _mjcf(folder, shared=False):
    pytest.importorskip('mujoco')
    path = _recipe(folder, 'apple.xml')
    _sphere().export(folder / 'fruit.obj')
    visual = 'type="mesh" mesh="fruit"' if shared else 'type="sphere" size=".01"'
    path.write_text(f'''<mujoco>
  <compiler inertiafromgeom="false"/>
  <asset><mesh name="fruit" file="fruit.obj"/></asset>
  <worldbody><body name="body">
    <freejoint/>
    <inertial pos="0 .01 0" mass=".25" diaginertia=".01 .01 .01"/>
    <geom {visual} contype="0" conaffinity="0"/>
    <geom name="shape" type="mesh" mesh="fruit" group="3" friction=".8 .003 .001"
          pos=".03 .04 .05" contype="2" conaffinity="3"/>
  </body></worldbody>
</mujoco>
''')
    return path


def test_mjcf_dedicated_obj_only(tmp_path):
    path = _mjcf(tmp_path)
    data = path.read_bytes()
    before = Asset.load(path).intrinsic_ir
    mapping = reduce_colliders(before)
    after = apply(tmp_path, mapping)
    assert path.read_bytes() == data
    _check(tmp_path, before, after, mapping)
    mesh = trimesh.load(tmp_path / 'fruit.obj', process=False)
    assert mesh.is_volume and set(map(tuple, mesh.vertices)) == set(mapping['shape'].points)
    with pytest.raises(ValueError, match='Stale'):
        apply(tmp_path, mapping)


def test_promote_rechecks_original_geometry_and_cost(tmp_path):
    path = _mjcf(tmp_path)
    source = trimesh.load(tmp_path / 'fruit.obj', process=False).vertices
    first = reduce(source)
    assert promote(source, source) == Hold('over budget')
    with pytest.raises(ValueError, match='exact vertex subset'):
        promote(source, np.asarray(first.points) + 1e-13)
    before = Asset.load(path).intrinsic_ir
    selected = promote(source, first.points[1:])
    assert selected.method == 'cook-promoted' and selected.changed
    with pytest.raises(ValueError, match='Stale'):
        apply(tmp_path, {'shape': replace(selected, hausdorff_m=0.)})
    mapping = {'shape': selected}
    after = apply(tmp_path, mapping)
    _check(tmp_path, before, after, mapping)


def test_no_edit_if_held_or_shared(tmp_path):
    path = _mjcf(tmp_path, shared=True)
    mapping = reduce_colliders(Asset.load(path).intrinsic_ir)
    data = {p: p.read_bytes() for p in tmp_path.iterdir()}
    assert apply(tmp_path, {'shape': Hold('hold')}) == Hold('hold')
    with pytest.raises(ValueError, match='dedicated'):
        apply(tmp_path, mapping)
    assert all(p.read_bytes() == value for p, value in data.items())


def test_inferred_inertia_change_rolls_back_every_file(tmp_path):
    path = _mjcf(tmp_path)
    text = path.read_text().replace('inertiafromgeom="false"', 'inertiafromgeom="true"')
    path.write_text(text)
    mapping = reduce_colliders(Asset.load(path).intrinsic_ir)
    data = {p: p.read_bytes() for p in tmp_path.iterdir()}
    with pytest.raises(ValueError, match='unrelated IR fields'):
        apply(tmp_path, mapping)
    assert all(p.read_bytes() == value for p, value in data.items())


def test_simready_named_mesh_only(tmp_path):
    pytest.importorskip('pxr.Usd')
    from pxr import Usd, UsdGeom, UsdPhysics

    path = _recipe(tmp_path, 'asset.usda')
    with (tmp_path / 'package.toml').open('a') as f:
        f.write('[attribution.physics.generated]\ntool = "prior"\n')
    layer = tmp_path / 'collision.usda'
    stage = Usd.Stage.CreateNew(str(layer))
    UsdGeom.Scope.Define(stage, '/Pieces').CreateVisibilityAttr('invisible')
    mesh = UsdGeom.Mesh.Define(stage, '/Pieces/hull_00')
    source = _sphere()
    mesh.CreatePointsAttr(source.vertices.tolist())
    mesh.CreateFaceVertexCountsAttr([3] * len(source.faces))
    mesh.CreateFaceVertexIndicesAttr(source.faces.ravel().tolist())
    mesh.CreateSubdivisionSchemeAttr('none')
    mesh.AddTranslateOp().Set((.11, .21, .34))
    UsdPhysics.CollisionAPI.Apply(mesh.GetPrim()).CreateCollisionEnabledAttr(True)
    UsdPhysics.MeshCollisionAPI.Apply(mesh.GetPrim()).CreateApproximationAttr('convexHull')
    stage.GetRootLayer().Save()
    del mesh, stage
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
    }
    def Scope "Pieces" (prepend references = @./collision.usda@</Pieces>)
    {
        over "hull_00" (prepend apiSchemas = ["MaterialBindingAPI"])
        {
            rel material:binding:physics = </Body/Mat>
        }
    }
}
''')
    data = path.read_bytes()
    before = Asset.load(path).intrinsic_ir
    mapping = reduce_colliders(before)
    after = apply(tmp_path, mapping)
    assert path.read_bytes() == data
    assert after.links[0].collisions[0].contact.friction == pytest.approx(.42)
    _check(tmp_path, before, after, mapping)
