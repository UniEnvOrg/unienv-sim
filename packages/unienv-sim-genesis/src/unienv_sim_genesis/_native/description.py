"""Restore canonical fields not transported by the native URDF parser."""
from collections import defaultdict
from dataclasses import dataclass
from xml.etree import ElementTree as ET

import genesis as gs
import numpy as np

from genesis.utils import geom as gu
from unienv_sim.assets.ir import Mesh, Plane
from unienv_sim.state.kinematics import planar_axes

from .._upstream import add_rigid_description



@dataclass(frozen=True)
class DescriptionPatch:
    root: str
    name: str
    alias: str | None
    joints: dict
    special: dict
    replacements: dict
    settings: dict
    sampled_friction: tuple | set
    hulls: frozenset[tuple[str, str]]
    substep_dt: float


def _joint(name, kind, joint, axis=None):
    spherical = kind == gs.JOINT_TYPE.SPHERICAL
    width = 3 if spherical else 1
    info = dict(name=name, type=kind, n_qs=4 if spherical else 1, n_dofs=width,
                init_qpos=gu.identity_quat() if spherical else np.zeros(1),
                dofs_damping=np.full(width, joint.damping), dofs_frictionloss=np.full(width, joint.friction),
                dofs_armature=np.full(width, joint.armature), dofs_invweight=np.full(width, -1.0))
    if spherical:
        info.update(dofs_motion_ang=np.eye(3), dofs_motion_vel=np.zeros((3, 3)))
    else:
        zero, axis = np.zeros((1, 3)), np.asarray(axis)[None, :]
        linear = kind == gs.JOINT_TYPE.PRISMATIC
        info.update(dofs_motion_ang=zero if linear else axis, dofs_motion_vel=axis if linear else zero)
    return info


def _exclusions(ir):
    cf = ir.collision_filter
    members = {group: set(links) for group, links in cf.groups.items()}
    for link in ir.links:
        for group in {group for geom in link.collisions for group in geom.groups}:
            if not all(group in geom.groups for geom in link.collisions) and link.name not in members.get(group, ()):
                raise ValueError(f"Genesis cannot express a partial-link collision group {group!r} on {link.name!r}")
            members.setdefault(group, set()).add(link.name)
    pairs = list(cf.exclude_pairs)
    for a, b in cf.group_exclusions:
        pairs.extend((x, y) for x in members.get(a, ()) for y in members.get(b, ()) if x != y)
    if not cf.parent_child_collisions:
        pairs.extend((joint.parent, joint.child) for joint in ir.joints)
    result = defaultdict(set)
    for a, b in pairs:
        result[a].add(b)
        result[b].add(a)
    return result


def _rewrite_urdf(morph, root, special):
    native_names = {}
    replacements = {}
    alias = None
    if special or root == "world":
        # Keep the authored joint frame (including a virtual pivot link, if any).
        # A fixed placeholder preserves the tree in both Genesis URDF parsers.
        model = ET.parse(morph.file)
        if root == "world":
            # The MuJoCo parser treats an authored URDF root called world as
            # the implicit world body, which Genesis strips off its parsed tree.
            occupied_links = {node.attrib["name"] for node in model.findall("link")}
            alias = "__unienv_world"
            while alias in occupied_links:
                alias += "_"
            model.find('link[@name="world"]').set("name", alias)
            for node in model.findall('.//parent[@link="world"]'):
                node.set("link", alias)
        occupied = {node.attrib["name"] for node in model.findall("joint")}
        for node in model.findall("joint"):
            joint = special.get(node.attrib["name"])
            if joint is None:
                continue
            node.set("type", "fixed")
            child = node.find("child").attrib["link"]
            group = []
            if joint.type != "spherical":
                axes = planar_axes(joint)[:2] if joint.type == "planar" else np.eye(3)
                for i, axis in enumerate(axes):
                    auxiliary = f"{joint.name}__linear{i}"
                    while auxiliary in occupied:
                        auxiliary += "_"
                    occupied.add(auxiliary)
                    group.append(_joint(auxiliary, gs.JOINT_TYPE.PRISMATIC, joint, axis))
            if joint.type == "planar":
                hinge = _joint(joint.name, gs.JOINT_TYPE.REVOLUTE, joint, planar_axes(joint)[2])
                hinge["pos"] = np.asarray(joint.pivot) * morph.scale
                group.append(hinge)
            else:
                group.append(_joint(joint.name, gs.JOINT_TYPE.SPHERICAL, joint))
            native_names[joint.name] = tuple(info["name"] for info in group)
            replacements[child] = group
        model.write(morph.file, encoding="utf-8", xml_declaration=True)
    return native_names, replacements, alias


def add_rigid(scene, morph, name, ir, sampled_friction=(), compensation=0.):
    joints = {j.name: j for j in ir.movable_joints}
    special = {name: j for name, j in joints.items() if j.type in {"spherical", "floating", "planar"}}
    native_names, replacements, alias = _rewrite_urdf(morph, ir.root, special)
    excluded = _exclusions(ir)
    sampled_links = {target.rsplit("/", 1)[0] for target in sampled_friction}
    authored = {link.name: link.collisions for link in ir.links}
    # MJCF collides against the convex hull of a mesh. Preserve that shape
    # rather than letting the native cooker decompose or decimate it.
    mjcf_source = ir.provenance is not None and ir.provenance.source_format == "mjcf"
    hulls = frozenset((link, geom.name) for link, geoms in authored.items() for geom in geoms
                      if isinstance(geom.geometry, Mesh) and (geom.mesh_approximation == "convex_hull"
                          or (mjcf_source and geom.mesh_approximation is None)))
    settings = {link: geoms for link, geoms in authored.items() if link in sampled_links or any(
        geom.contact.friction is not None or geom.contact.restitution is not None or geom.contact.backends.get("genesis")
        or isinstance(geom.geometry, Plane) or (link, geom.name) in hulls for geom in geoms)}
    planes = [(link, geom) for link, geoms in settings.items() for geom in geoms if isinstance(geom.geometry, Plane)]
    # An infinite plane is valid on the anchored root or a welded descendant,
    # even when another branch of the same scene wrapper has a free joint.
    anchored = {ir.root} if morph.fixed else set()
    for _ in ir.links:
        added = {j.child for j in ir.joints if j.type == "fixed" and j.parent in anchored} - anchored
        if not added:
            break
        anchored.update(added)
    if any(link not in anchored for link, _ in planes):
        raise ValueError(f"Genesis {name}: an analytic plane requires an immovable link")

    patch = DescriptionPatch(ir.root, name, alias, joints, special, replacements, settings,
                             sampled_friction, hulls, scene.options.sim.dt / scene.options.sim.substeps)
    return add_rigid_description(scene, morph, patch, ir, excluded, compensation), native_names
