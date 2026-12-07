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
from unienv_sim.assets import JointCoupling
from unienv_sim.assets.ir import Plane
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


_SCALAR_JOINTS = {"revolute", "continuous", "prismatic"}


def tendon_couplings(ir, entity):
    """Translate supported fixed tendon equations without inventing a constraint for a passive transmission."""
    joints = {joint.name: joint for joint in ir.movable_joints}
    rows = [(f"couple_{c.follower}", c) for c in ir.couplings]
    for tendon in ir.tendons:
        def unsupported(why):
            raise ValueError(f"Genesis {entity!r}: tendon {tendon.name!r}: {why}")

        coeffs = defaultdict(float)
        for name, value in tendon.joints:
            if name not in joints or joints[name].type not in _SCALAR_JOINTS or not np.isfinite(value):
                unsupported(f"requires finite coefficients on scalar joints, got {name!r}")
            coeffs[name] += value
        coeffs = {name: value for name, value in coeffs.items() if value}
        if tendon.stiffness or tendon.damping:
            unsupported("passive tendon springs and damping are not joint equalities")
        if tendon.range is None:
            # Unlimited force-free fixed tendon defines a coordinate, not a constraint.
            # The importer encodes supported actuator transmissions in IR actuators.
            continue
        lower, upper = tendon.range
        if not np.isfinite(lower) or lower != upper:
            unsupported("only an exact fixed length can become an equality; a length interval needs unilateral limits")
        if not coeffs and lower == 0:
            continue
        if not 1 <= len(coeffs) <= 2:
            unsupported("an exact fixed length requires one or two nonzero joint coefficients")
        # Compare any existing equation on the same coordinates before adding a
        # duplicate. A different two-joint equation may be independent of it.
        follower = max(coeffs, key=lambda name: abs(coeffs[name]))
        leader = next((name for name in coeffs if name != follower), None)
        coeff = coeffs[follower]
        constraint = JointCoupling(follower, leader, -coeffs[leader] / coeff if leader else 0., lower / coeff)
        exists = False
        for _, c in rows:
            terms = {c.follower: 1.}
            if c.leader is not None and c.multiplier:
                terms[c.leader] = -c.multiplier
            if terms.keys() == coeffs.keys() and all(np.isclose(terms[k] / terms[follower], v / coeff,
                    atol=1e-10, rtol=1e-10) for k, v in coeffs.items()):
                if not np.isclose(c.offset / terms[follower], constraint.offset, atol=1e-10, rtol=1e-10):
                    unsupported("fixed length conflicts with an existing joint coupling")
                exists = True
                break
        if not exists:
            rows.append((f"tendon_{tendon.name}", constraint))
    return rows


