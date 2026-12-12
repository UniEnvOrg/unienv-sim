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


def physics_file(physics, visual, path, *, pinned_base=None):
    robot = _read(physics)
    if pinned_base is not None:
        # Genesis fixes the URDF root, not the free placement edge below it.
        # Keep that edge's authored frame on the private working copy.
        joint = next((j for j in robot.findall("joint") if j.get("name") == pinned_base.name), None)
        if joint is None or joint.get("type") != "floating":
            raise ValueError(f"Genesis: missing floating placement joint {pinned_base.name!r}")
        joint.set("type", "fixed")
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
