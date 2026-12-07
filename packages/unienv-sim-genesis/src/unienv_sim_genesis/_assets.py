"""Join the two URDF role exports without modifying either cached file."""
from copy import deepcopy
from pathlib import Path
from xml.etree import ElementTree as ET

from unienv_sim.assets.exporters.urdf import origin
from unienv_sim.scene import Pose
from unienv_sim.state.kinematics import compose_pose

import numpy as np


def _absolutize(root, folder):
    for node in (*root.iter("mesh"), *root.iter("texture")):
        path = node.attrib["filename"]
        if "://" in path:
            raise ValueError(f"Genesis requires a resolved URDF mesh path: {path!r}")
        node.set("filename", str((folder / path).resolve()))


def _read(handle):
    path = handle.file("urdf+glb")
    root = ET.parse(path).getroot()
    _absolutize(root, path.parent)
    # Direct role overrides may use aliases, unlike the converted/generated files.
    if handle.supplied:
        for link in root.findall("link"):
            link.set("name", handle.body_map.get(link.attrib["name"], link.attrib["name"]))
        for joint in root.findall("joint"):
            joint.set("name", handle.joint_map.get(joint.attrib["name"], joint.attrib["name"]))
            for node in joint.findall("parent") + joint.findall("child"):
                node.set("link", handle.body_map.get(node.attrib["link"], node.attrib["link"]))
            mimic = joint.find("mimic")
            if mimic is not None:
                mimic.set("joint", handle.joint_map.get(mimic.attrib["joint"], mimic.attrib["joint"]))
    return root


def _visual_axes(link):
    # glTF (including the core's URDF+GLB output) is Y-up. Genesis's URDF
    # parser uses its URDF mesh convention, Z-up, even for GLB references.
    from scipy.spatial.transform import Rotation

    turn = Pose(quat=(2**-0.5, 2**-0.5, 0., 0.))
    for vis in link.findall("visual"):
        mesh = vis.find("geometry/mesh")
        if mesh is None or Path(mesh.attrib["filename"]).suffix.lower() not in {".glb", ".gltf"}:
            continue
        old = vis.find("origin")
        xyz, quat = (0., 0., 0.), (1., 0., 0., 0.)
        if old is not None:
            xyz = tuple(map(float, old.get("xyz", "0 0 0").split()))
            xyzw = Rotation.from_euler("xyz", list(map(float, old.get("rpy", "0 0 0").split()))).as_quat()
            quat = tuple(xyzw[[3, 0, 1, 2]])
            vis.remove(old)
        pose = compose_pose(np.array((*xyz, *quat)), np.array((*turn.position, *turn.quat)))
        origin(vis, Pose(tuple(pose[:3]), tuple(pose[3:])))


def physics_file(physics, visual, path):
    robot = _read(physics)
    visual_root = None if visual is None else _read(visual)
    visuals = {} if visual_root is None else {link.attrib["name"]: link for link in visual_root.findall("link")}
    if visual_root is not None:
        for material in robot.findall("material"):
            robot.remove(material)
        robot.extend(visual_root.findall("material"))
    links = {link.attrib["name"]: link for link in robot.findall("link")}
    for name, link in links.items():
        for vis in link.findall("visual"):
            link.remove(vis)
        if name in visuals:
            link.extend(deepcopy(visuals[name].findall("visual")))
            _visual_axes(link)
    unknown = {name for name, link in visuals.items() if link.findall("visual")} - links.keys()
    if unknown:
        raise ValueError(f"Genesis visual links are missing from physics URDF: {sorted(unknown)}")
    ET.ElementTree(robot).write(path, encoding="utf-8", xml_declaration=True)
    return path


def visual_files(handle, folder, key):
    model = _read(handle)
    for i, link in enumerate(model.findall("link")):
        visuals = link.findall("visual")
        if not visuals:
            continue
        name = link.attrib["name"]
        robot = ET.Element("robot", name=name)
        robot.extend(deepcopy(model.findall("material")))
        proxy = ET.SubElement(robot, "link", name=name)
        proxy.extend(visuals)
        _visual_axes(proxy)
        path = folder / f"{key}-{i}.urdf"
        ET.ElementTree(robot).write(path, encoding="utf-8", xml_declaration=True)
        yield name, path


def restore_glb_materials(description):
    """Genesis 1.4.6's URDF path rewraps native GLBs as generic trimeshes.

    Restore the decoded material and UVs per native primitive. This leaves the
    parser's mesh scale, link frame and collision geometry unchanged.
    """
    from collections import defaultdict
    from copy import copy
    from PIL import Image
    import pygltflib
    import trimesh
    from genesis.utils import gltf

    def materials_for(path):
        model = pygltflib.GLTF2().load(path)
        model.path = path
        prims = [part for node in model.scenes[model.scene or 0].nodes for part in gltf.parse_glb_tree(model, node)]
        indices = [material for mid, _ in prims for material in dict.fromkeys(p.material for p in model.meshes[mid].primitives)]
        decoded = gltf.parse_mesh_glb(path, group_by_material=False, scale=None, is_mesh_zup=True,
                                      surface=description.surface)
        if len(decoded) != len(indices):
            raise ValueError(f"Cannot match Genesis's GLB material groups for {path}")
        images = {}

        def image(info):
            if info is None:
                return None
            a = gltf.get_glb_image(model, model.textures[info.index].source, images)
            return None if a is None else Image.fromarray(a)

        result = []
        for index, mesh in zip(indices, decoded):
            if index is None:
                result.append((mesh, None))
                continue
            material = model.materials[index]
            pbr = material.pbrMetallicRoughness or pygltflib.PbrMetallicRoughness()
            tm = trimesh.visual.material.PBRMaterial(
                baseColorFactor=pbr.baseColorFactor, baseColorTexture=image(pbr.baseColorTexture),
                metallicFactor=pbr.metallicFactor, roughnessFactor=pbr.roughnessFactor,
                metallicRoughnessTexture=image(pbr.metallicRoughnessTexture), normalTexture=image(material.normalTexture),
                occlusionTexture=image(material.occlusionTexture), emissiveTexture=image(material.emissiveTexture),
                emissiveFactor=material.emissiveFactor, alphaMode=material.alphaMode, alphaCutoff=material.alphaCutoff,
                doubleSided=material.doubleSided,
            )
            result.append((mesh, tm))
        return result

    parsed = {}
    for link in description.links:
        position = defaultdict(int)
        for visual in link.vgeoms:
            mesh = visual.vmesh
            path = mesh.metadata.get("mesh_path", "")
            if Path(path).suffix.lower() not in {".glb", ".gltf"}:
                continue
            if path not in parsed:
                parsed[path] = materials_for(path)
            choices = parsed[path]
            source, material = choices[position[path] % len(choices)]
            position[path] += 1
            if material is None:
                continue
            # Native textured renderers consume the surface; the GL rasterizer
            # consumes the embedded trimesh material, including its ORM maps.
            mesh._surface = source.surface
            uv = source.uvs.copy() if source.uvs is not None else None
            if uv is not None:
                uv[:, 1] = 1.0 - uv[:, 1]
            mesh.trimesh.visual = trimesh.visual.TextureVisuals(uv=uv, material=copy(material))
