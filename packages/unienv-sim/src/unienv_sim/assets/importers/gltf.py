"""Import a default glTF scene as a single, file-backed rigid asset."""

from json import JSONDecodeError
from pathlib import Path
import os
from urllib.parse import unquote, urlsplit

from ..convert import AssetError, native_exception
from ..ir import AssetIR, CollisionGeom, Link, Mesh, PBRMaterial, VisualGeom
from ._common import Findings, Location


class GLTFImporter:
    formats = ("gltf", "glb")
    version = "2"

    def load(self, path: Path):
        f = Findings(path)
        try:
            from pygltflib import GLTF2
        except ImportError as exc:
            f.add("error", "GLTF_DEPENDENCY_UNAVAILABLE", str(exc), None, "Install unienv-sim[mesh].")
            f.check()
        try:
            gltf = GLTF2().load(str(f.path))
            return _read(f, gltf, self.version)
        except AssetError:
            raise
        except Exception as exc:
            loc = Location("glTF", exc.lineno, column=exc.colno) if isinstance(exc, JSONDecodeError) else Location("glTF")
            f.add("error", "GLTF_READ_ERROR", "could not read glTF document", loc,
                  "Supply a valid glTF 2.0 document and its dependencies.", native=native_exception("pygltflib", exc))
            f.check()


def _read(f, gltf, version):
    if not gltf.asset or not (gltf.asset.version or "").startswith("2."):
        raise ValueError("expected glTF version 2.x")
    # Validate local dependencies independently of whether the importer needs to decode pixel/vertex data.
    def uri_path(uri, loc, code):
        if not uri or uri.startswith("data:"):
            return None
        parts = urlsplit(uri)
        path = f.path.parent / unquote(parts.path)
        if parts.scheme or parts.netloc or not path.is_file():
            f.add("error", code, f"unavailable local glTF dependency {uri!r}", loc,
                  "Supply this dependency beside the glTF document or embed it in GLB.")
            return None
        return os.path.relpath(path, f.path.parent)

    for i, buf in enumerate(gltf.buffers):
        uri_path(buf.uri, Location(f"glTF/buffers[{i}]"), "GLTF_BUFFER_NOT_FOUND")
    images = [uri_path(img.uri, Location(f"glTF/images[{i}]"), "TEXTURE_NOT_FOUND")
              for i, img in enumerate(gltf.images)]
    if not gltf.scenes:
        raise ValueError("no scene in glTF document")
    scene_index = gltf.scene if gltf.scene is not None else 0
    scene = gltf.scenes[scene_index]
    scene_loc = Location(f"glTF/{_indexed('scenes', scene_index, scene.name)}")
    if gltf.scene not in (None, 0) or len(gltf.scenes) > 1:
        f.loss("UNSUPPORTED_ELEMENT", "gltf_scenes", "only the selected glTF scene is imported", Location("glTF/scenes"),
               "Export one scene per glTF asset for portable import.")
    active, todo, primitives, mesh_locs = set(), list(scene.nodes or []), [], []
    while todo:
        i = todo.pop()
        if i in active:
            continue
        active.add(i)
        node = gltf.nodes[i]
        todo.extend(node.children or [])
        if node.mesh is not None:
            mesh = gltf.meshes[node.mesh]
            loc = Location(f"glTF/{_indexed('nodes', i, node.name)}/{_indexed('meshes', node.mesh, mesh.name)}")
            for p, primitive in enumerate(mesh.primitives):
                if primitive.mode in (None, 4, 5, 6) and primitive.attributes.POSITION is not None:
                    primitives.append(primitive)
                    mesh_locs.append(Location(f"{loc.element}/primitives[{p}]"))
                else:
                    f.loss("UNSUPPORTED_ELEMENT", "gltf_primitive", "points and line primitives are not rigid triangle geometry",
                           loc, "Export triangle geometry or use the original glTF renderer.")
            if node.skin is not None or getattr(node, "weights", None) or getattr(gltf.meshes[node.mesh], "weights", None):
                f.loss("UNSUPPORTED_ELEMENT", "gltf_skin_morph", "skin and morph deformation treated as a static reference mesh",
                       loc, "Bake the posed mesh to a rigid glTF asset.")
    if gltf.animations:
        f.loss("UNSUPPORTED_ELEMENT", "gltf_animations", "animation is not represented in a rigid object",
               Location("glTF/animations"), "Bake a single reference pose before import.")
    if not primitives:
        f.add("error", "GLTF_NO_TRIANGLES", "selected scene has no triangle geometry", Location("glTF/scenes"),
              "Provide a scene with triangle mesh primitives.")
    if gltf.extensionsRequired:
        f.loss("UNSUPPORTED_ELEMENT", "gltf_extensions", f"required extensions remain in the source: {', '.join(gltf.extensionsRequired)}",
               Location("glTF/extensionsRequired"), "Use a backend that supports these glTF extensions.")
    f.check()
    ids = {p.material for p in primitives}
    material_index = next(iter(ids)) if len(ids) == 1 else None
    material_source = (f.source(Location(f"glTF/{_indexed('materials', material_index, gltf.materials[material_index].name)}"))
                       if material_index is not None else None)
    material = _material(gltf, primitives, images, source=material_source)
    # A combined rigid mesh corresponds to the scene; single-primitive files
    # can point to the precise authored node and mesh indices.
    mesh_source = f.source(mesh_locs[0] if len(mesh_locs) == 1 else scene_loc)
    # A Mesh referring to a glTF file is in the canonical Z-up convention; the mesh
    # reader applies glTF's Y-up conversion and node transforms, not the link pose.
    # Keep source material bindings when there are several materials or embedded maps.
    shape = Mesh(f.path.name)
    f.add("info", "GLTF_RIGID_MESH", "using the selected scene as one rigid mesh; convex decomposition requested for collision",
          Location("glTF/scenes"), "Supply a separate authored collision model if a different approximation is needed.")
    name = scene.name or f.path.stem
    link = Link(name, visuals=(VisualGeom("visual", shape, material=material, source=mesh_source),),
                collisions=(CollisionGeom("collision", shape, mesh_approximation="convex_decomposition", source=mesh_source),),
                source=f.source(scene_loc))
    return f.result(AssetIR(name, name, (link,), provenance=f.provenance(f.path.suffix.lower()[1:], "gltf", version)))


