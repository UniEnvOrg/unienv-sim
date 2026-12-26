"""A red cube seen through the two surfaces of a hollow glass wall."""
import subprocess
import sys

import numpy as np
import pytest


@pytest.mark.gpu
@pytest.mark.ovrtx
@pytest.mark.parametrize("glass", ["native", "portable"])
def test_ovrtx_glass_contents(isaac_backend, glass):
    pytest.importorskip("ovrtx")
    # Keep the SDK singleton separate from Lab.
    subprocess.run([sys.executable, __file__, glass], check=True)


def _portable_glass(stage):
    from tempfile import TemporaryDirectory
    from pxr import Sdf, Usd, UsdShade
    from unienv_sim.assets import AssetIR, Box, Link, PBRMaterial, VisualGeom, get_exporter

    tint = PBRMaterial(transmission=1., base_color=(.9, .75, .6, 1.), ior=1.5, roughness=.03)
    pane = VisualGeom("pane", Box((.1, .1, .002)), material=tint)
    ir = AssetIR("pane", "pane", (Link("pane", visuals=(pane,)),))
    with TemporaryDirectory() as tmp:
        source = Usd.Stage.Open(str(get_exporter("usd").export(ir, tmp, role="render").path))
        mat, = [p for p in source.Traverse() if p.IsA(UsdShade.Material)]
        Sdf.CopySpec(source.GetRootLayer(), mat.GetPath(), stage.GetRootLayer(), "/Box/Glass")


def _probe(glass):
    import ovrtx
    from unienv_sim_isaaclab._ovrtx import product_settings

    ovrtx.register_schema_paths()
    from pxr import Gf, Sdf, Usd, UsdGeom, UsdLux, UsdRender, UsdShade

    stage = Usd.Stage.CreateInMemory()
    stage.SetDefaultPrim(UsdGeom.Xform.Define(stage, "/Box").GetPrim())
    UsdGeom.SetStageMetersPerUnit(stage, 1.)
    UsdGeom.SetStageUpAxis(stage, "Z")
    mesh = UsdGeom.Mesh.Define(stage, "/Box/mesh")
    mesh.CreateSubdivisionSchemeAttr("none")
    corners = np.array([[-1, -1, -1], [1, -1, -1], [1, 1, -1], [-1, 1, -1],
                        [-1, -1, 1], [1, -1, 1], [1, 1, 1], [-1, 1, 1]])
    faces = np.array([[0, 3, 2, 1], [4, 5, 6, 7], [0, 1, 5, 4], [1, 2, 6, 5], [2, 3, 7, 6], [3, 0, 4, 7]])
    # Reverse the inner surface. The glass and the contents share one mesh, as in SimReady jars.
    mesh.CreatePointsAttr(np.vstack([corners * size for size in (.06, .058, .04)]).tolist())
    mesh.CreateFaceVertexCountsAttr([4] * 18)
    mesh.CreateFaceVertexIndicesAttr(np.vstack([faces, faces[:, ::-1] + 8, faces + 16]).ravel().tolist())
    binding = UsdShade.MaterialBindingAPI.Apply(mesh.GetPrim())
    for name, indices, color, transmission in [("Glass", range(12), (1., 1., 1.), 1.),
                                               ("Red", range(12, 18), (1., .01, .01), 0.)]:
        material = UsdShade.Material.Define(stage, "/Box/" + name)
        shader = UsdShade.Shader.Define(stage, material.GetPath().AppendChild("Shader"))
        shader.CreateIdAttr("ND_open_pbr_surface_surfaceshader")
        shader.CreateInput("base_color", Sdf.ValueTypeNames.Color3f).Set(color)
        shader.CreateInput("transmission_weight", Sdf.ValueTypeNames.Float).Set(transmission)
        shader.CreateInput("specular_roughness", Sdf.ValueTypeNames.Float).Set(.03 if transmission else .5)
        material.CreateSurfaceOutput("mtlx").ConnectToSource(shader.ConnectableAPI(), "surface")
        subset = binding.CreateMaterialBindSubset(name, list(indices))
        UsdShade.MaterialBindingAPI.Apply(subset.GetPrim()).Bind(material)

    if glass == "portable":
        _portable_glass(stage)

    UsdLux.DomeLight.Define(stage, "/Light").CreateIntensityAttr(800.)
    camera = UsdGeom.Camera.Define(stage, "/Camera")
    camera.AddTranslateOp().Set((0., 0., .35))
    camera.CreateClippingRangeAttr((.01, 10.))
    product, color = "/Render/Product", "/Render/Vars/HdrColor"
    UsdRender.Var.Define(stage, color).CreateSourceNameAttr("HdrColor")
    view = UsdRender.Product.Define(stage, product)
    view.CreateCameraRel().SetTargets([camera.GetPath()])
    view.CreateResolutionAttr(Gf.Vec2i(96, 96))
    view.CreateOrderedVarsRel().SetTargets([color])
    prim = view.GetPrim()
    prim.AddAppliedSchema("OmniRtxSettingsCommonAdvancedAPI_1")
    prim.CreateAttribute("deviceIds", Sdf.ValueTypeNames.UIntArray).Set([0])
    prim.CreateAttribute("omni:rtx:rendermode", Sdf.ValueTypeNames.Token).Set("RealTimePathTracing")
    prim.CreateAttribute("omni:rtx:waitForEvents", Sdf.ValueTypeNames.TokenArray).Set(
        ["AllLoadingFinished", "OnlyOnFirstRequest"])
    for key, (kind, value) in product_settings(0.).items():
        prim.CreateAttribute(key, getattr(Sdf.ValueTypeNames, kind), custom=False).Set(value)

    renderer = ovrtx.Renderer(ovrtx.RendererConfig(active_cuda_gpus="0", log_level="warn"))
    try:
        renderer.open_usd_from_string(stage.GetRootLayer().ExportToString())
        result = renderer.step(render_products={product}, delta_time=.02)
        with result[product].frames[-1].render_vars[color].map(device=ovrtx.Device.CPU) as tensor:
            rgb = np.from_dlpack(tensor)[40:56, 40:56, :3]
            red, green, blue = rgb.mean(axis=(0, 1), dtype=np.float32)
            assert red > max(.05, 2 * green, 2 * blue), (red, green, blue)
    finally:
        renderer.destroy()


if __name__ == "__main__":
    _probe(sys.argv[1])
