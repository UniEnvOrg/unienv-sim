"""URDF tree with glTF visual and triangle-mesh collision assets."""
from __future__ import annotations

import math
from xml.etree import ElementTree as ET


from ...scene.spec import Pose
from .._export_quality import quality_export
from ...state.kinematics import joint_motion_pose
from .._kinematics import compose, rotation
from ..convert import AssetError
from ..ir import Box, Cylinder, MINIMAL_LINK_INERTIAL, Mesh, Sphere
from .primitives import Output
from ._mesh import collision_mesh, visual_glb


class URDFExporter:
    target = "urdf+glb"
    version = "12"  # retain only referenced inline collision mesh indices

    @quality_export
    def export(self, ir, out_dir, *, role=None, proxy_visuals=False):
        out = Output(ir, out_dir, role, proxy_visuals, self.target)
        out.require_supported_drives()
        out.report_equality_tuning_loss()
        try:
            path = write(out)
        except AssetError:
            raise
        except Exception as exc:
            raise out.fail("URDF_EXPORT", exc) from exc
        return out.result(path)


def numbers(values):
    return " ".join(format(float(v), ".17g") for v in values)


def origin(node, pose):
    r = rotation(pose.quat)
    c = math.hypot(r[0, 0], r[1, 0])
    pitch = math.atan2(-r[2, 0], c)
    # Near pitch ±pi/2 the independent roll/yaw formulas divide the
    # information between nearly-zero matrix entries and lose precision.
    # Holding yaw at zero preserves the observable rotation at the pole.
    roll, yaw = ((math.atan2(r[2, 1], r[2, 2]), math.atan2(r[1, 0], r[0, 0])) if c > 1e-8
                 else (math.atan2(-r[1, 2], r[1, 1]), 0.))
    ET.SubElement(node, "origin", xyz=numbers(pose.position), rpy=numbers((roll, pitch, yaw)))


