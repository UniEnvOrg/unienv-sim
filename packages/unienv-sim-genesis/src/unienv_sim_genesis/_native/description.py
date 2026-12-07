"""Restore canonical fields not transported by the native URDF parser."""
from collections import defaultdict
from dataclasses import dataclass, fields
from xml.etree import ElementTree as ET

import genesis as gs
import numpy as np

from genesis.engine.entities.rigid_entity.description import RigidEntityDescription, RigidEqualityDescription
from genesis.utils import geom as gu
from unienv_sim.assets.ir import Plane
from unienv_sim.state.kinematics import planar_axes

from .._assets import restore_glb_materials
from .contact import apply_contact, plane_info
from .couplings import tendon_couplings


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


def _resolve_description(scene, morph, patch):
    class Description(RigidEntityDescription):
        def _parse_scene(self, morph, resolution):
            links, infos, geoms, _ = super()._parse_scene(morph, resolution)
            for i, (link, group) in enumerate(zip(links, infos)):
                if link["name"] == patch.alias:
                    link["name"] = patch.root
                link_name = link["name"]
                if link_name in patch.settings:
                    cols = [g for g in geoms[i] if g["contype"] or g["conaffinity"]]
                    from_assets = patch.settings[link_name]
                    if len(from_assets) == 1 and isinstance(from_assets[0].geometry, Plane):
                        # Keep the authored visual (including textures) from the
                        # URDF parser, replacing only its meshed plane collider.
                        cols = [plane_info(from_assets[0], morph.scale)]
                        geoms[i] = [g for g in geoms[i] if not (g["contype"] or g["conaffinity"])] + cols
                    # Genesis's unified parser retains the compiled source
                    # name on each collision mesh. A legacy parse can split
                    # one source into several pieces but carries no such name;
                    # safely broadcast only on a single-source link.
                    if len(from_assets) == 1:
                        ordered = from_assets * len(cols)
                    else:
                        by_name = {g.name: g for g in from_assets}
                        names = [info["mesh"].metadata.get("name") for info in cols]
                        if set(names) != by_name.keys():
                            raise ValueError(f"Genesis {patch.name}/{link_name}: cannot map named collision sources "
                                             f"{names!r} to {list(by_name)!r}")
                        ordered = [by_name[n] for n in names]
                    if not cols:
                        raise ValueError(f"Genesis {patch.name}/{link_name}: cannot map contact settings to native collisions")
                    for info, geom in zip(cols, ordered, strict=True):
                        if isinstance(geom.geometry, Plane) and info["type"] != gs.GEOM_TYPE.PLANE:
                            analytic = plane_info(geom, morph.scale)
                            info.clear()
                            info.update(analytic)
                        target = f"{link_name}/{geom.name}"
                        info["mesh"].metadata["unienv_collision"] = target
                        apply_contact(info, geom.contact, f"{patch.name}/{target}", patch.substep_dt)
                if link_name in patch.replacements:
                    infos[i] = group = patch.replacements[link_name]
                if patch.replacements:
                    link["invweight"] = np.full(2, -1.0)
                for info in group:
                    if patch.replacements:
                        info["dofs_invweight"] = np.full(info["n_dofs"], -1.0)
                    joint = patch.joints.get(info["name"])
                    if joint is not None and joint.name not in patch.special:
                        if joint.limits is None and info["n_dofs"] == 1:
                            # URDF requires finite prismatic stops; the core
                            # writer uses ±1e10 for missing stops. Restore the
                            # canonical absence of a stop to the native joint.
                            info["dofs_limit"] = np.array([[-np.inf, np.inf]])
                        for field, val in (("armature", joint.armature), ("damping", joint.damping),
                                           ("frictionloss", joint.friction)):
                            info[f"dofs_{field}"] = np.full(info["n_dofs"], val)
            return links, infos, geoms, []

        def _resolve_geoms(self, morph, geoms, is_robot):
            # An independently sampled coefficient must not share a solver
            # geom even if today's authored values happen to match. Keep each
            # sampled source in its own cooking group; all its subpieces may
            # still coalesce. Ordinary links keep native cooking unchanged.
            groups = defaultdict(list)
            for info in geoms:
                key = None
                if "mesh" in info:
                    key = info["mesh"].metadata.get("unienv_collision")
                    if key is not None and key not in patch.sampled_friction:
                        # Do not let the native allclose comparator fuse
                        # distinct authored coefficients with one another.
                        params = tuple(info["sol_params"]) if "sol_params" in info else None
                        key = (info.get("friction"), info.get("friction_torsional"), info.get("friction_rolling"), params)
                groups[key].append(info)
            collisions, visuals = [], []
            for group in groups.values():
                cs, vs = super()._resolve_geoms(morph, group, is_robot)
                collisions.extend(cs)
                visuals.extend(vs)
            return collisions, visuals

    rigid = scene.options.rigid
    return Description.resolve([morph], gs.materials.Rigid(), gs.surfaces.Default(vis_mode="visual"),
                               rigid, rigid.enable_mujoco_compatibility, name=patch.name)


