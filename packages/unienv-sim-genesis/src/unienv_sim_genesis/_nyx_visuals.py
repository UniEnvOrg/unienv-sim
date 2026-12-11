"""Nyx URDF proxies: one visual mesh per material, one material per link."""
from hashlib import sha256
from xml.etree import ElementTree as ET

import numpy as np

from unienv_sim.assets._kinematics import matrix
from unienv_sim.assets.cache_store import derived_file
from unienv_sim.assets.exporters._mesh import Y_TO_Z, glb_bytes, material, uv_for, visuals
from unienv_sim.assets.exporters.primitives import Output
from unienv_sim.assets.exporters.urdf import origin
from unienv_sim.scene import Pose

# Compare drawing properties, not authored material names. Keep embedded maps
# and UVs too: one authored mesh may itself contain several materials.
_TEXTURES = ("baseColorTexture", "metallicRoughnessTexture", "normalTexture", "occlusionTexture", "emissiveTexture")
_FACTORS = ("metallicFactor", "roughnessFactor", "emissiveFactor", "alphaMode", "alphaCutoff", "doubleSided")


def _texture_key(image):
    if image is not None:
        # Include palette colors and PNG tRNS, including tRNS on RGB/L images.
        if image.mode == "P" or "transparency" in image.info:
            image = image.convert("RGBA")
        return image.mode, image.size, sha256(image.tobytes()).digest()


def _material_key(mesh, mat, exact):
    colors = mesh.visual.kind in {"vertex", "face"}
    if mat is None:
        return None, colors
    rgba = exact.get(mat.name, (None, None))[1]
    if rgba is None and mat.baseColorFactor is not None:
        rgba = np.asarray(mat.baseColorFactor) / 255
    factors = tuple(getattr(mat, key) for key in _FACTORS)
    factors = tuple(tuple(value) if isinstance(value, np.ndarray) else value for value in factors)
    return (None if rgba is None else tuple(rgba), factors,
            tuple(_texture_key(getattr(mat, key)) for key in _TEXTURES)), colors


def _mesh_groups(out, link):
    import trimesh

    groups = {}
    for geom in link.visuals:
        pose = matrix(geom.origin)
        for mesh in visuals(out, geom):  # Same primitive tessellation as URDF+GLB.
            # Generate fallback UVs in geom coordinates, before baking its pose.
            mat = material(mesh)
            if mat is not None and getattr(mesh.visual, "uv", None) is None:
                mesh.visual = trimesh.visual.TextureVisuals(uv=uv_for(mesh), material=mat)
            mesh.apply_transform(pose)
            if mesh.visual.kind == "face":
                # glTF stores vertex colors. Duplicate corners rather than
                # averaging different face colors at their shared vertices.
                colors = np.repeat(mesh.visual.face_colors, 3, axis=0)
                normals = mesh.vertex_normals[mesh.faces.ravel()]
                mesh.unmerge_vertices()
                mesh.vertex_normals = normals
                mesh.visual.vertex_colors = colors
            key = _material_key(mesh, mat, out.memo.get("glb_exact_pbr_factors", {}))
            groups.setdefault(key, []).append((mesh, mat))
    return groups.values()


def _group_glb(group, out, name):
    import trimesh

    meshes, mats = zip(*group, strict=True)
    # Concatenate geometry without trimesh's texture atlas, which would
    # reparameterize UVs and break authored repeated coordinates.
    vertices, faces = trimesh.util.append_faces([m.vertices for m in meshes], [m.faces for m in meshes])
    normals = np.concatenate([m.vertex_normals for m in meshes])
    mesh = trimesh.Trimesh(vertices=vertices, faces=faces, vertex_normals=normals, process=False)
    if mats[0] is not None:
        mesh.visual = trimesh.visual.TextureVisuals(uv=np.concatenate([m.visual.uv for m in meshes]), material=mats[0])
    elif meshes[0].visual.kind in {"vertex", "face"}:
        mesh.visual.vertex_colors = np.concatenate([m.visual.vertex_colors for m in meshes])
    scene = trimesh.Scene()
    scene.add_geometry(mesh, node_name=name, geom_name=name, transform=Y_TO_Z.T)
    return glb_bytes(scene, out.memo.get("glb_exact_pbr_factors"))


def visual_files(handle, folder, key):
    """Lower selected visuals only. Canonical link names remain the sync keys."""
    handle.file("urdf+glb")  # Resolve the selected source and material alternatives before reading its IR.
    ir = handle.ir
    if (options := getattr(handle, "export_quality", {})) and options['visual_quality'] != 'lossless' and not handle.native:
        from unienv_sim.assets.convert import get_exporter
        from unienv_sim.assets.export_cache import export_cached
        from unienv_sim.assets.exporters.ir_json import read

        result = export_cached(ir, get_exporter('ir-json'), None, False, visual_quality=options['visual_quality'])
        ir = read(result.path).ir
    out = Output(ir, folder, "render", False, "urdf+glb")
    # Use stable, unique native names for fixed children. Canonical link names
    # (including canonical names assigned to unnamed MJCF bodies) stay intact.
    used = {link.name for link in ir.links}
    for i, link in enumerate(ir.links):
        if not link.visuals:
            continue
        names = ET.Element("robot", name=link.name)
        root = ET.SubElement(names, "link", name=link.name)
        for j, group in enumerate(_mesh_groups(out, link)):
            name = link.name if not j else f"__unienv_nyx_{i}_{j}"
            if j:
                while name in used:
                    name += "_"
                used.add(name)
                node = ET.SubElement(names, "link", name=name)
                inertial = ET.SubElement(node, "inertial")
                ET.SubElement(inertial, "mass", value="0")
                ET.SubElement(inertial, "inertia", dict.fromkeys(("ixx", "iyy", "izz", "ixy", "ixz", "iyz"), "0"))
                joint = ET.SubElement(names, "joint", name=f"__unienv_nyx_joint_{i}_{j}", type="fixed")
                ET.SubElement(joint, "parent", link=link.name)
                ET.SubElement(joint, "child", link=name)
                origin(joint, Pose())
            else:
                node = root
            mesh = _group_glb(group, out, name)
            digest = sha256(repr((key, link.name, j)).encode() + b"\0" + mesh).hexdigest()
            file = derived_file("genesis-nyx", digest, ".glb", lambda path: path.write_bytes(mesh))
            visual = ET.SubElement(node, "visual", name=name)
            # Genesis's URDF parser interprets mesh coordinates as Z-up. The
            # standard GLB is Y-up, so carry the same correction as raster URDFs.
            origin(visual, Pose(quat=(2**-0.5, 2**-0.5, 0., 0.)))
            ET.SubElement(ET.SubElement(visual, "geometry"), "mesh", filename=str(file))
        path = folder / f"nyx-{sha256(repr((key, link.name)).encode()).hexdigest()}.urdf"
        ET.ElementTree(names).write(path, encoding="utf-8", xml_declaration=True)
        yield link.name, path
