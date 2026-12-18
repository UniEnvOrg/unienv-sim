"""Split OVRTX cloth: independent USD surfaces, no simulation or cloned geometry."""
import numpy as np
import torch

from unienv_sim.state import fields as f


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


class ClothMirror:
    def __init__(self, world, spec, rest):
        from isaaclab.sim.spawners.materials import PreviewSurfaceCfg
        from isaaclab.sim.utils import bind_visual_material
        from pxr import UsdGeom, Vt

        from unienv_sim.assets import initial_deformable_state

        self.name = spec.name
        self.paths = []
        self.bindings = {}
        self.triangles = world._array(rest.faces.T.copy(), torch.long)
        poses = world._build_sample.values[spec.name]["pose"]
        initial = initial_deformable_state(spec, rest, poses)[f.VERTEX_POS]
        self.points = np.zeros((world.batch_size, len(rest.vertices), 3), dtype=np.float32)
        self.normals = np.zeros_like(self.points)
        stage = world.native.stage
        visual = PreviewSurfaceCfg(diffuse_color=spec.color[:3], opacity=spec.color[3])
        # Lab's cloned meshes can share a culling bound across differently
        # deformed tiles. Author each world independently, in world space.
        for row in range(world.batch_size):
            root = f"/World/unienv_cloth/env_{row}/cloth_{spec.name.encode().hex()}"
            material = root + "/visualMaterial"
            visual.func(material, visual)
            for side, faces in (("front", rest.faces), ("back", rest.faces[:, ::-1])):
                path = root + "/" + side
                self.paths.append(path)
                mesh = UsdGeom.Mesh.Define(stage, path)
                mesh.CreatePointsAttr(Vt.Vec3fArray.FromNumpy(initial[row].astype(np.float32)))
                mesh.CreateFaceVertexCountsAttr([3] * len(faces))
                mesh.CreateFaceVertexIndicesAttr(faces.ravel().tolist())
                mesh.CreateSubdivisionSchemeAttr(UsdGeom.Tokens.none)
                mesh.CreateDoubleSidedAttr(False)
                mesh.CreateNormalsAttr(Vt.Vec3fArray.FromNumpy(self.normals[row]))
                mesh.SetNormalsInterpolation(UsdGeom.Tokens.vertex)
                bind_visual_material(path, material, stage=stage)
                world._cameras.label_visual(spec.name, mesh.GetPrim(), "surface", "surface")

    def bind(self, renderer):
        from ovrtx import BindingFlag, PrimMode, Semantic

        if len(self.paths) > 2:
            # Match Lab's per-camera partitions without cloning the mesh.
            partitions = [f"env_{j // 2}" for j in range(len(self.paths))]
            renderer.write_attribute(self.paths, "primvars:omni:scenePartition", partitions,
                                     semantic=Semantic.TOKEN_STRING)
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
        self.bindings["points"].write([p for p in self.points for _ in range(2)])
        self.bindings["normals"].write([n for front in self.normals for n in (front, -front)])

    def close(self):
        for binding in self.bindings.values():
            binding.unbind()
        self.bindings.clear()
