import importlib.util
from pathlib import Path

import numpy as np
import pytest


@pytest.fixture
def authoring():
    pytest.importorskip("pxr.Usd")
    pytest.importorskip("trimesh")
    pytest.importorskip("scipy")
    script = Path(__file__).resolve().parents[2] / "library/objects/simready/build_collision.py"
    spec = importlib.util.spec_from_file_location("simready_build_collision", script)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def rigid_fixture():
    from pxr import Usd, UsdGeom, UsdPhysics

    stage = Usd.Stage.CreateInMemory()
    body = UsdGeom.Xform.Define(stage, "/Body").GetPrim()
    stage.SetDefaultPrim(body)
    UsdGeom.SetStageUpAxis(stage, UsdGeom.Tokens.z)
    UsdGeom.SetStageMetersPerUnit(stage, 1)
    UsdPhysics.SetStageKilogramsPerUnit(stage, 1)
    UsdPhysics.RigidBodyAPI.Apply(body)
    collider = UsdGeom.Cube.Define(stage, "/Body/Collision")
    collider.GetSizeAttr().Set(0.01)
    UsdPhysics.CollisionAPI.Apply(collider.GetPrim())
    return stage, UsdPhysics.MassAPI.Apply(body)


def roundtrip(tmp_path, filename, stage, api, mass, center, inertia, axes):
    from unienv_sim.assets import Asset

    api.CreateMassAttr(mass)
    api.CreateCenterOfMassAttr(center)
    api.CreateDiagonalInertiaAttr(inertia)
    api.CreatePrincipalAxesAttr(axes)
    assert stage.GetRootLayer().Export(str(path := tmp_path / filename))
    return Asset.load(path)


def test_generated_thin_solid_inertia_survives_usd_and_native_compile(authoring, tmp_path):
    # A synthetic, closed physical solid, not upstream asset geometry.
    from pxr import Gf
    from unienv_sim.assets import validate_ir

    mujoco = pytest.importorskip("mujoco")
    surface = authoring.trimesh.creation.box(extents=(10., .099, .001))
    stage, api = rigid_fixture()
    mass, center, encoded, axes = authoring._mass("volume", api.GetPrim(), surface, 1.18026)
    props = surface.mass_properties
    exact = np.linalg.eigvalsh(props.inertia * (mass / props.mass))
    nearest = tuple(Gf.Vec3f(*exact))
    assert exact[2] - exact[1] < exact[0]  # physical in the generator's precision
    assert nearest[2] - nearest[1] > nearest[0]  # old independent float3 conversion
    assert tuple(encoded) == (*nearest[:2], float(np.nextafter(np.float32(nearest[2]), np.float32(0))))

    old = roundtrip(tmp_path, "independent_rounding.usda", stage, api, mass, center, nearest, axes)
    assert [d.code for d in validate_ir(old.ir)] == ["INERTIA_TRIANGLE_VIOLATION"]
    fixed = roundtrip(tmp_path, "physical_rounding.usda", stage, api, mass, center, encoded, axes)
    assert not validate_ir(fixed.ir)
    model = mujoco.MjModel.from_xml_path(str(fixed.handle("mujoco", "physics").file("mjcf")))
    assert model.body_mass[1] == pytest.approx(mass)
    assert np.allclose(sorted(model.body_inertia[1]), encoded, rtol=1e-12, atol=0.)


def test_generated_ordinary_inertia_and_component_order_stay_exact(authoring):
    from pxr import Gf

    moments = (5., 3., 4.)  # helper accepts component order as given, no axis reorder
    assert authoring._generated_diagonal_inertia(moments) == Gf.Vec3f(*moments)
    surface = authoring.trimesh.creation.box(extents=(2., 2., 4.))
    stage, api = rigid_fixture()
    mass, _, encoded, _ = authoring._mass("axisymmetric-volume", api.GetPrim(), surface, 3.)
    assert mass == 3. and encoded == Gf.Vec3f(5., 5., 2.)


@pytest.mark.parametrize("bad", [(1., 2., 3.01), (0., 2., 2.), (np.nan, 2., 2.),
                                 (1e-50, 2., 2.), (1e40, 1e40, 1e40)])
