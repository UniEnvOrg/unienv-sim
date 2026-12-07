"""Recover material channels lost by Genesis's URDF mesh path."""
from collections import defaultdict
from copy import copy
from pathlib import Path

import numpy as np


def material_groups(path, surface):
    import pygltflib
    from genesis.utils import gltf

    model = pygltflib.GLTF2().load(path)
    model.path = path
    prims = [part for node in model.scenes[model.scene or 0].nodes for part in gltf.parse_glb_tree(model, node)]
    groups = [(material, [p for p in model.meshes[mid].primitives if p.material == material])
              for mid, _ in prims for material in dict.fromkeys(p.material for p in model.meshes[mid].primitives)]
    decoded = gltf.parse_mesh_glb(path, group_by_material=False, scale=None, is_mesh_zup=True,
                                  surface=surface)
    if len(decoded) != len(groups):
        raise ValueError(f"Cannot match Genesis's GLB material groups for {path}")
    images = {}
    result = []
    for (index, parts), mesh in zip(groups, decoded, strict=True):
        if index is None:
            result.append((mesh, None, None))
            continue
        material = model.materials[index]
        pbr = material.pbrMetallicRoughness or pygltflib.PbrMetallicRoughness()
        tm = _pbr_material(model, material, pbr, images)
        uv = mesh.uvs
        if uv is None:
            uv = _recover_uvs(path, model, parts, material, pbr)
        result.append((mesh, tm, uv))
    return result


def _pbr_material(model, material, pbr, images):
    from PIL import Image
    import trimesh
    from genesis.utils import gltf

    def image(info):
        if info is None:
            return None
        a = gltf.get_glb_image(model, model.textures[info.index].source, images)
        return None if a is None else Image.fromarray(a)

    return trimesh.visual.material.PBRMaterial(
        baseColorFactor=pbr.baseColorFactor, baseColorTexture=image(pbr.baseColorTexture),
        metallicFactor=pbr.metallicFactor, roughnessFactor=pbr.roughnessFactor,
        metallicRoughnessTexture=image(pbr.metallicRoughnessTexture), normalTexture=image(material.normalTexture),
        occlusionTexture=image(material.occlusionTexture), emissiveTexture=image(material.emissiveTexture),
        emissiveFactor=material.emissiveFactor, alphaMode=material.alphaMode, alphaCutoff=material.alphaCutoff,
        doubleSided=material.doubleSided,
    )


def _recover_uvs(path, model, parts, material, pbr):
    import genesis as gs
    from genesis.utils import gltf

    # Genesis drops UVs if its own surface does not sample a map.
    # Pyrender also uses AO and spatially constant maps, so recover
    # the coordinates from the same GLB primitive group.
    refs = (pbr.baseColorTexture, pbr.metallicRoughnessTexture, material.normalTexture,
            material.occlusionTexture, material.emissiveTexture)
    used = {ref.texCoord or 0 for ref in refs if ref is not None}
    if used:
        if len(used) != 1:
            raise ValueError(f"Genesis visual needs one shared UV set for all material channels: {path}")
        key = f"TEXCOORD_{next(iter(used))}"
        chunks = []
        for part in parts:
            if compressed := part.extensions.get("KHR_draco_mesh_compression"):
                from DracoPy import decode

                view = model.bufferViews[compressed["bufferView"]]
                buf = gltf.get_glb_bufferview_data(model, view)
                tex = decode(buf[view.byteOffset:view.byteOffset + view.byteLength]).tex_coord
            else:
                idx = getattr(part.attributes, key, None)
                tex = gltf.get_glb_data_from_accessor(model, idx) if idx is not None else None
            if tex is None:
                raise ValueError(f"Genesis textured visual has no {key}: {path}")
            chunks.append(tex)
        return np.concatenate(chunks).astype(gs.np_float, copy=False)


def restore_glb_materials(description):
    """Genesis's URDF path rewraps native GLBs as generic trimeshes.

    Restore the decoded material and UVs per native primitive. This leaves the
    parser's mesh scale, link frame and collision geometry unchanged.
    """
    import trimesh

    parsed = {}
    for link in description.links:
        position = defaultdict(int)
        for visual in link.vgeoms:
            mesh = visual.vmesh
            path = mesh.metadata.get("mesh_path", "")
            if Path(path).suffix.lower() not in {".glb", ".gltf"}:
                continue
            if path not in parsed:
                parsed[path] = material_groups(path, description.surface)
            choices = parsed[path]
            source, material, uv = choices[position[path] % len(choices)]
            position[path] += 1
            if material is None:
                continue
            # Native textured renderers consume the surface; the GL rasterizer
            # consumes the embedded trimesh material, including its ORM maps.
            mesh._surface = source.surface
            if uv is not None:
                if len(uv) != len(mesh.verts):
                    raise ValueError(f"Cannot match Genesis GLB texture coordinates to parsed vertices: {path}")
                mesh._uvs = uv.copy()
                uv = uv.copy()
                uv[:, 1] = 1.0 - uv[:, 1]
            mesh.trimesh.visual = trimesh.visual.TextureVisuals(uv=uv, material=copy(material))
