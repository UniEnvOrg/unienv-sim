"""Independent textured visual quads on classic GL. No body or collision shape."""
import numpy as np
from unienv_sim.scene.stains import StainGrid, texture

from .model import mj


class GLStain:
    def __init__(self, scene, index, spec, count):
        self.grid = grid = StainGrid(spec)
        self.masks = np.full((count, *spec.shape), 255, dtype=np.uint8)
        self.name = name = f"__unienv_stain_{index}"
        rgba = texture(spec)
        scene.add_texture(name=name, type=mj.mjtTexture.mjTEXTURE_2D, nchannel=4,
                          height=len(rgba), width=rgba.shape[1], data=rgba.ravel())
        material = scene.add_material(name=name, rgba=(1., 1., 1., .99),
                                      specular=.45 * (1 - spec.roughness), shininess=1 - spec.roughness)
        material.textures[mj.mjtTextureRole.mjTEXROLE_RGB] = name
        scene.add_mesh(name=name, inertia=mj.mjtMeshInertia.mjMESH_INERTIA_SHELL,
                       uservert=grid.vertices.ravel(), usertexcoord=grid.uv.ravel(), userface=grid.faces.ravel())
        scene.worldbody.add_geom(name=name, type=mj.mjtGeom.mjGEOM_MESH, meshname=name, material=name,
                                 pos=spec.pose.position, quat=spec.pose.quat, contype=0, conaffinity=0, mass=0.)

    def bind(self, model, table, palettes):
        self.index = idx = model.mesh(self.name).id
        gid = model.geom(self.name).id
        for level, ids in palettes.items():
            ids[gid] = table.geom_id(level, self.grid.spec.name, "surface", "surface")
        # Compilation centres and rotates meshes into inertia coordinates.
        start = model.mesh_vertadr[idx]
        self.vertices = model.mesh_vert[start:start + model.mesh_vertnum[idx]]
        self.rest = self.vertices.copy()

    def draw(self, renderer, model, row):
        # One uploaded display list per GL context, not per lane. Switching
        # between unequal rows also requires an upload on subsequent frames.
        mask = self.masks[row]
        if not np.array_equal(renderer.stain_masks.get(self.index), mask):
            self.vertices[:] = self.rest
            self.grid.collapse(self.vertices, mask)
            mj.mjr_uploadMesh(model, renderer.context, self.index)
            renderer.stain_masks[self.index] = mask.copy()
