"""Reinsert portable fields that URDF cannot encode into Genesis's rigid description.

This is isolated from the state adapter: Genesis 1.4.6's URDF parser supplies all
meshes, link frames and scalar joint data; its resolved rigid description is the
insertion point for native ball joints, scalar couplings and explicit exclusions.
"""
from collections import defaultdict
from dataclasses import fields
from xml.etree import ElementTree as ET

import genesis as gs
import numpy as np

from genesis.engine.entities.rigid_entity.description import RigidEntityDescription, RigidEqualityDescription
from genesis.utils import geom as gu
from unienv_sim.assets import JointCoupling
from unienv_sim.assets.ir import Mesh, Plane
from unienv_sim.scene.alternatives import SelectionError
from unienv_sim.state.kinematics import planar_axes

from ._asset_parity import PHYSICS_ADAPTER_RULES, SCALAR_JOINTS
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


def tendon_couplings(ir, entity):
    """Translate supported fixed tendon equations without inventing a constraint for a passive transmission."""
    joints = {joint.name: joint for joint in ir.movable_joints}
    rows = [(f"couple_{c.follower}", c) for c in ir.couplings]
    for tendon in ir.tendons:
        def unsupported(why):
            raise ValueError(f"Genesis {entity!r}: tendon {tendon.name!r}: {why}")

        coeffs = defaultdict(float)
        for name, value in tendon.joints:
            if name not in joints or joints[name].type not in SCALAR_JOINTS or not np.isfinite(value):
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


def _apply_contact(info, contact, subject, substep_dt):
    if contact.backends.get("genesis"):
        message = f"Genesis {subject}: unsupported Genesis-specific contact settings: {sorted(contact.backends['genesis'])}"
        item = PHYSICS_ADAPTER_RULES.decide("physics.genesis.contact.unsupported", f"geom/{subject}",
                                          detail=message, consumer="genesis:physics", role="physics")
        raise SelectionError(message, items=(item,))
    if contact.friction is not None:
        if not np.isfinite(contact.friction) or contact.friction < 0.:
            raise ValueError(f"Genesis {subject}: friction must be finite and nonnegative")
        info["friction"] = max(gs.EPS, contact.friction)
    if contact.restitution is not None:
        e = contact.restitution
        if not 0. <= e < 1.:
            raise ValueError(f"Genesis {subject}: mapped restitution must be in [0, 1)")
        params = np.array(info.get("sol_params", gu.default_solver_params()), copy=True)
        log = -np.log(e) if e else 0.
        params[1] = log / np.hypot(np.pi, log) if e else 1.
        # Native defaults normally floor the time constant at 2*dt. A much
        # smaller ratio stiffens the spring and can inject energy discretely
        # even with that floor. Bound the effective spring timescale instead.
        if e:
            params[0] = max(params[0], 2. * substep_dt / params[1])
        info["sol_params"] = params


def _plane_info(geom, scale):
    from genesis.utils.mesh import create_plane

    _, mesh = create_plane(plane_size=tuple(x * scale if x else 1000. for x in geom.geometry.size))
    return dict(type=gs.GEOM_TYPE.PLANE, data=np.array([0., 0., 1.]),
                mesh=gs.Mesh.from_trimesh(mesh, surface=gs.surfaces.Collision()), contype=1, conaffinity=1,
                pos=np.asarray(geom.origin.position) * scale, quat=np.asarray(geom.origin.quat))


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
                if geom is collider:
                    info["mesh"].metadata["unienv_collision"] = f"{ir.root}/{geom.name}"
                    _apply_contact(info, geom.contact, f"{name}/{ir.root}/{geom.name}", scene.options.sim.dt / scene.options.sim.substeps)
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


def add_rigid(scene, morph, name, ir, sampled_friction=()):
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
    sampled_links = {target.rsplit("/", 1)[0] for target in sampled_friction}
    authored = {link.name: link.collisions for link in ir.links}
    mjcf_source = ir.provenance is not None and ir.provenance.source_format == "mjcf"

    def use_hull(geom):
        # MJCF's collision mesh represents a convex hull. A different native
        # cooker must not silently decompose/decimate that hull instead.
        return isinstance(geom.geometry, Mesh) and (
            geom.mesh_approximation == "convex_hull" or (mjcf_source and geom.mesh_approximation is None))

    settings = {link: geoms for link, geoms in authored.items() if link in sampled_links or any(
        geom.contact.friction is not None or geom.contact.restitution is not None or geom.contact.backends.get("genesis")
        or isinstance(geom.geometry, Plane) or use_hull(geom) for geom in geoms)}
    planes = [(link, geom) for link, geoms in settings.items() for geom in geoms if isinstance(geom.geometry, Plane)]
    if planes and (not morph.fixed or len(ir.links) != 1 or ir.joints):
        raise ValueError(f"Genesis {name}: an analytic plane requires a standalone fixed link")

    class Description(RigidEntityDescription):
        def _parse_scene(self, morph, resolution):
            links, infos, geoms, _ = super()._parse_scene(morph, resolution)
            for i, (link, group) in enumerate(zip(links, infos)):
                if link["name"] == alias:
                    link["name"] = ir.root
                link_name = link["name"]
                if link_name in settings:
                    cols = [g for g in geoms[i] if g["contype"] or g["conaffinity"]]
                    from_assets = settings[link_name]
                    if len(from_assets) == 1 and isinstance(from_assets[0].geometry, Plane):
                        # Keep the authored visual (including textures) from the
                        # URDF parser, replacing only its meshed plane collider.
                        cols = [_plane_info(from_assets[0], morph.scale)]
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
                            raise ValueError(f"Genesis {name}/{link_name}: cannot map named collision sources "
                                             f"{names!r} to {list(by_name)!r}")
                        ordered = [by_name[n] for n in names]
                    if not cols:
                        raise ValueError(f"Genesis {name}/{link_name}: cannot map contact settings to native collisions")
                    for info, geom in zip(cols, ordered, strict=True):
                        if isinstance(geom.geometry, Plane) and info["type"] != gs.GEOM_TYPE.PLANE:
                            analytic = _plane_info(geom, morph.scale)
                            info.clear()
                            info.update(analytic)
                        if use_hull(geom):
                            info.update(convexify=True, decimate=False, decompose_error_threshold=float("inf"))
                        target = f"{link_name}/{geom.name}"
                        info["mesh"].metadata["unienv_collision"] = target
                        _apply_contact(info, geom.contact, f"{name}/{target}", scene.options.sim.dt / scene.options.sim.substeps)
                if link_name in replacements:
                    infos[i] = group = replacements[link_name]
                if replacements:
                    link["invweight"] = np.full(2, -1.0)
                for info in group:
                    if replacements:
                        info["dofs_invweight"] = np.full(info["n_dofs"], -1.0)
                    joint = joints.get(info["name"])
                    if joint is not None and joint.name not in special:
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
                    if key is not None and key not in sampled_friction:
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

    solver = scene.rigid_solver
    desc = Description.resolve([morph], gs.materials.Rigid(), gs.surfaces.Default(vis_mode="visual"),
                               solver._options, solver._enable_mujoco_compatibility, name=name)
    for link in desc.links:
        link.contact_exclusions.extend(sorted(excluded[link.name]))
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