def write(out):
    ir = out.ir
    xml = ET.Element("robot", name=ir.name)
    for link in ir.links:
        top = ET.SubElement(xml, "link", name=link.name)
        if out.physics and link.gravity_compensation:
            out.loss("gravity_compensation", link.name, "URDF has no body gravity compensation")
        if out.physics and (link.inertial or link.collisions or link.fixed_massless):
            inertial = ET.SubElement(top, "inertial")
            authored = MINIMAL_LINK_INERTIAL if link.fixed_massless else link.inertial
            if link.fixed_massless:
                out.loss("inertia", link.name, "authored the common floor for an explicitly massless fixed link", "approximated")
            origin(inertial, Pose(authored.com) if authored else Pose())
            ET.SubElement(inertial, "mass", value=str(authored.mass if authored else 0.))
            ET.SubElement(inertial, "inertia", dict(zip(("ixx", "iyy", "izz", "ixy", "ixz", "iyz"),
                                                       map(str, authored.inertia if authored else (0.,)*6))))
        if out.visual:
            for geom in link.visuals:
                vis = ET.SubElement(top, "visual", name=geom.name)
                origin(vis, geom.origin)
                path = out.resource(".glb")
                path.write_bytes(visual_glb(out, geom))
                ET.SubElement(ET.SubElement(vis, "geometry"), "mesh", filename=path.relative_to(out.root).as_posix())
        if out.physics:
            for geom in link.collisions:
                col = ET.SubElement(top, "collision", name=geom.name)
                origin(col, geom.origin)
                g = ET.SubElement(col, "geometry")
                shape = geom.geometry
                if isinstance(shape, Box):
                    ET.SubElement(g, "box", size=numbers(shape.size))
                elif isinstance(shape, Sphere):
                    ET.SubElement(g, "sphere", radius=str(shape.radius))
                elif isinstance(shape, Cylinder):
                    ET.SubElement(g, "cylinder", radius=str(shape.radius), length=str(shape.length))
                else:
                    path = out.resource(".obj")
                    mesh = collision_mesh(out, shape)
                    path.write_text(mesh.export(file_type="obj", include_texture=False), encoding="utf-8")
                    ET.SubElement(g, "mesh", filename=path.relative_to(out.root).as_posix())
                    if not isinstance(shape, Mesh):
                        out.loss("collision_geometry", geom.name, "primitive tessellated as a mesh", "approximated")
                if geom.mesh_approximation:
                    out.loss("mesh_collision", geom.name, f"URDF cannot require {geom.mesh_approximation}; backend chooses mesh cooking")
                if geom.contact.friction is not None or geom.contact.restitution is not None or geom.contact.backends:
                    out.loss("contact_parameters", geom.name, "not representable in standard URDF")
    for frame in ir.frames:
        if out.physics:
            out.loss("frame", frame.name, "URDF has no non-link frames")
        else:
            out.loss("render_frame_projection", frame.name, "mount pose supplied by canonical state", "approximated")
    if out.physics:
        for c in ir.loop_closures:
            out.loss("loop_closure", c.name, "URDF requires a tree")
        for t in ir.tendons:
            out.loss("tendon", t.name, "URDF has no tendons")
        for a in ir.actuators:
            out.loss("actuator", a.name, "URDF does not encode actuator type, gains or control limits")
        cf = ir.collision_filter
        if cf.exclude_pairs or cf.group_exclusions or cf.groups or cf.parent_child_collisions or any(
            geom.groups for link in ir.links for geom in link.collisions
        ):
            out.loss("collision_filter", ir.name, "URDF has no collision filtering")
    couplings = {c.follower: c for c in ir.couplings}
    link_names = {link.name for link in ir.links}
    joint_names = {j.name for j in ir.joints}

    def unique(names, candidate):
        while candidate in names:
            candidate += "_"
        names.add(candidate)
        return candidate

    changed_slices = []
    for j in ir.joints:
        if out.physics and j.actuator_gravity_compensation:
            out.loss("actuator_gravity_compensation", j.name, "URDF has no actuator-routed gravity compensation")
        if j.type != "fixed" and changed_slices:
            out.loss("joint_layout" if out.physics else "render_joint_projection", j.name,
                     "joint slices shifted after spherical joints encoded as floating: "
                     + ", ".join(changed_slices), "approximated")
        kind = j.type
        if kind == "spherical":
            out.loss("joint_type" if out.physics else "render_joint_projection", j.name,
                     "spherical represented by floating, adding translation DOFs", "approximated")
            kind = "floating"
            changed_slices.append(j.name)
            out.loss("joint_layout" if out.physics else "render_joint_projection", j.name,
                     "floating representation adds three position/velocity coordinates", "approximated")
        frame = j.origin
        scalar = kind in ("revolute", "continuous", "prismatic")
        if scalar and j.default_position != 0:
            frame = compose(frame, joint_motion_pose(j, 0.))
            if out.physics:
                out.loss("joint_default", j.name, "encoded origin at q=0; URDF cannot set nonzero startup coordinate")
            else:
                out.loss("render_joint_projection", j.name, "startup pose is supplied by canonical state", "approximated")
        limits = j.limits
        if kind == "revolute" and (limits is None or not all(math.isfinite(x) for x in (limits.lower, limits.upper))):
            kind = "continuous"
            if limits and any(math.isfinite(x) for x in (limits.lower, limits.upper)):
                out.loss("joint_limits", j.name, "one-sided angular limit omitted")
        child = j.child
        pivot = getattr(j, "pivot", (0.,)*3)
        if j.type in ("revolute", "continuous", "spherical") and any(pivot):
            child = unique(link_names, f"{j.child}__pivot")
            ET.SubElement(xml, "link", name=child)
            frame = compose(frame, Pose(pivot))
            fix_name = unique(joint_names, f"{j.name}__pivot_offset")
            fix = ET.SubElement(xml, "joint", name=fix_name, type="fixed")
            ET.SubElement(fix, "parent", link=child)
            ET.SubElement(fix, "child", link=j.child)
            origin(fix, Pose(tuple(-v for v in pivot)))
            out.loss("joint_pivot", j.name, "auxiliary fixed link keeps the original child frame", "approximated")
            out.loss("body", child, f"auxiliary pivot body for {j.name!r}", "approximated")
            out.loss("joint_pivot_helper", fix_name, f"auxiliary fixed pivot offset for {j.name!r}", "approximated")
        top = ET.SubElement(xml, "joint", name=j.name, type=kind)
        ET.SubElement(top, "parent", link=j.parent)
        ET.SubElement(top, "child", link=child)
        origin(top, frame)
        if scalar or kind == "planar":
            ET.SubElement(top, "axis", xyz=numbers(j.axis))
        if scalar:
            if limits or kind in ("prismatic", "revolute"):
                kwargs = {}
                for attr in ("lower", "upper"):
                    if kind != "continuous":
                        value = getattr(limits, attr, None)
                        if value is None or not math.isfinite(value):
                            value = -1e10 if attr == "lower" else 1e10
                            out.loss("joint_limits", j.name, "missing prismatic bound replaced by far finite bound", "approximated")
                        kwargs[attr] = str(value)
                for attr in ("effort", "velocity"):
                    value = getattr(limits, attr, None) if out.physics else None
                    if value is None or not math.isfinite(value):
                        value = 1e10
                        if out.physics:
                            out.loss("unbounded_drive_transport", j.name,
                                     f"URDF requires a finite {attr} limit; used a large bound", "approximated")
                    kwargs[attr] = str(value)
                ET.SubElement(top, "limit", **kwargs)
            if out.physics and (j.damping or j.friction):
                ET.SubElement(top, "dynamics", damping=str(j.damping), friction=str(j.friction))
            if out.physics and (j.stiffness or j.springref):
                # Plain URDF consumers can ignore this documented Gazebo extension.
                extension = ET.SubElement(xml, "gazebo", reference=j.name)
                ET.SubElement(extension, "springStiffness").text = str(j.stiffness)
                ET.SubElement(extension, "springReference").text = str(j.springref)
            if j.name in couplings:
                c = couplings[j.name]
                if c.leader:
                    ET.SubElement(top, "mimic", joint=c.leader, multiplier=str(c.multiplier), offset=str(c.offset))
                else:
                    out.loss("joint_coupling", j.name, "URDF mimic requires a leader joint")
        elif j.name in couplings:
            out.loss("joint_coupling", j.name, "URDF mimic requires a scalar follower joint")
        if out.physics and j.armature:
            out.loss("joint_armature", j.name, "no standard URDF armature")
        if out.physics and not scalar and (j.damping or j.friction):
            out.loss("joint_dynamics", j.name, "damping/friction on non-scalar joints not encoded")
    ET.indent(xml, space="  ")
    path = out.path("asset.urdf")
    ET.ElementTree(xml).write(path, encoding="utf-8", xml_declaration=True)
    ET.parse(path)
    return path
