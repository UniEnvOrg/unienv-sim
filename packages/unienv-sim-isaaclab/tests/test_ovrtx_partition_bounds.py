"""Independent SDK canary for docs/backends/isaac-lab.md#ovrtx-051-partition-bounds."""
from importlib.metadata import version
import subprocess
import sys

import numpy as np
import pytest


@pytest.mark.ovrtx
@pytest.mark.gpu
def test_ovrtx_051_partition_bounds(isaac_backend, tmp_path):
    pytest.importorskip("ovrtx")
    if not version("ovrtx").startswith("0.5.1."):
        pytest.skip("OVRTX 0.5.1 SDK behaviour probe")
    # Do not share the SDK singleton with Lab's renderer.
    subprocess.run([sys.executable, __file__, str(tmp_path / "tiles.usda")], check=True)


def _probe(path):
    import ovrtx

    ovrtx.register_schema_paths()
    from pxr import Gf, Sdf, Usd, UsdGeom, UsdRender, Vt

    stage = Usd.Stage.CreateInMemory()
    UsdGeom.SetStageMetersPerUnit(stage, 1.)
    types = Sdf.ValueTypeNames
    cameras, meshes = [], []
    square = np.array([[-.2, -.2, 0], [.2, -.2, 0], [.2, .2, 0], [-.2, .2, 0]], dtype=np.float32)
    for i in range(2):
        camera = UsdGeom.Camera.Define(stage, f"/camera{i}")
        cameras.append(camera.GetPath())
        camera.AddTranslateOp().Set((4. * i, 0., 1.))
        camera.CreateFocalLengthAttr(16.)
        camera.CreateHorizontalApertureAttr(16.)
        camera.CreateVerticalApertureAttr(16.)
        camera.CreateClippingRangeAttr(Gf.Vec2f(.01, 20))
        camera.GetPrim().CreateAttribute("omni:scenePartition", types.Token).Set(f"env_{i}")
        mesh = UsdGeom.Mesh.Define(stage, f"/square{i}")
        meshes.append(str(mesh.GetPath()))
        mesh.CreatePointsAttr(Vt.Vec3fArray.FromNumpy(square + np.float32([4 * i, 0, 0])))
        mesh.CreateFaceVertexIndicesAttr([0, 1, 2, 0, 2, 3])
        mesh.CreateFaceVertexCountsAttr([3, 3])
        mesh.CreateSubdivisionSchemeAttr("none")
        UsdGeom.PrimvarsAPI(mesh).CreatePrimvar("omni:scenePartition", types.Token, "constant").Set(f"env_{i}")

    product = UsdRender.Product.Define(stage, "/Render/P")
    product.CreateCameraRel().SetTargets(cameras)
    product.CreateResolutionAttr(Gf.Vec2i(512, 256))
    depth = "/Render/DistanceToImagePlaneSD"
    UsdRender.Var.Define(stage, depth).CreateSourceNameAttr("DistanceToImagePlaneSD")
    product.CreateOrderedVarsRel().SetTargets([depth])
    prim = product.GetPrim()
    prim.CreateAttribute("deviceIds", types.UIntArray).Set([0])
    prim.CreateAttribute("omni:rtx:viewTile:resolution", types.Int2).Set(Gf.Vec2i(256, 256))
    prim.CreateAttribute("omni:rtx:viewTile:limit", types.UInt).Set(2)
    stage.GetRootLayer().Export(path)

    renderer = ovrtx.Renderer(ovrtx.RendererConfig(active_cuda_gpus="0", log_level="warn"))
    try:
        renderer.open_usd(path)
        # Move the squares in opposite directions by updating only points. Each view should
        # cover 103 columns; the second square clips at its previous left edge.
        widths = []
        for x in (0., -.15, .15):
            points = [square + np.float32([dx, 0, 0]) for dx in (x, 4 - x)]
            renderer.write_array_attribute(meshes, "points", points, prim_mode=ovrtx.PrimMode.MUST_EXIST)
            result = renderer.step(render_products={"/Render/P"}, delta_time=.02)
            frame = result["/Render/P"].frames[-1]
            with frame.render_vars[depth].map(device=ovrtx.Device.CPU) as tensor:
                z = np.from_dlpack(tensor).reshape(256, 2, 256)[128]
                widths.append(np.count_nonzero((z > .5) & (z < 2), axis=1))
        np.testing.assert_allclose(widths[1], [103, 103], atol=1)
        np.testing.assert_allclose(widths[2], [141, 26], atol=1,
                                   err_msg="SDK clipping changed; reassess the split cloth moving origin")
    finally:
        renderer.destroy()


if __name__ == "__main__":
    _probe(sys.argv[1])