def add_plane(scene, name, physics, visual, pose, scale, fixed, batched):
    """Use native infinite collision for a standalone floor, not a URDF mesh proxy."""
    from genesis.utils.mesh import create_plane

    ir = physics if physics is not None else visual
    if (ir is None or len(ir.links) != 1 or ir.joints or ir.loop_closures or ir.tendons or
            visual is not None and len(visual.links) != 1):
        return None
    collisions = physics.links[0].collisions if physics is not None else ()
    visuals = visual.links[0].visuals if visual is not None else ()
    if (len(collisions) > 1 or len(visuals) > 1 or not (collisions or visuals) or
            any(not isinstance(g.geometry, Plane) for g in (*collisions, *visuals))):
        return None
    collider = collisions[0] if collisions else None
    surface_geom = visuals[0] if visuals else None
    material = surface_geom.material if surface_geom is not None else None
    if material is not None and any(getattr(material, f.name) for f in fields(material) if f.name.endswith("_texture")):
        # Keep the existing texture path for custom, textured planes.
        return None
    if not fixed:
        raise ValueError(f"Genesis plane {name!r} must be fixed")

    if collider is not None:
        contact = collider.contact
        if contact.restitution not in {None, 0.0}:
            warnings.warn(f"Genesis has no rigid-rigid restitution coefficient; ignored on {name!r}: {ir.root}",
                          stacklevel=2)
        if contact.backends.get("genesis"):
            warnings.warn(f"Genesis ignored backend-specific contact settings for {name!r}: {ir.root}", stacklevel=2)

    def extent(geom):
        # The mesh extent is only for visualization; collision is analytic.
        return tuple(x * scale if x else 1000. for x in geom.geometry.size)

    morph = gs.morphs.Plane(pos=tuple(pose[:3]), quat=tuple(pose[3:]),
                            plane_size=extent(collider if collider is not None else surface_geom),
                            collision=collider is not None, visualization=surface_geom is not None,
                            batch_fixed_verts=batched)
    surface = gs.surfaces.Default(vis_mode="visual", **({"roughness": material.roughness,
        "metallic": material.metallic} if material is not None else {}))

    class Description(RigidEntityDescription):
        def _resolve_link(self, l_info, j_infos, g_infos, morph, resolution):
            # Keep the canonical link frame; the plane may be offset from it.
            l_info["name"] = ir.root
            for info in g_infos:
                geom = collider if "mesh" in info else surface_geom
                info.update(pos=np.asarray(geom.origin.position) * scale, quat=np.asarray(geom.origin.quat))
                if geom is collider and geom.contact.friction is not None:
                    info["friction"] = max(gs.EPS, geom.contact.friction)
                if geom is surface_geom:
                    mesh, _ = create_plane(plane_size=extent(geom), color_or_texture=(
                        material.base_color if material is not None else (.7, .7, .7, 1.)))
                    info["vmesh"] = gs.Mesh.from_trimesh(mesh, surface=surface)
            super()._resolve_link(l_info, j_infos, g_infos, morph, resolution)

    solver = scene.rigid_solver
    desc = Description.resolve([morph], gs.materials.Rigid(), surface, solver._options,
                               solver._enable_mujoco_compatibility, name=name)
    desc = RigidEntityDescription(**{field.name: getattr(desc, field.name) for field in fields(desc)})
    return scene._sim._add_entity(desc=desc)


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
    restitution = []
    for link in desc.links:
        link.contact_exclusions.extend(sorted(excluded[link.name]))
        authored = canonical_links.get(link.name)
        if authored is None:
            continue
        contact = [geom.contact for geom in authored.collisions]
        if any(c.restitution not in {None, 0.0} for c in contact):
            restitution.append(link.name)
        if any(c.backends.get("genesis") for c in contact):
            unsupported_contacts.append(link.name)
        friction = {c.friction for c in contact}
        if len(friction) == 1 and (value := next(iter(friction))) is not None:
            for geom in link.geoms:
                geom.friction = max(value, gs.EPS)  # allows a later per-env coefficient via friction ratios
        elif friction - {None}:
            warnings.warn(f"Genesis cannot map distinct geom friction on {name}/{link.name} after convexification", stacklevel=2)
    if restitution:
        warnings.warn(f"Genesis has no rigid-rigid restitution coefficient; ignored on {name!r}: "
                      f"{', '.join(restitution)}", stacklevel=2)
    if unsupported_contacts:
        warnings.warn(f"Genesis ignored backend-specific contact settings for {name!r}: "
                      f"{', '.join(unsupported_contacts)}", stacklevel=2)
    for equality_name, c in tendon_couplings(ir, name):
        follower, leader = joints[c.follower], joints.get(c.leader)
        if c.follower in special or c.leader in special:
            raise ValueError("Genesis only supports scalar joint couplings")
        sf = morph.scale if follower.type == "prismatic" else 1.0
        sl = morph.scale if leader is not None and leader.type == "prismatic" else 1.0
        data = np.zeros(11)
        data[:2] = (sf * c.offset, sf / sl * c.multiplier)
        desc.equalities.append(RigidEqualityDescription(name=equality_name, type=gs.EQUALITY_TYPE.JOINT,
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