def test_generated_nonphysical_or_unrepresentable_inertia_is_held(authoring, bad):
    with pytest.raises(authoring.Skip) as exc:
        authoring._generated_diagonal_inertia(bad)
    assert exc.value.reason == "mass_review"


def test_invalid_authored_inertia_is_not_rewritten(authoring, tmp_path):
    from pxr import Gf
    from unienv_sim.assets import validate_ir

    stage, api = rigid_fixture()
    bad = Gf.Vec3f(1., 2., 4.)
    api.CreateMassAttr(1.)
    api.CreateCenterOfMassAttr(Gf.Vec3f(0.))
    api.CreateDiagonalInertiaAttr(bad)
    api.CreatePrincipalAxesAttr(Gf.Quatf(1.))
    values = authoring._mass("authored", api.GetPrim(), None, 1.)
    assert values[2] == bad  # preserve upstream assertion; downstream check still rejects it
    asset = roundtrip(tmp_path, "authored.usda", stage, api, *values)
    assert [d.code for d in validate_ir(asset.ir)] == ["INERTIA_TRIANGLE_VIOLATION"]


def subset_tetrahedron(path, family=None, *, extra_visual=False):
    from pxr import Gf, Sdf, Usd, UsdGeom, UsdPhysics, UsdShade

    path.parent.mkdir()
    stage = Usd.Stage.CreateNew(str(path))
    body = UsdGeom.Xform.Define(stage, "/Body").GetPrim()
    stage.SetDefaultPrim(body)
    UsdGeom.SetStageUpAxis(stage, UsdGeom.Tokens.z)
    UsdGeom.SetStageMetersPerUnit(stage, 1)
    UsdPhysics.SetStageKilogramsPerUnit(stage, 1)
    UsdPhysics.RigidBodyAPI.Apply(body)
    mesh = UsdGeom.Mesh.Define(stage, "/Body/Mesh")
    mesh.CreatePointsAttr([Gf.Vec3f(*p) for p in ((0, 0, 0), (.1, 0, 0), (0, .1, 0), (0, 0, .1))])
    mesh.CreateFaceVertexCountsAttr([3] * 4)
    mesh.CreateFaceVertexIndicesAttr([0, 2, 1, 0, 1, 3, 0, 3, 2, 1, 2, 3])
    mesh.CreateSubdivisionSchemeAttr(UsdGeom.Tokens.none)
    UsdPhysics.CollisionAPI.Apply(mesh.GetPrim())
    contact = UsdShade.Material.Define(stage, "/Body/Contact")
    UsdPhysics.MaterialAPI.Apply(contact.GetPrim())
    UsdShade.MaterialBindingAPI.Apply(mesh.GetPrim()).Bind(contact, materialPurpose="physics")
    parts = [("Red", [0, 1], (1, 0, 0)), ("Blue", [2, 3], (0, 0, 1))]
    if family == "nonOverlapping":
        parts = parts[:1]  # the importer emits a residual visual for faces 2 and 3
    if family is not None:
        for name, faces, rgb in parts:
            mat = UsdShade.Material.Define(stage, f"/Body/{name}")
            shader = UsdShade.Shader.Define(stage, f"/Body/{name}/Preview")
            shader.CreateIdAttr("UsdPreviewSurface")
            shader.CreateInput("diffuseColor", Sdf.ValueTypeNames.Color3f).Set(Gf.Vec3f(*rgb))
            mat.CreateSurfaceOutput().ConnectToSource(shader.ConnectableAPI(), "surface")
            subset = UsdGeom.Subset.CreateGeomSubset(mesh, name, "face", faces, "materialBind", family)
            UsdShade.MaterialBindingAPI.Apply(subset.GetPrim()).Bind(mat)
    if extra_visual:
        UsdGeom.Cube.Define(stage, "/Body/UnrelatedVisual")
    stage.GetRootLayer().Save()


def build_tetrahedron(authoring, source):
    return authoring._build("tetrahedron", source, source.parent, source_rel=source.name,
                            fit="hull", model="volume", target_mass=.15)