def _add_equalities(desc, ir, name, joints, special, scale):
    for equality_name, c in tendon_couplings(ir, name):
        follower, leader = joints[c.follower], joints.get(c.leader)
        if c.follower in special or c.leader in special:
            raise ValueError("Genesis only supports scalar joint couplings")
        sf = scale if follower.type == "prismatic" else 1.0
        sl = scale if leader is not None and leader.type == "prismatic" else 1.0
        data = np.zeros(11)
        data[:2] = (sf * c.offset, sf / sl * c.multiplier)
        desc.equalities.append(RigidEqualityDescription(name=equality_name, type=gs.EQUALITY_TYPE.JOINT,
            objs_name=(c.follower, c.leader), data=data, sol_params=gu.default_solver_params()))
    for c in ir.loop_closures:
        data = np.zeros(11)
        if c.kind == "point":
            data[:6] = np.asarray((*c.anchor_a.position, *c.anchor_b.position)) * scale
            kind = gs.EQUALITY_TYPE.CONNECT
        else:
            data[:6] = np.asarray((*c.anchor_b.position, *c.anchor_a.position)) * scale
            # The coincident anchors require q_b = q_a * anchor_a * inv(anchor_b).
            data[6:10] = gu.transform_quat_by_quat(gu.inv_quat(np.array(c.anchor_b.quat)), np.array(c.anchor_a.quat))
            data[10] = 1.0
            kind = gs.EQUALITY_TYPE.WELD
        desc.equalities.append(RigidEqualityDescription(name=c.name, type=kind, objs_name=(c.link_a, c.link_b),
                                                        data=data, sol_params=gu.default_solver_params()))


def add_rigid(scene, morph, name, ir, sampled_friction=()):
    joints = {j.name: j for j in ir.movable_joints}
    special = {name: j for name, j in joints.items() if j.type in {"spherical", "floating", "planar"}}
    native_names, replacements, alias = _rewrite_urdf(morph, ir.root, special)
    excluded = _exclusions(ir)
    sampled_links = {target.rsplit("/", 1)[0] for target in sampled_friction}
    authored = {link.name: link.collisions for link in ir.links}
    settings = {link: geoms for link, geoms in authored.items() if link in sampled_links or any(
        geom.contact.friction is not None or geom.contact.restitution is not None or geom.contact.backends.get("genesis")
        or isinstance(geom.geometry, Plane) for geom in geoms)}
    planes = [(link, geom) for link, geoms in settings.items() for geom in geoms if isinstance(geom.geometry, Plane)]
    if planes and (not morph.fixed or len(ir.links) != 1 or ir.joints):
        raise ValueError(f"Genesis {name}: an analytic plane requires a standalone fixed link")

    patch = DescriptionPatch(ir.root, name, alias, joints, special, replacements, settings,
                             sampled_friction, scene.options.sim.dt / scene.options.sim.substeps)
    desc = _resolve_description(scene, morph, patch)
    for link in desc.links:
        link.contact_exclusions.extend(sorted(excluded[link.name]))
    _add_equalities(desc, ir, name, joints, special, morph.scale)
    if morph.visualization:
        restore_glb_materials(desc)
    description = RigidEntityDescription(**{field.name: getattr(desc, field.name) for field in fields(desc)})
    return scene._sim._add_entity(desc=description), native_names
