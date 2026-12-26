"""Mesh conversion in IR coordinates (glTF files are Y-up, IR is Z-up)."""
from __future__ import annotations

from collections import OrderedDict
import math

import numpy as np

from ...scene.spec import Pose
from .._kinematics import inverse, matrix
from ..convert import native_exception
from .._resources import gltf_header, resolve
from .._texture_sampling import baked_samples
from ..ir import Box, Capsule, Cylinder, Mesh, Plane, Sphere, TriangleMesh

Y_TO_Z = matrix(Pose(quat=(math.sqrt(.5), math.sqrt(.5), 0, 0)))


class MeshMemo:
    """Per-export LRU bounded by decoded geometry/texture size, not by path count."""

    def __init__(self, max_bytes=64 << 20):
        self._cache = OrderedDict()
        self._bytes = 0
        self._max_bytes = max_bytes

    def get(self, key):
        if key not in self._cache:
            return None
        self._cache.move_to_end(key)
        return self._cache[key][0]

    def put(self, key, meshes):
        size = sum(_mesh_bytes(mesh) for mesh in meshes)
        if size > self._max_bytes:
            return False
        old = self._cache.pop(key, None)
        if old is not None:
            self._bytes -= old[1]
        while self._bytes + size > self._max_bytes:
            _, (_, count) = self._cache.popitem(last=False)
            self._bytes -= count
        self._cache[key] = meshes, size
        self._bytes += size
        return True

    def clear(self):
        self._cache.clear()
        self._bytes = 0


def _mesh_bytes(mesh):
    from trimesh.visual import TextureVisuals

    # Overestimate the derived normals and any cached texture colour data.
    size = 4096 + 2 * (mesh.vertices.nbytes + mesh.faces.nbytes)
    visual = mesh.visual
    if isinstance(visual, TextureVisuals):
        size += sum(a.nbytes for a in (visual.uv, visual.face_materials) if a is not None)
        mat = visual.material
        for key in ("image", "baseColorTexture", "metallicRoughnessTexture", "normalTexture", "occlusionTexture", "emissiveTexture"):
            image = getattr(mat, key, None)
            if image is not None:
                size += image.width * image.height * max(4, len(image.getbands()))
    return size


def _gltf_wraps(source, scene):
    """Recover per-texture samplers discarded by trimesh, before instancing.

    Use primitive order, not material names (optional and not unique). With
    merge_primitives=False trimesh creates one geometry per triangle primitive.
    """
    import trimesh as t

    header = gltf_header(source)
    samplers = header.get("samplers", [])
    if not any(s.get(axis, 10497) != 10497 for s in samplers for axis in ("wrapS", "wrapT")):
        return
    modes = {10497: "repeat", 33071: "clamp", 33648: "mirror"}
    primitives = [p for m in header.get("meshes", []) for p in m["primitives"] if p.get("mode", 4) in (4, 5)]
    meshes = [m for m in scene.geometry.values() if isinstance(m, t.Trimesh)]
    for mesh, prim in zip(meshes, primitives, strict=True):
        if "material" not in prim:
            continue
        mat = header["materials"][prim["material"]]
        fields = {**mat, **mat.get("pbrMetallicRoughness", {})}
        wraps = {}
        for name in ("baseColorTexture", "metallicRoughnessTexture", "normalTexture", "occlusionTexture", "emissiveTexture"):
            if name in fields:
                texture = header["textures"][fields[name]["index"]]
                if "sampler" in texture:
                    sampler = samplers[texture["sampler"]]
                    wraps[name] = tuple(modes[sampler.get(axis, 10497)] for axis in ("wrapS", "wrapT"))
        mesh.metadata["gltf_wraps"] = wraps


