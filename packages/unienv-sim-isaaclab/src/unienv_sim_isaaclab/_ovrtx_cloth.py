"""Split OVRTX cloth: independent USD surfaces, no simulation or cloned geometry."""
from importlib.metadata import version

import numpy as np
import torch

from unienv_sim.state import fields as f


def _moving_origin(batch_size):
    # Split cloth can move past stale partition bounds in OVRTX 0.5.x. See
    # docs/backends/isaac-lab.md#ovrtx-051-partition-bounds.
    return batch_size > 1 and version("ovrtx").startswith("0.5.")


def clone_anchor(world):
    """Give Lab's FrameView native clone transforms in cloth-only mirrors."""
    from isaaclab.assets import RigidObjectCfg
    from pxr import UsdGeom, UsdPhysics

    from ._usd import set_pose
    from ._visual_mirror import ENV0, REGEX

    suffix = "/_unienv_clone_anchor"
    prim = UsdGeom.Xform.Define(world.native.stage, ENV0 + suffix).GetPrim()
    set_pose(prim, (0., 0., 0., 1., 0., 0., 0.))
    # FrameView clone metadata only: no asset handle, state access or physics steps in replay.
    UsdPhysics.RigidBodyAPI.Apply(prim).CreateKinematicEnabledAttr(True)
    mass = UsdPhysics.MassAPI.Apply(prim)
    mass.CreateMassAttr(1.)
    mass.CreateDiagonalInertiaAttr((.01, .01, .01))
    return RigidObjectCfg(prim_path=REGEX + suffix, spawn=None)


def _vertex_normals(points, triangles):
    a, b, c = (points[:, column] for column in triangles)
    weighted = torch.linalg.cross(b - a, c - a)
    normals = torch.zeros_like(points)
    for column in triangles:
        normals.index_add_(1, column, weighted)
    return torch.nn.functional.normalize(normals, dim=-1)


def _cloth_surface(stage, path, mat):
    from pathlib import Path
    from unienv_sim.assets.exporters.usd import preview_surface

    # The live stage is anonymous: use absolute files rather than USD bundle-relative assets.
    maps = {"baseColorTexture": mat.base_color_texture, "metallicRoughnessTexture": mat.metallic_roughness_texture,
            "normalTexture": mat.normal_texture, "occlusionTexture": mat.occlusion_texture,
            "emissiveTexture": mat.emissive_texture}
    textures = {k: str(Path(ref).resolve(strict=True)) for k, ref in maps.items() if ref}
    preview_surface(stage, path, rgba=mat.base_color, metal=mat.metallic, rough=mat.roughness,
                    emissive=mat.emissive, textures=textures)


