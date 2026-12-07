"""Reinsert portable fields that URDF cannot encode into Genesis's rigid description.

This is isolated from the state adapter: Genesis 1.4.6's URDF parser supplies all
meshes, link frames and scalar joint data; its resolved rigid description is the
insertion point for native ball joints, scalar couplings and explicit exclusions.
"""
from collections import defaultdict
from dataclasses import fields
from xml.etree import ElementTree as ET
import warnings

import genesis as gs
import numpy as np

from genesis.engine.entities.rigid_entity.description import RigidEntityDescription, RigidEqualityDescription
from genesis.utils import geom as gu
from unienv_sim.state.kinematics import planar_axes

from ._assets import restore_glb_materials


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


def add_rigid(scene, morph, name, ir):
    joints = {j.name: j for j in ir.movable_joints}
    special = {name: j for name, j in joints.items() if j.type in {"spherical", "floating", "planar"}}
    native_names = {}
    replacements = {}
    alias = None
    if special or ir.root == "world":
        # Keep the authored joint frame (including a virtual pivot link, if any).
        # A fixed placeholder preserves the tree in both Genesis URDF parsers.
        model = ET.parse(morph.file)
        if ir.root == "world":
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
    excluded = _exclusions(ir)

    class Description(RigidEntityDescription):
        def _parse_scene(self, morph, resolution):
            links, infos, geoms, _ = super()._parse_scene(morph, resolution)
            for i, (link, group) in enumerate(zip(links, infos)):
                if link["name"] == alias:
                    link["name"] = ir.root
                link_name = link["name"]
                if link_name in replacements:
                    infos[i] = group = replacements[link_name]
                if replacements:
                    link["invweight"] = np.full(2, -1.0)
                for info in group:
                    if replacements:
                        info["dofs_invweight"] = np.full(info["n_dofs"], -1.0)
                    joint = joints.get(info["name"])
                    if joint is not None and joint.name not in special:
                        for field, val in (("armature", joint.armature), ("damping", joint.damping),
                                           ("frictionloss", joint.friction)):
                            info[f"dofs_{field}"] = np.full(info["n_dofs"], val)
            return links, infos, geoms, []

    solver = scene.rigid_solver
    desc = Description.resolve([morph], gs.materials.Rigid(), gs.surfaces.Default(vis_mode="visual"),
                               solver._options, solver._enable_mujoco_compatibility, name=name)
    canonical_links = {link.name: link for link in ir.links}
    unsupported_contacts = []
    for link in desc.links:
        link.contact_exclusions.extend(sorted(excluded[link.name]))
        authored = canonical_links.get(link.name)
        if authored is None:
            continue
        contact = [geom.contact for geom in authored.collisions]
        if any(c.restitution not in {None, 0.0} or c.backends for c in contact):
            unsupported_contacts.append(link.name)
        friction = {c.friction for c in contact}
        if len(friction) == 1 and (value := next(iter(friction))) is not None:
            for geom in link.geoms:
                geom.friction = max(value, gs.EPS)  # allows a later per-env coefficient via friction ratios
        elif friction - {None}:
            warnings.warn(f"Genesis cannot map distinct geom friction on {name}/{link.name} after convexification", stacklevel=2)
    if unsupported_contacts:
        warnings.warn(f"Genesis ignored restitution/backend-specific contact settings for {name!r}: "
                      f"{', '.join(unsupported_contacts)}", stacklevel=2)
    for c in ir.couplings:
        follower, leader = joints[c.follower], joints.get(c.leader)
        if c.follower in special or c.leader in special:
            raise ValueError("Genesis only supports scalar joint couplings")
        sf = morph.scale if follower.type == "prismatic" else 1.0
        sl = morph.scale if leader is not None and leader.type == "prismatic" else 1.0
        data = np.zeros(11)
        data[:2] = (sf * c.offset, sf / sl * c.multiplier)
        desc.equalities.append(RigidEqualityDescription(name=f"couple_{c.follower}", type=gs.EQUALITY_TYPE.JOINT,
            objs_name=(c.follower, c.leader), data=data, sol_params=gu.default_solver_params()))
    for c in ir.loop_closures:
        data = np.zeros(11)
        if c.kind == "point":
            data[:6] = np.asarray((*c.anchor_a.position, *c.anchor_b.position)) * morph.scale
            kind = gs.EQUALITY_TYPE.CONNECT
        else:
            data[:6] = np.asarray((*c.anchor_b.position, *c.anchor_a.position)) * morph.scale
            # The coincident anchors require q_b = q_a * anchor_a * inv(anchor_b).
            data[6:10] = gu.transform_quat_by_quat(gu.inv_quat(np.array(c.anchor_b.quat)), np.array(c.anchor_a.quat))
            data[10] = 1.0
            kind = gs.EQUALITY_TYPE.WELD
        desc.equalities.append(RigidEqualityDescription(name=c.name, type=kind, objs_name=(c.link_a, c.link_b),
                                                        data=data, sol_params=gu.default_solver_params()))
    if morph.visualization:
        restore_glb_materials(desc)
    description = RigidEntityDescription(**{field.name: getattr(desc, field.name) for field in fields(desc)})
    return scene._sim._add_entity(desc=description), native_names