def _indexed(kind, index, name):
    return f"{kind}[{index}]" + (f"[@name={name!r}]" if name else "")


def _material(gltf, primitives, images, *, source=None):
    ids = {p.material for p in primitives}
    if len(ids) != 1 or None in ids or any(p.attributes.COLOR_0 is not None for p in primitives):
        return None
    index, = ids
    mat = gltf.materials[index]
    if mat.extensions or mat.doubleSided:
        return None
    pbr = mat.pbrMetallicRoughness
    specs = [pbr.baseColorTexture if pbr else None, pbr.metallicRoughnessTexture if pbr else None,
             mat.normalTexture, mat.occlusionTexture, mat.emissiveTexture]
    textures = []
    for spec in specs:
        if spec is None:
            textures.append(None)
            continue
        tex = gltf.textures[spec.index]
        if (tex.source is None or images[tex.source] is None or spec.extensions or spec.texCoord not in (0, None)
            or getattr(spec, "scale", 1.) not in (None, 1.) or getattr(spec, "strength", 1.) not in (None, 1.)):
            return None  # Use the file's native PBR rather than dropping unsupported properties.
        textures.append(images[tex.source])
    factor = lambda value: 1. if value is None else float(value)
    return PBRMaterial(mat.name or "", tuple(pbr.baseColorFactor or (1.,)*4) if pbr else (1.,)*4, textures[0],
                       factor(pbr.metallicFactor if pbr else None), factor(pbr.roughnessFactor if pbr else None),
                       *textures[1:4], tuple(mat.emissiveFactor or (0.,)*3), textures[4],
                       (mat.alphaMode or "OPAQUE").lower(), .5 if mat.alphaCutoff is None else float(mat.alphaCutoff), source=source)