@pytest.mark.parametrize("family", ["partition", "nonOverlapping"])
def test_material_subsets_keep_one_whole_collider_and_mass(authoring, tmp_path, family):
    split = tmp_path / "split" / "source.usda"
    plain = tmp_path / "plain" / "source.usda"
    subset_tetrahedron(split, family)
    subset_tetrahedron(plain)

    original, = authoring.USDImporter().load(split).ir.links
    assert len(original.visuals) == 2 and len(original.collisions) == 1
    assert build_tetrahedron(authoring, split) == build_tetrahedron(authoring, plain)
    for name in ("asset.usda", "collision.usda"):
        assert (split.parent / name).read_bytes() == (plain.parent / name).read_bytes()
    prepared, = authoring.USDImporter().load(split.parent / "asset.usda").ir.links
    assert prepared.visuals == original.visuals
    assert len(prepared.collisions) == 1
    assert prepared.collisions[0].mesh_approximation == "convex_hull"


def test_material_subsets_do_not_admit_an_unrelated_visual(authoring, tmp_path):
    source = tmp_path / "split" / "source.usda"
    subset_tetrahedron(source, "partition", extra_visual=True)
    with pytest.raises(authoring.Skip) as exc:
        build_tetrahedron(authoring, source)
    assert exc.value.reason == "visual_review"


@pytest.mark.parametrize("shape", ["sphere", "open-cylinder"])
def test_shell_principal_moments(authoring, shape):
    mass, r, h = 1.4, .7, 1.1
    if shape == "sphere":
        surface = authoring.trimesh.creation.icosphere(subdivisions=5, radius=r)
        expected = [2 / 3 * mass * r**2] * 3
    else:
        surface = authoring.trimesh.creation.cylinder(radius=r, height=h, sections=512)
        surface.update_faces(abs(surface.face_normals[:, 2]) < .5)
        expected = [mass * (r**2 / 2 + h**2 / 12)] * 2 + [mass * r**2]
    surface.apply_translation([3., 4., 5.])
    _, center, moments, _ = authoring._mass("volume", None, surface, mass, inertia="shell")
    np.testing.assert_allclose(center, [3., 4., 5.])
    np.testing.assert_allclose(moments, expected, rtol=5e-4)


def test_intake_blocks_out_of_class_mass_before_writing(authoring, tmp_path):
    source = tmp_path / "input" / "source.usda"
    subset_tetrahedron(source, "partition")
    dest = tmp_path / "output"
    with pytest.warns(UserWarning, match=r"D\+"), pytest.raises(authoring.Skip, match=r"W\+") as exc:
        authoring._build("kitchenware_kettle_test", source, dest, source_rel=source.name,
                         fit="hull", model="volume", target_mass=15., mass_basis="authored")
    assert exc.value.reason == "mass_review"
    assert not dest.exists()


def test_free_support_report_and_fixed_bypass(authoring, tmp_path):
    source = tmp_path / "input" / "source.usda"
    subset_tetrahedron(source)
    free = build_tetrahedron(authoring, source)
    assert free["support_foot"]["ok"]
    assert free["support_foot"]["changed_hulls"] == []
    fixed = authoring._build("tetrahedron", source, source.parent, source_rel=source.name,
                             fit="hull", model="volume", target_mass=.15, fixed=True)
    assert fixed == {**free, "support_foot": None}


def test_support_hold_before_writing(authoring, tmp_path):
    from pxr import Usd, UsdGeom

    source = tmp_path / "input" / "source.usda"
    subset_tetrahedron(source)
    stage = Usd.Stage.Open(str(source))
    # A single low corner, far outside a foot adjustment.
    mesh = UsdGeom.Mesh.Get(stage, "/Body/Mesh")
    mesh.GetPointsAttr().Set([(0, 0, -.02), (.1, 0, 0), (0, .1, 0), (0, 0, .1)])
    stage.GetRootLayer().Save()
    with pytest.raises(authoring.Skip) as exc:
        build_tetrahedron(authoring, source)
    assert exc.value.reason == "support_review"
    assert not exc.value.support_foot["ok"]
    assert not (source.parent / "collision.usda").exists()


def test_in_tree_recipe_requires_staged_review(authoring, tmp_path):
    pytest.importorskip("unienv_sim_assets")
    library = Path(authoring.__file__).resolve().parent
    row = {"id": "objects/simready/dishware_bowl_a01"}
    receipt = authoring._run(row, library, tmp_path)
    assert receipt["status"] == "skipped" and receipt["reason"] == "existing_recipe"