def geometry(out, shape):
    """List of trimesh primitives in the geom frame, retaining per-primitive materials."""
    import trimesh as t

    if isinstance(shape, Mesh):
        source = resolve(out.ir, shape.path)
        reference = getattr(shape, "reference", Pose())
        key = ("mesh", source, tuple(shape.scale), reference)
        memo = getattr(out, "meshes", None)
        if memo is None:
            memo = out.meshes = MeshMemo()
        meshes = memo.get(key)
        hit = meshes is not None
        if not hit:
            try:
                scene = _load_msh(t, source) if source.suffix.lower() == ".msh" else t.load_scene(source, process=False)
                transform = np.diag((*shape.scale, 1)) @ matrix(inverse(reference))
                if source.suffix.lower() in (".glb", ".gltf"):
                    transform = transform @ Y_TO_Z
                    if getattr(out, "target", None) == "usd" and out.visual:
                        _gltf_wraps(source, scene)
                meshes = []
                for node in scene.graph.nodes_geometry:
                    placement, name = scene.graph[node]
                    mesh = scene.geometry[name]
                    if isinstance(mesh, t.Trimesh) and len(mesh.faces):
                        # Transforms mutate only geometry. Avoid copying image
                        # buffers for every instance/primitive in a large scene.
                        mesh = _copy_mesh(mesh)
                        if isinstance(mesh.visual, t.visual.texture.TextureVisuals) and isinstance(
                            mesh.visual.material, t.visual.material.MultiMaterial
                        ) and mesh.visual.face_materials is not None:
                            materials = mesh.visual.material.materials
                            for i, mat in enumerate(materials):
                                selected = np.flatnonzero(mesh.visual.face_materials == i)
                                if selected.size:
                                    sub = mesh.submesh([selected], append=True, repair=False)
                                    sub.visual.material = mat.copy()
                                    meshes.append(sub.apply_transform(transform @ placement))
                        else:
                            meshes.append(mesh.apply_transform(transform @ placement))
                if not meshes:
                    if source.suffix.lower() == ".dae":
                        # trimesh's forgiving COLLADA reader can suppress a
                        # broken reference and leave an empty scene. Retry
                        # strictly to report the underlying dependency error.
                        t.load_scene(source, process=False, ignore_broken=False)
                    raise ValueError("mesh contains no triangles")
                hit = memo.put(key, meshes)
            except Exception as exc:
                raise out.fail("MESH_CONVERSION", "could not decode mesh triangles", element=shape.path, file=str(source),
                               native=native_exception("trimesh", exc)) from exc
        return [_copy_mesh(mesh) for mesh in meshes] if hit else meshes
    if type(shape).__name__ == "TriangleMesh":  # Inline geometry from newer importers.
        vertices = np.asarray(shape.vertices)
        faces = np.asarray(shape.faces, dtype=int)
        corners = bool(shape.normals or shape.texcoords)
        mesh = t.Trimesh(vertices=vertices[faces.ravel()] if corners else vertices,
                         faces=np.arange(faces.size).reshape(faces.shape) if corners else faces,
                         vertex_normals=np.asarray(shape.normals).reshape(-1, 3) if shape.normals else None, process=False)
        if shape.texcoords:
            mesh.visual = t.visual.TextureVisuals(uv=np.asarray(shape.texcoords).reshape(-1, 2))
    elif isinstance(shape, Box):
        mesh = t.creation.box(shape.size)
    elif isinstance(shape, Sphere):
        mesh = t.creation.icosphere(subdivisions=2, radius=shape.radius)
    elif type(shape).__name__ == "Ellipsoid":  # Added by the import worker.
        mesh = t.creation.icosphere(subdivisions=2).apply_scale(shape.radii)
    elif isinstance(shape, Cylinder):
        mesh = t.creation.cylinder(radius=shape.radius, height=shape.length, sections=32)
    elif isinstance(shape, Capsule):
        mesh = t.creation.capsule(radius=shape.radius, height=shape.length, count=(16, 32))
    elif isinstance(shape, Plane):
        x, y = [s if s > 0 else 100. for s in shape.size]
        if not all(shape.size):
            out.loss("infinite_plane", str(shape), "infinite axes limited to 100 m", "approximated")
        mesh = t.Trimesh(vertices=[[-x/2, -y/2, 0], [x/2, -y/2, 0], [x/2, y/2, 0], [-x/2, y/2, 0]],
                         faces=[[0, 1, 2], [0, 2, 3]], process=False)
    else:
        raise out.fail("UNSUPPORTED_GEOMETRY", repr(shape))
    return [mesh]