class ClothMirror:
    def __init__(self, world, spec, rest):
        from isaaclab.sim.spawners.materials import PreviewSurfaceCfg
        from isaaclab.sim.utils import bind_visual_material
        from pxr import Sdf, UsdGeom, Vt

        from unienv_sim.assets import initial_deformable_state

        from ._ovrtx import partition_mesh

        self.name = spec.name
        self.paths = []
        self.bindings = {}
        self.triangles = world._array(rest.faces.T.copy(), torch.long)
        poses = world._build_sample.values[spec.name]["pose"]
        initial = initial_deformable_state(spec, rest, poses)[f.VERTEX_POS]
        self.points = np.zeros((world.batch_size, len(rest.vertices), 3), dtype=np.float32)
        self.normals = np.zeros_like(self.points)
        stage = world.native.stage
        self.material_decisions = ()
        if spec.visual_material is None:
            visual = PreviewSurfaceCfg(diffuse_color=spec.color[:3], opacity=spec.color[3])
        else:
            from unienv_sim.assets.deformables import cloth_uv
            from unienv_sim.assets.materials import MaterialResolver
            from .spec import RTX_CHANNELS

            consumer = world.backend_name + ".ovrtx"
            # As with authored rigid USD, preserve the packed G/B channels and R occlusion.
            resolver = MaterialResolver(consumer, (consumer,), RTX_CHANNELS | {"metallic_roughness_texture", "occlusion_texture"})
            subject = f"deformable/{spec.name}"
            visual = resolver(spec.visual_material, subject)
            self.material_decisions = resolver.selections[subject][0].fallbacks
            uv = Vt.Vec2fArray.FromNumpy(cloth_uv(spec, rest))
        # Lab's cloned meshes can share a culling bound across differently
        # deformed tiles. Author each world independently, in world space.
        for row in range(world.batch_size):
            root = f"/World/unienv_cloth/env_{row}/cloth_{spec.name.encode().hex()}"
            material = root + "/visualMaterial"
            if spec.visual_material is None:
                visual.func(material, visual)
            else:
                _cloth_surface(stage, material, visual)
            for side, faces in (("front", rest.faces), ("back", rest.faces[:, ::-1])):
                path = root + "/" + side
                self.paths.append(path)
                mesh = UsdGeom.Mesh.Define(stage, path)
                if world.batch_size > 1:
                    partition_mesh(mesh, row)
                mesh.CreatePointsAttr(Vt.Vec3fArray.FromNumpy(initial[row].astype(np.float32)))
                mesh.CreateFaceVertexCountsAttr([3] * len(faces))
                mesh.CreateFaceVertexIndicesAttr(faces.ravel().tolist())
                mesh.CreateSubdivisionSchemeAttr(UsdGeom.Tokens.none)
                mesh.CreateDoubleSidedAttr(False)
                mesh.CreateNormalsAttr(Vt.Vec3fArray.FromNumpy(self.normals[row]))
                mesh.SetNormalsInterpolation(UsdGeom.Tokens.vertex)
                if spec.visual_material is not None:
                    UsdGeom.PrimvarsAPI(mesh).CreatePrimvar("st", Sdf.ValueTypeNames.TexCoord2fArray,
                                                          UsdGeom.Tokens.vertex).Set(uv)
                bind_visual_material(path, material, stage=stage)
                world._cameras.label_visual(spec.name, mesh.GetPrim(), "surface", "surface")

    def bind(self, renderer):
        from ovrtx import BindingFlag, PrimMode

        self._origin_renderer = renderer if _moving_origin(len(self.points)) else None
        for field in ("points", "normals"):
            self.bindings[field] = renderer.bind_array_attribute(
                prim_paths=self.paths, attribute_name=field, dtype=np.float32, shape=(3,),
                prim_mode=PrimMode.MUST_EXIST, flags=BindingFlag.OPTIMIZE)

    def write(self, world, state, rows):
        if f.VERTEX_POS not in state.get(self.name, {}):
            raise ValueError(f"OVRTX cloth {self.name!r} requires recorded {f.VERTEX_POS} at every frame")
        points = world._array(state[self.name][f.VERTEX_POS])
        if points.shape != (len(rows), *self.points.shape[1:]):
            raise ValueError(f"OVRTX cloth {self.name!r} requires {self.points.shape[1]} canonical vertices per row")
        normals = _vertex_normals(points, self.triangles)
        # The binding covers the full tile batch, even for masked draws. Keep
        # unselected rows intact. Async CUDA writes leave stale bounds/normals
        # on OVRTX 0.5.1, so use its synchronous host array API for both.
        ids = rows.tolist()
        self.points[ids] = (points + world._origins[rows, None, :]).detach().cpu().numpy()
        self.normals[ids] = normals.detach().cpu().numpy()
        vertices = self.points
        if self._origin_renderer is not None:
            from ovrtx import PrimMode, Semantic

            # 0.5.x can clip against stale partition minima after point updates.
            # Keep the cache in world space (including unselected rows), but
            # move each mesh's local minimum to zero and translate both faces.
            lower = vertices.min(axis=1)
            vertices = vertices - lower[:, None, :]
            transforms = np.tile(np.eye(4), (len(vertices), 1, 1))
            transforms[:, 3, :3] = lower
            self._origin_renderer.write_attribute(
                self.paths, "omni:xform", transforms.repeat(2, axis=0),
                semantic=Semantic.XFORM_MAT4x4, prim_mode=PrimMode.MUST_EXIST)
        self.bindings["points"].write([p for p in vertices for _ in range(2)])
        self.bindings["normals"].write([n for front in self.normals for n in (front, -front)])

    def close(self):
        for binding in self.bindings.values():
            binding.unbind()
        self.bindings.clear()
        self._origin_renderer = None
