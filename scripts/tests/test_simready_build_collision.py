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