def _copy_mesh(mesh):
    """Copy UVs and geometry while sharing read-only source material images."""
    from trimesh import Trimesh
    from trimesh.visual import TextureVisuals

    if not isinstance(mesh.visual, TextureVisuals):
        return mesh.copy()
    v = mesh.visual
    uv = v.uv.copy() if v.uv is not None else None
    faces = v.face_materials.copy() if v.face_materials is not None else None
    # Match trimesh's export convention: accessing vertex_normals would
    # synthesize them and smooth source meshes that intentionally lack normals.
    normals = mesh._cache.cache.get("vertex_normals")
    return Trimesh(vertices=mesh.vertices.copy(), faces=mesh.faces.copy(),
                   vertex_normals=normals.copy() if normals is not None else None,
                   visual=TextureVisuals(uv=uv, material=v.material, face_materials=faces),
                   metadata=mesh.metadata.copy(), process=False)


def collision_mesh(out, shape):
    """Concatenate positions/faces without constructing a discarded texture atlas."""
    import trimesh

    if isinstance(shape, TriangleMesh):
        try:
            vertices = np.asarray(shape.vertices, dtype=float)
            faces = np.asarray(shape.faces)
        except (TypeError, ValueError, OverflowError) as exc:
            raise out.fail("COLLISION_MESH_TOPOLOGY", "expected indexed collision triangles") from exc
        if (vertices.ndim != 2 or vertices.shape[1] != 3 or not len(vertices)
                or faces.ndim != 2 or faces.shape[1] != 3 or not len(faces)
                or faces.dtype.kind not in "iu" or faces.min() < 0 or faces.max() >= len(vertices)):
            raise out.fail("COLLISION_MESH_TOPOLOGY", "expected nonempty collision triangles with valid vertex indices")
        # Ignore render-only corner attributes. Remove points not used by any
        # remaining face (e.g. USD holes) so hull cooks cannot reintroduce them.
        # Boolean indexing keeps source order and never welds by coordinates.
        used = np.zeros(len(vertices), dtype=bool)
        used[faces] = True
        if not used.all():
            vertices, faces = vertices[used], (np.cumsum(used, dtype=np.intp) - 1)[faces]
        return trimesh.Trimesh(vertices=vertices, faces=faces, process=False)
    meshes = geometry(out, shape)
    for mesh in meshes:
        mesh.visual = trimesh.visual.ColorVisuals()
    return trimesh.util.concatenate(meshes)


def _load_msh(t, source):
    import struct

    raw = source.read_bytes()
    nv, nn, nt, nf = struct.unpack_from("<4i", raw)
    if nv < 4 or nn not in (0, nv) or nt not in (0, nv) or nf < 0 or len(raw) != 16 + 12 * (nv + nn + nf) + 8 * nt:
        raise ValueError(f"invalid MuJoCo MSH dimensions: {nv, nn, nt, nf}")
    offset = 16

    def read(count, width, dtype):
        nonlocal offset
        array = np.frombuffer(raw, dtype=dtype, count=count * width, offset=offset).reshape(count, width)
        offset += array.nbytes
        return array

    vertices, normals, uv = (read(nv, 3, "<f4"), read(nn, 3, "<f4"), read(nt, 2, "<f4"))
    faces = read(nf, 3, "<i4")
    if nf and (faces.min() < 0 or faces.max() >= nv):
        raise ValueError("MuJoCo MSH face index is outside the vertex array")
    if not nf:
        return t.Scene(t.convex.convex_hull(vertices))
    mesh = t.Trimesh(vertices=vertices, faces=faces, vertex_normals=normals if nn else None, process=False)
    if nt:
        mesh.visual = t.visual.TextureVisuals(uv=np.column_stack((uv[:, 0], 1. - uv[:, 1])))
    return t.Scene(mesh)


