"""Independent world-space meshes with synchronous, per-lane OVRTX point edits."""
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from unienv_sim.scene.stains import StainGrid, texture
from unienv_sim.state.kinematics import rotate
from unienv_sim.world.light_texture import linear_to_srgb


def _surface(stage, path, png, roughness):
    from pxr import Sdf, UsdShade

    types = Sdf.ValueTypeNames
    surface = UsdShade.Material.Define(stage, path)
    shader = UsdShade.Shader.Define(stage, path + "/Preview")
    shader.CreateIdAttr("UsdPreviewSurface")
    surface.CreateSurfaceOutput().ConnectToSource(shader.ConnectableAPI(), "surface")
    shader.CreateInput("roughness", types.Float).Set(roughness)
    uv = UsdShade.Shader.Define(stage, path + "/UV")
    uv.CreateIdAttr("UsdPrimvarReader_float2")
    uv.CreateInput("varname", types.Token).Set("st")
    tex = UsdShade.Shader.Define(stage, path + "/RGBA")
    tex.CreateIdAttr("UsdUVTexture")
    tex.CreateInput("file", types.Asset).Set(Sdf.AssetPath(str(png)))
    tex.CreateInput("st", types.Float2).ConnectToSource(uv.ConnectableAPI(), "result")
    tex.CreateInput("sourceColorSpace", types.Token).Set("sRGB")
    tex.CreateOutput("rgb", types.Float3)
    tex.CreateOutput("a", types.Float)
    shader.CreateInput("diffuseColor", types.Color3f).ConnectToSource(tex.ConnectableAPI(), "rgb")
    shader.CreateInput("opacity", types.Float).ConnectToSource(tex.ConnectableAPI(), "a")
    return surface


class StainMirror:
    def __init__(self, world, spec, positions):
        from PIL import Image
        from pxr import Sdf, UsdGeom, UsdShade, Vt

        self.grid = grid = StainGrid(spec)
        self.paths, self.bindings = [], []
        self.masks = np.full((world.batch_size, *spec.shape), 255, dtype=np.uint8)
        self.directory = TemporaryDirectory(prefix="unienv-stain-")
        png = Path(self.directory.name) / "rgba.png"
        rgba = texture(spec)[::-1].copy()
        rgba[..., :3] = np.rint(255 * linear_to_srgb(rgba[..., :3] / 255.))
        Image.fromarray(rgba).save(png)
        stage = world.native.stage
        root = f"/World/unienv_stains/stain_{spec.name.encode().hex()}"
        material = _surface(stage, root + "/Material", png, spec.roughness)
        points = rotate(np.asarray(spec.pose.quat), grid.vertices, np) + spec.pose.position
        self.rest = (points + positions[:, None, :]).astype(np.float32)
        for row, vertices in enumerate(self.rest):
            path = f"{root}/env_{row}/surface"
            self.paths.append(path)
            mesh = UsdGeom.Mesh.Define(stage, path)
            mesh.CreatePointsAttr(Vt.Vec3fArray.FromNumpy(vertices))
            mesh.CreateFaceVertexCountsAttr([3] * len(grid.faces))
            mesh.CreateFaceVertexIndicesAttr(grid.faces.ravel().tolist())
            mesh.CreateSubdivisionSchemeAttr(UsdGeom.Tokens.none)
            mesh.CreateNormalsAttr([(0., 0., 1.)])
            mesh.SetNormalsInterpolation(UsdGeom.Tokens.constant)
            uv = UsdGeom.PrimvarsAPI(mesh).CreatePrimvar("st", Sdf.ValueTypeNames.TexCoord2fArray, UsdGeom.Tokens.vertex)
            uv.Set(Vt.Vec2fArray.FromNumpy(grid.uv))
            UsdShade.MaterialBindingAPI.Apply(mesh.GetPrim()).Bind(material)
            world._cameras.label_visual(spec.name, mesh.GetPrim(), "surface", "surface")

    def bind(self, renderer):
        from ovrtx import BindingFlag, PrimMode, Semantic

        if len(self.paths) > 1:
            renderer.write_attribute(self.paths, "primvars:omni:scenePartition",
                                     [f"env_{j}" for j in range(len(self.paths))], semantic=Semantic.TOKEN_STRING)
        for path in self.paths:
            self.bindings.append(renderer.bind_array_attribute(
                prim_paths=[path], attribute_name="points", dtype=np.float32, shape=(3,),
                prim_mode=PrimMode.MUST_EXIST, flags=BindingFlag.OPTIMIZE))

    def write(self, sample):
        changed = False
        for row, mask in zip(sample.env_ids, sample.values[self.grid.spec.name]["mask"]):
            if np.array_equal(mask, self.masks[row]):
                continue
            points = self.rest[row].copy()
            self.grid.collapse(points, mask)
            self.bindings[row].write([points])
            self.masks[row] = mask
            changed = True
        return changed

    def close(self):
        for binding in self.bindings:
            binding.unbind()
        self.bindings.clear()
        self.directory.cleanup()
