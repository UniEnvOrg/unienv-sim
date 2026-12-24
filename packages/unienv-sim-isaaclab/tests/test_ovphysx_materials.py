"""Physics material sharing must not turn per-shape edits into global edits."""
import numpy as np
import pytest


def test_material_key_includes_physx_extensions():
    usd = pytest.importorskip("pxr.Usd")
    from pxr import Sdf, UsdPhysics, UsdShade
    from unienv_sim_isaaclab._ovphysx import share_physics_materials

    stage = usd.Stage.CreateInMemory()
    link = stage.DefinePrim("/env/link", "Xform")
    link.SetCustomDataByKey("unienvSimLink", True)
    shapes = []
    for i, (combine, stiffness) in enumerate((("min", 3.), ("min", 3.), ("max", 3.), ("max", 5.))):
        shape = stage.DefinePrim(f"/env/link/C{i}", "Cube")
        shapes.append(shape)
        UsdPhysics.CollisionAPI.Apply(shape)
        mat = UsdShade.Material.Define(stage, shape.GetPath().AppendChild("PhysicsMaterial"))
        prim = mat.GetPrim()
        UsdPhysics.MaterialAPI.Apply(prim).CreateDynamicFrictionAttr(.4)
        prim.AddAppliedSchema("PhysxMaterialAPI")
        prim.CreateAttribute("physxMaterial:frictionCombineMode", Sdf.ValueTypeNames.Token, False).Set(combine)
        prim.CreateAttribute("physxMaterial:compliantContactStiffness", Sdf.ValueTypeNames.Float, False).Set(stiffness)
        UsdShade.MaterialBindingAPI.Apply(shape).Bind(mat, materialPurpose="physics")
    share_physics_materials(stage, "/env")
    targets = [p.GetRelationship("material:binding:physics").GetTargets()[0] for p in shapes]
    assert targets[0] == targets[1] and len(set(targets)) == 3
    last = stage.GetPrimAtPath(targets[-1])
    assert last.GetAttribute("physxMaterial:compliantContactStiffness").Get() == 5.
    assert last.GetAttribute("physxMaterial:frictionCombineMode").Get() == "max"


def test_table_error_translates_only_the_actual_capacity_failure():
    api = pytest.importorskip("ovphysx.api")
    from pxr import Usd, UsdPhysics, UsdShade
    from unienv_sim.errors import UnsupportedError
    from unienv_sim_isaaclab._ovphysx import check_material_capacity

    stage = Usd.Stage.CreateInMemory()
    UsdPhysics.MaterialAPI.Apply(UsdShade.Material.Define(stage, "/env/A").GetPrim())
    task = api.Task(api.ApiStatus.SUCCESS, 1, 0)
    check_material_capacity(api.TaskError(((task, "unrelated failure"),)), stage, "/env", 1024)
    error = api.TaskError(((task, "PxPhysics::createMaterial: limit of 64K materials reached."),))
    with pytest.raises(UnsupportedError, match="64K.*1024 environments.*1 authored") as raised:
        check_material_capacity(error, stage, "/env", 1024)
    assert raised.value.__cause__ is error


@pytest.mark.gpu
@pytest.mark.physx
@pytest.mark.parametrize(("cpu_materials", "named"), [(False, False), (True, False), (True, True)])
def test_materials_across_clones_and_named_shapes(isaac_world, isaac_backend, cpu_materials, named):
    from unienv_sim import Asset, ObjectSpec, Pose, SceneSpec
    from unienv_sim.assets import AssetOverrides, GeomOverride
    from unienv_sim.assets.ir import (
        AssetIR,
        Box,
        CollisionGeom,
        ContactParams,
        Inertial,
        Link,
    )
    from unienv_sim.conformance.scenes import initialize
    from unienv_sim_isaaclab.components import BodyProperties

    mass = Inertial(.2, inertia=(.001, .001, .001, 0., 0., 0.))
    geoms = tuple(CollisionGeom(name, Box((.04, .04, .04)), Pose((0., .06 * i, 0.)), ContactParams(friction=.5))
                  for i, name in enumerate(("left", "right")))
    asset = Asset(AssetIR("item", "root", (Link("root", mass, collisions=geoms),)))
    patch = AssetOverrides(collision_geoms={"root/right": GeomOverride(friction=.75)})
    scene = SceneSpec(.002, objects=[ObjectSpec("a", asset), ObjectSpec("b", asset, Pose((1., 0., 0.)), overrides=patch if named else None)])
    w = initialize(isaac_world(scene, physics=isaac_backend, num_envs=3, render=False,
                               options={"runtime_materials_on_cpu": cpu_materials}))
    import warp as wp
    from ovphysx.types import SimObjectType
    from pxr import Usd, UsdPhysics, UsdShade

    physx = w.native.backend_manager.get_physx_instance()
    with physx.query(SimObjectType.PHYSX_MATERIAL).wait() as query:
        assert query.metadata.total_prim_count == (2 if named else 1)
    for i in range(3):
        root = w.native.stage.GetPrimAtPath(f"/World/envs/env_{i}/Entity1")
        coeff = {}
        for shape in Usd.PrimRange(root):
            if shape.HasAPI(UsdPhysics.CollisionAPI):
                mat, _ = UsdShade.MaterialBindingAPI(shape).ComputeBoundMaterial(materialPurpose="physics")
                coeff[shape.GetDisplayName()] = UsdPhysics.MaterialAPI(mat.GetPrim()).GetDynamicFrictionAttr().Get()
        assert coeff == {"left": .5, "right": .75 if named else .5}

    a, b = (w.native_assets[name].root_view for name in ("a", "b"))
    originals = b.get_material_properties().numpy().copy()
    expected = a.get_material_properties().numpy().copy()
    for row in (0, 1):  # the clone source and a clone
        expected[row, 0] = [.25, .25, .125]
        a.set_attribute("rigid_body_shape_friction_and_restitution", wp.array(expected, device="cpu"),
                        indices=wp.array([row], dtype=wp.int32, device="cpu"))
        w.step()
        np.testing.assert_array_equal(a.get_material_properties().numpy(), expected)
        np.testing.assert_array_equal(b.get_material_properties().numpy(), originals)
        if cpu_materials:
            mask = [i == row for i in range(3)]
            BodyProperties(w).set("a", "friction", [[.375]], mask)
            BodyProperties(w).set("a", "restitution", [[.25]], mask)
            expected[row] = [.375, .375, .25]
            w.step()
            np.testing.assert_array_equal(a.get_material_properties().numpy(), expected)
            np.testing.assert_array_equal(b.get_material_properties().numpy(), originals)