def image(out, ref):
    from PIL import Image

    path = resolve(out.ir, ref)
    try:
        with Image.open(path) as img:
            return img.copy()
    except (OSError, ValueError) as exc:
        raise out.fail("TEXTURE_READ", "could not decode texture pixels", element=ref, file=str(path),
                       native=native_exception("Pillow", exc)) from exc


def uv_for(mesh):
    uv = getattr(mesh.visual, "uv", None)
    if uv is None:
        # Planar UVs on the two widest axes; explicitly authored UVs are never changed.
        axes = np.argsort(np.ptp(mesh.vertices, axis=0))[-2:]
        vertices = mesh.vertices[:, axes]
        uv = (vertices - vertices.min(axis=0)) / np.maximum(np.ptp(vertices, axis=0), 1e-12)
    return uv


def visuals(out, geom, *, uv_only=False):
    import trimesh as t

    meshes = geometry(out, geom.geometry)
    if out.proxy:
        for mesh in meshes:
            mesh.visual = t.visual.ColorVisuals()
        return meshes
    if (pbr := geom.material) is not None:
        if uv_only:
            # MJCF binds the IR material itself. Don't bake duplicate images
            # into a mesh/visual reference cycle for every instance. Without
            # an override, keep the source material (including embedded maps).
            fields = ({s.field for s in pbr.texture_samples} if pbr.texture_samples else
                      {key for key, value in vars(pbr).items() if key.endswith("_texture") and value})
            if pbr.alpha_mode == "opaque":
                fields.discard("opacity_texture")
            for mesh in meshes:
                if getattr(mesh.visual, "uv", None) is None:
                    if fields:
                        out.loss("texture_coordinates", geom.name, "generated planar UVs for geometry without UVs", "approximated")
                    mesh.visual = t.visual.TextureVisuals(uv=uv_for(mesh))
            return meshes

        from PIL import Image, ImageChops

        samples = baked_samples(out, geom, image)
        if samples is not None:
            base, orm = samples.get("base_color_texture"), None
            metal_ref, rough_ref, opacity_ref = (samples.get(k) for k in
                ("metallic_texture", "roughness_texture", "opacity_texture"))
        else:
            base = image(out, pbr.base_color_texture) if pbr.base_color_texture else None
            orm = image(out, pbr.metallic_roughness_texture) if pbr.metallic_roughness_texture else None
            metal_ref, rough_ref, opacity_ref = pbr.metallic_texture, pbr.roughness_texture, pbr.opacity_texture
        if metal_ref or rough_ref:
            metal = metal_ref if samples is not None else image(out, metal_ref) if metal_ref else None
            rough = rough_ref if samples is not None else image(out, rough_ref) if rough_ref else None
            size = next(i.size for i in (orm, metal, rough) if i is not None)
            if any(i is not None and i.size != size for i in (metal, rough)):
                out.loss("texture_resolution", geom.name, "resampled channels into packed metallic-roughness", "approximated")
            white = Image.new("L", size, 255)
            _, g, b = orm.convert("RGB").split() if orm else (white,)*3
            if rough:
                g = rough.convert("RGB").getchannel("R").resize(size, Image.Resampling.BILINEAR)
            if metal:
                b = metal.convert("RGB").getchannel("R").resize(size, Image.Resampling.BILINEAR)
            orm = Image.merge("RGB", (white, g, b))
        if opacity_ref and pbr.alpha_mode != "opaque":
            alpha = opacity_ref if samples is not None else image(out, opacity_ref).convert("RGB").getchannel("R")
            if base is None:
                base = Image.new("RGBA", alpha.size, "white")
            base = base.convert("RGBA")
            if alpha.size != base.size:
                out.loss("texture_resolution", geom.name, "resampled opacity into base color alpha", "approximated")
            base.putalpha(ImageChops.multiply(alpha.resize(base.size, Image.Resampling.BILINEAR), base.getchannel("A")))
        # trimesh's PBR setter stores colors as uint8; glTF supports exact
        # floating factors. Restore the authored factor on the JSON material
        # without changing trimesh's vertex/color conventions.
        def read_map(field):
            if samples is not None:
                return samples.get(field)
            ref = getattr(pbr, field)
            return image(out, ref) if ref else None

        mat = t.visual.material.PBRMaterial(
            name=pbr.name or geom.name, baseColorFactor=pbr.base_color,
            metallicFactor=pbr.metallic, roughnessFactor=pbr.roughness, emissiveFactor=pbr.emissive,
            baseColorTexture=base,
            metallicRoughnessTexture=orm,
            normalTexture=read_map("normal_texture"),
            occlusionTexture=read_map("occlusion_texture"),
            emissiveTexture=read_map("emissive_texture"),
            alphaMode=pbr.alpha_mode.upper(), alphaCutoff=pbr.alpha_cutoff,
        )
        if out.target in ("gltf", "urdf+glb"):
            exact_names = out.memo.setdefault("glb_exact_pbr_factors", {})
            marker = f"__unienv_{id(out):x}_pbr_{len(exact_names)}"
            exact_names[marker] = mat.name, list(map(float, pbr.base_color)), pbr.transmission, pbr.ior
            mat.name = marker
        for mesh in meshes:
            if getattr(mesh.visual, "uv", None) is None and any(
                getattr(mat, k) is not None for k in ("baseColorTexture", "metallicRoughnessTexture", "normalTexture",
                                                     "occlusionTexture", "emissiveTexture")
            ):
                out.loss("texture_coordinates", geom.name, "generated planar UVs for geometry without UVs", "approximated")
            mesh.visual = t.visual.TextureVisuals(uv=uv_for(mesh), material=mat)
    return meshes


def material(mesh):
    mat = getattr(mesh.visual, "material", None)
    if mat is not None:
        return mat if hasattr(mat, "baseColorFactor") else mat.to_pbr()
    return None


def material_color(mat):
    return tuple(np.asarray(mat.baseColorFactor, dtype=float) / 255) if mat.baseColorFactor is not None else (1.,)*4


def glb_bytes(scene, pbr_factors=None, node_extras=None):
    import trimesh

    # trimesh rejects a completely empty scene; a camera-less, empty glTF scene is valid.
    if not scene.geometry:
        import json
        import struct

        body = json.dumps({"asset": {"version": "2.0"}, "scene": 0, "scenes": [{}]}, separators=(",", ":")).encode()
        body += b" " * (-len(body) % 4)
        return struct.pack("<4sIIII", b"glTF", 2, 20 + len(body), len(body), 0x4E4F534A) + body
    def restore_factors(tree):
        for material in tree.get("materials", ()):
            entry = (pbr_factors or {}).get(material.get("name"))
            if entry:
                name, rgba, transmission, ior = entry
                material["name"] = name
                material.setdefault("pbrMetallicRoughness", {})["baseColorFactor"] = rgba
                if transmission > 0.:
                    extensions = material.setdefault("extensions", {})
                    extensions["KHR_materials_transmission"] = {"transmissionFactor": transmission}
                    extensions["KHR_materials_ior"] = {"ior": ior}
                    used = tree.setdefault("extensionsUsed", [])
                    for key in extensions:
                        if key not in used:
                            used.append(key)

        for node in tree.get("nodes", ()):
            if tags := (node_extras or {}).get(node.get("name")):
                node.setdefault("extras", {}).update(tags)

    return trimesh.exchange.gltf.export_glb(scene, tree_postprocessor=restore_factors if pbr_factors or node_extras else None)


def visual_glb(out, geom):
    import trimesh as t

    shape = geom.geometry
    if isinstance(shape, Mesh) and geom.material is None and not out.proxy:
        source = resolve(out.ir, shape.path)
        if (source.suffix.lower() == ".glb" and tuple(shape.scale) == (1, 1, 1)
                and getattr(shape, "reference", Pose()) == Pose()):
            from .._resources import dependencies

            if not list(dependencies(source)):
                return source.read_bytes()
    scene = t.Scene()
    for mesh in visuals(out, geom):
        scene.add_geometry(mesh, transform=Y_TO_Z.T)
    return glb_bytes(scene, out.memo.get("glb_exact_pbr_factors"))
