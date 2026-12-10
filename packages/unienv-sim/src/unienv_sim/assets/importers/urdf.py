"""URDF import with SI units and source-located diagnostics."""

from collections import defaultdict
from dataclasses import replace
from math import cos, isfinite, pi, sin
import os
from pathlib import Path
import re
from urllib.parse import unquote
from xml.parsers.expat import ExpatError

import numpy as np

from ...scene.spec import Pose
from ..convert import AssetError, native_exception
from ..ir import (AssetIR, Box, Capsule, CollisionGeom, Cylinder, Inertial, Joint, JointCoupling,
                  JointLimits, Link, Mesh, PBRMaterial, Plane, SCALAR_JOINT_TYPES, Sphere, VisualGeom)
from .primitives import Findings, Location, compose_pose, name_for, read_xml, rotation, solid_mesh, tensor_components, vec


_SPRING_TAGS = {"springStiffness": "stiffness", "springReference": "springref"}


class _InvalidElement(ValueError):
    """Abandon only the current element after recording an error."""


class URDFImporter:
    formats = ("urdf",)
    version = "8"  # typed numeric separators, optional URDF-axis glTF

    def load(self, path: Path, *, mesh_axes_in_urdf=False):
        reader = _Reader(path)
        reader.mesh_axes_in_urdf = mesh_axes_in_urdf
        try:
            return reader.load()
        except AssetError:
            raise
        except (OSError, ExpatError, ValueError) as exc:
            column = exc.offset + 1 if isinstance(exc, ExpatError) else None
            reader.add("error", "URDF_READ_ERROR", "could not read URDF XML", Location("robot", getattr(exc, "lineno", None), column=column),
                       "Check that the file is readable, well-formed XML and is a URDF robot.",
                       native=native_exception("Expat" if isinstance(exc, ExpatError) else "URDF", exc))
            reader.check()
        except Exception as exc:
            reader.add("error", "URDF_CONVERSION_ERROR", f"{type(exc).__name__}: {exc}", Location("robot"),
                       "Report this model and diagnostic to the URDF importer maintainer.", native=native_exception("URDF", exc))
            reader.check()


_XML_DECL = re.compile(rb"""(\xef\xbb\xbf)?([ \t\n\r]*)(<\?xml[ \t\n\r]+version[ \t\n\r]*=[ \t\n\r]*)(['"])([0-9.]+)\4([^?]*\?>)""")


def _read_urdf(path):
    # Narrow repairs for common generator artifacts. No geometry or XML structure is
    # inferred; the repaired input must still pass the same strict parser.
    data = path.read_bytes()
    try:
        root, locations = read_xml(path, data)
        return root, locations, [], None
    except ExpatError as exc:
        first_error = exc
    repaired = data.rstrip(b"\x00")
    changes = ["removed trailing NUL padding"] if repaired != data else []
    match = _XML_DECL.match(repaired)
    if match:
        bom, whitespace, head, quote, version, tail = match.groups()
        if whitespace:
            changes.append("moved the XML declaration before leading whitespace")
        if version == b"0.0":
            changes.append("interpreted the generator's XML version 0.0 as XML 1.0")
            version = b"1.0"
        # Moving the prefix after the declaration preserves the line numbers of elements.
        repaired = (bom or b"") + head + quote + version + quote + tail + whitespace + repaired[match.end():]
    root, locations = read_xml(path, repaired)
    return root, locations, changes, first_error


class _Reader(Findings):
    def load(self):
        root, self.locations, repairs, original_error = _read_urdf(self.path)
        if repairs:
            self.add("warning", "URDF_XML_RECOVERED", "; ".join(repairs),
                     Location("robot", original_error.lineno, column=original_error.offset + 1),
                     "Regenerate the source as well-formed XML 1.0.", native=native_exception("Expat", original_error))
        if root.tag != "robot":
            self.add("error", "URDF_ROOT_INVALID", f"expected <robot>, found <{root.tag}>", self.locations[root],
                     "Expand xacro or supply a standalone URDF with a robot root.")
            self.check()
        self.materials = {}
        self.mesh_mass = {}
        self.warned_package_uri = False
        for e in root.findall("material"):
            try:
                name = self.required(e, "name")
                if name in self.materials:
                    self.invalid(e, f"duplicate material {name!r}", code="DUPLICATE_NAME")
                self.materials[name] = self.material(e, name)
            except _InvalidElement:
                continue
        links = {}
        joints = {}
        couplings = []
        joint_elements = {}
        for e in root:
            try:
                if e.tag == "link":
                    name = self.required(e, "name")
                    if name in links:
                        self.invalid(e, f"duplicate link {name!r}", code="DUPLICATE_NAME")
                    links[name] = self.link(e, name)
                elif e.tag == "joint":
                    name = self.required(e, "name")
                    if name in joints:
                        self.invalid(e, f"duplicate joint {name!r}", code="DUPLICATE_NAME")
                    joints[name] = self.joint(e, name)
                    joint_elements[name] = e
                    mimic = e.find("mimic")
                    if mimic is not None:
                        couplings.append(JointCoupling(name, self.required(mimic, "joint"),
                                                       self.scalar(mimic, "multiplier", 1), self.scalar(mimic, "offset", 0),
                                                       self.source(self.locations[mimic])))
                elif e.tag in ("gazebo", "ros2_control", "transmission"):
                    if e.tag == "gazebo" and len(e) and all(c.tag in _SPRING_TAGS for c in e):
                        continue  # Read the documented Gazebo-to-SDFormat extension below.
                    self.add("info", "URDF_EXTENSION_IGNORED", f"<{e.tag}> is not part of core URDF",
                             self.locations[e], "Configure those simulator or control settings separately.")
                elif e.tag != "material":
                    self.loss("UNSUPPORTED_ELEMENT", e.tag, f"ignored <{e.tag}>", self.locations[e],
                              "Expand macros and move format-specific extensions out of the robot description.")
            except _InvalidElement:
                continue

        for extension in root.findall("gazebo"):
            spring = [c for c in extension if c.tag in _SPRING_TAGS]
            if not spring:
                continue
            j = joints.get(extension.get("reference"))
            if j is None or j.type not in SCALAR_JOINT_TYPES:
                self.loss("URDF_JOINT_SPRING_UNSUPPORTED", "joint_spring",
                          "Gazebo joint spring must reference a scalar joint", self.locations[extension],
                          "Use a revolute, continuous or prismatic joint.")
                continue
            changes = {}
            for c in spring:
                try:
                    value = float(c.text if c.text is not None else c.get("value", ""))
                except ValueError:
                    value = float("nan")
                if not isfinite(value) or (c.tag == "springStiffness" and value < 0.):
                    self.add("error", "JOINT_SPRING_INVALID", "invalid passive joint spring value", self.locations[c],
                             "Use finite springReference and finite nonnegative springStiffness.")
                else:
                    changes[_SPRING_TAGS[c.tag]] = value
            joints[j.name] = replace(j, **changes)

        by_parent = defaultdict(list)
        incoming = set()
        for j in joints.values():
            e = joint_elements[j.name]
            for end in (j.parent, j.child):
                if end not in links:
                    self.add("error", "UNKNOWN_REFERENCE", f"unknown link {end!r}", self.locations[e],
                             "Reference a declared link in the joint's parent and child tags.")
            if j.child in incoming:
                self.add("error", "TREE_MULTIPLE_PARENTS", f"more than one joint has child {j.child!r}", self.locations[e],
                         "Keep one incoming joint per link.")
            incoming.add(j.child)
            by_parent[j.parent].append(j)
        for c in couplings:
            if c.leader not in joints:
                self.add("error", "UNKNOWN_REFERENCE", f"unknown mimic leader {c.leader!r}",
                         self.locations[joint_elements[c.follower].find("mimic")], "Reference a declared joint.")
        roots = [name for name in links if name not in incoming]
        ordered_links, ordered_joints = [], []
        if len(roots) != 1:
            self.add("error", "TREE_ROOT_INVALID", f"expected exactly one root link, found {roots!r}", self.locations[root],
                     "Connect all links in one tree and remove cycles.")
        else:
            stack = [(roots[0], None)]
            seen = set()
            while stack:
                name, j = stack.pop()
                if name in seen or name not in links:
                    continue
                seen.add(name)
                ordered_links.append(links[name])
                if j is not None:
                    ordered_joints.append(j)
                stack.extend((j.child, j) for j in reversed(by_parent[name]))
            if len(seen) != len(links):
                self.add("error", "TREE_DISCONNECTED", f"links unreachable from root: {sorted(links.keys() - seen)!r}",
                         self.locations[root], "Attach disconnected branches and remove cycles.")
        self.check()
        from ..repair import derive_missing_inertia

        fixed = {j.child for j in ordered_joints if j.type == 'fixed'}
        ordered_links = tuple(replace(link, fixed_massless=False)
                              if link.fixed_massless and link.name not in fixed else link for link in ordered_links)
        ir = AssetIR(root.get("name") or self.path.stem, roots[0], ordered_links, tuple(ordered_joints),
                     couplings=tuple(couplings), provenance=self.provenance("urdf", "urdf", URDFImporter.version))
        return self.result(derive_missing_inertia(ir, self))

    def invalid(self, e, message, *, code="URDF_INVALID_ELEMENT"):
        self.add("error", code, message, self.locations[e], "Correct the element using the URDF schema and SI units.")
        raise _InvalidElement

    def required(self, e, attr):
        value = e.get(attr)
        if value is None or not value.strip():
            self.invalid(e, f"missing or empty {attr!r} attribute")
        return value

    def child(self, e, tag):
        child = e.find(tag)
        if child is None:
            self.invalid(e, f"missing <{tag}>")
        return child

    def numbers(self, e, attr, count, default=None):
        text = e.get(attr)
        if text is None and default is not None:
            return default
        try:
            # Commas can separate numbers in a vector, including mixed comma/
            # whitespace lists. Empty fields (and commas in scalars) are errors.
            text = self.required(e, attr)
            groups = text.split(",") if count > 1 else (text,)
            values = tuple(float(token) for group in groups for token in group.split()) if all(
                group.strip() for group in groups) else ()
        except _InvalidElement:
            raise
        except ValueError:
            values = ()
        if len(values) != count or not all(map(isfinite, values)):
            self.invalid(e, f"{attr!r} expects {count} finite number(s); got {text!r}")
        return values

    def scalar(self, e, attr, default=None):
        return self.numbers(e, attr, 1, None if default is None else (float(default),))[0]

    def origin(self, e):
        origin = e.find("origin")
        if origin is None:
            return Pose()
        r, p, y = (a / 2 for a in self.numbers(origin, "rpy", 3, (0., 0., 0.)))
        cr, cp, cy = cos(r), cos(p), cos(y)
        sr, sp, sy = sin(r), sin(p), sin(y)
        return Pose(self.numbers(origin, "xyz", 3, (0., 0., 0.)),
                    (cr*cp*cy+sr*sp*sy, sr*cp*cy-cr*sp*sy, cr*sp*cy+sr*cp*sy, cr*cp*sy-sr*sp*cy))

    def reference(self, e, *, mesh):
        raw = self.required(e, "filename") if mesh else e.get("filename", "")
        if not raw.strip():
            self.loss("TEXTURE_NOT_FOUND", "texture", "empty texture filename; using base color", self.locations[e],
                      "Remove the empty texture element or give it a valid filename.")
            return None
        candidates = []
        if raw.startswith("package://"):
            value = unquote(raw[len("package://"):])
            if value.startswith("/") and not self.warned_package_uri:
                self.add("warning", "URDF_PACKAGE_URI_NORMALIZED", "interpreted package:/// as package://",
                         self.locations[e], "Use package://package_name/path for package-relative URIs.")
                self.warned_package_uri = True
            package, sep, tail = value.lstrip("/").partition("/")
            if package and sep and tail:
                for parent in self.path.parents:
                    if parent.name == package:
                        candidates.append(parent / tail)
                    candidates.append(parent / package / tail)
                    manifest = parent / "package.xml"
                    if manifest.is_file():
                        try:
                            pkg, _ = read_xml(manifest)
                            if (pkg.findtext("name") or "").strip() == package:
                                candidates.append(parent / tail)
                        except (OSError, ValueError, ExpatError):
                            pass
        elif raw.startswith("file://"):
            candidates.append(self.path.parent / unquote(raw[len("file://"):]))
        elif "://" not in raw:
            candidates.append(self.path.parent / raw)
        for candidate in candidates:
            try:
                if candidate.is_file():
                    return os.path.relpath(candidate, self.path.parent)
            except (OSError, ValueError):
                continue
        hint = ("Place the named ROS package in an ancestor or sibling package directory, or fix the URI."
                if raw.startswith("package://") else "Restore the file or fix its path relative to this URDF.")
        if mesh:
            self.add("error", "MESH_NOT_FOUND", f"could not resolve {raw!r}", self.locations[e], hint)
            raise _InvalidElement
        self.loss("TEXTURE_NOT_FOUND", "texture", f"could not resolve {raw!r}; using base color", self.locations[e], hint)
        return None

    def material(self, e, name):
        color = e.find("color")
        texture = e.find("texture")
        rgba = self.numbers(color, "rgba", 4) if color is not None else (1., 1., 1., 1.)
        return PBRMaterial(name, rgba, self.reference(texture, mesh=False) if texture is not None else None,
                           alpha_mode="blend" if rgba[3] < 1 else "opaque", source=self.source(self.locations[e]))

    def geometry(self, e):
        geometry = self.child(e, "geometry")
        if len(geometry) != 1:
            self.invalid(geometry, "expected exactly one geometry shape")
        shape = geometry[0]
        if shape.tag == "mesh":
            scale = self.numbers(shape, "scale", 3, (1., 1., 1.))
            if not all(scale):
                self.invalid(shape, "mesh scale must be nonzero")
            path = self.reference(shape, mesh=True)
            if Path(path).suffix.lower() not in (".glb", ".obj", ".stl", ".dae", ".gltf", ".ply"):
                self.invalid(shape, f"unsupported mesh format: {path!r}", code="URDF_MESH_FORMAT_UNSUPPORTED")
            # Core mesh readers apply glTF Y-up -> Z-up before the inverse
            # reference and scale. Cancel that basis change for GLBs authored
            # in their attachment's URDF axes, including non-uniform scales.
            reference = (Pose(quat=(2**-.5, 2**-.5, 0., 0.)) if self.mesh_axes_in_urdf
                         and Path(path).suffix.lower() in (".glb", ".gltf") else Pose())
            return Mesh(path, scale, reference)
        if shape.tag == "box":
            size = self.numbers(shape, "size", 3)
            if min(size) < 0:
                self.invalid(shape, "box extents cannot be negative")
            return self.degenerate(shape) if not all(size) else Box(size)
        if shape.tag in ("sphere", "cylinder", "capsule"):
            radius = self.scalar(shape, "radius")
            length = 1. if shape.tag == "sphere" else self.scalar(shape, "length")
            if radius < 0 or length < 0:
                self.invalid(shape, "primitive dimensions cannot be negative")
            if not radius or (not length and shape.tag == "cylinder"):
                return self.degenerate(shape)
            if shape.tag == "sphere":
                return Sphere(radius)
            return (Cylinder if shape.tag == "cylinder" else Capsule)(radius, length)
        if shape.tag == "plane":  # used by Bullet's extended URDF dialect
            return Plane()
        self.invalid(shape, f"unsupported geometry <{shape.tag}>", code="UNSUPPORTED_ELEMENT")

    def degenerate(self, shape):
        self.loss("URDF_GEOMETRY_DEGENERATE", "geometry", f"dropped zero-volume <{shape.tag}> primitive",
                  self.locations[shape], "Remove placeholder geometry or use nonzero dimensions.")
        return None

    def plane_rotation(self, e):
        shape = e.find("geometry/plane")
        normal = np.asarray(self.numbers(shape, "normal", 3, (0., 0., 1.)))
        scale = np.abs(normal).max()
        if not scale:
            self.invalid(shape, "plane normal must be nonzero")
        normal /= scale
        normal /= np.linalg.norm(normal)
        q = np.array((1 + normal[2], -normal[1], normal[0], 0.))
        return Pose(quat=vec(q / np.linalg.norm(q)) if np.any(q) else (0., 1., 0., 0.))

    def link(self, e, name):
        visuals, collisions = [], []
        for tag, out in (("visual", visuals), ("collision", collisions)):
            elements = e.findall(tag)
            authored = {item.get("name") for item in elements if item.get("name")}
            seen = set()
            for index, item in enumerate(elements, 1):
                try:
                    geom = self.geometry(item)
                    if geom is None:
                        continue
                    pose = self.origin(item)
                    if isinstance(geom, Plane):
                        pose = compose_pose(pose, self.plane_rotation(item))
                    geom_name = item.get("name")
                    if geom_name in seen:
                        self.add("warning", "URDF_GEOM_RENAMED", f"duplicate {tag} name {geom_name!r}; assigning a unique name",
                                 self.locations[item], "Use unique names for geometries on each link.")
                        geom_name = None
                    if not geom_name:
                        geom_name = name_for(f"{name}_{tag}_{index}", authored)
                    seen.add(geom_name)
                    if tag == "collision":
                        out.append(CollisionGeom(geom_name, geom, pose, source=self.source(self.locations[item])))
                        continue
                    m = item.find("material")
                    material = None
                    if m is not None:
                        mat_name = m.get("name", "")
                        if mat_name in self.materials:
                            material = self.materials[mat_name]
                        elif len(m):
                            material = self.material(m, mat_name)
                            if mat_name:
                                self.materials[mat_name] = material
                        else:
                            self.loss("URDF_MATERIAL_NOT_FOUND", "material", f"unknown material {mat_name!r}; using mesh or default material",
                                      self.locations[m], "Define the material at robot level or provide inline color/texture.")
                    out.append(VisualGeom(geom_name, geom, pose, material, self.source(self.locations[item])))
                except _InvalidElement:
                    continue
        inertia = e.find("inertial")
        fixed_massless = False
        if inertia is None:
            inertial = self.compute_inertial(e, collisions)
        else:
            try:
                mass = self.scalar(self.child(inertia, "mass"), "value")
                box = self.child(inertia, "inertia")
                xx, yy, zz, xy, xz, yz = (self.scalar(box, a) for a in ("ixx", "iyy", "izz", "ixy", "ixz", "iyz"))
                origin = self.origin(inertia)
                R = rotation(origin.quat)
                I = R @ [[xx, xy, xz], [xy, yy, yz], [xz, yz, zz]] @ R.T
                if mass == 0 and not np.any(I):
                    self.add("info", "URDF_MASSLESS_INERTIAL", "found explicit zero mass and tensor",
                             self.locations[inertia], "Only fixed-joint children stay explicitly massless.")
                    inertial = None
                    fixed_massless = True
                else:
                    inertial = Inertial(mass, origin.position, tensor_components(I))
            except _InvalidElement:
                inertial = None
        return Link(name, inertial, tuple(visuals), tuple(collisions), self.source(self.locations[e]),
                    fixed_massless=fixed_massless)

    def joint(self, e, name):
        kind = self.required(e, "type")
        if kind not in {"revolute", "continuous", "prismatic", "fixed", "floating", "planar", "spherical"}:
            self.invalid(e, f"unknown joint type {kind!r}")
        parent = self.required(self.child(e, "parent"), "link")
        child = self.required(self.child(e, "child"), "link")
        axis = e.find("axis")
        direction = (1., 0., 0.) if axis is None else self.numbers(axis, "xyz", 3, (1., 0., 0.))
        scale = max(map(abs, direction))
        if not scale:
            if kind not in ("fixed", "floating", "spherical"):
                self.invalid(axis, "joint axis must be nonzero", code="JOINT_AXIS_INVALID")
            self.add("info", "URDF_UNUSED_AXIS_IGNORED", f"ignored zero axis on {kind} joint", self.locations[axis],
                     "Omit the axis for joints that do not use it.")
            direction = (1., 0., 0.)
        else:
            normalized = np.asarray(direction) / scale
            direction = vec(normalized / np.linalg.norm(normalized))
        limit = e.find("limit")
        limits = None
        if limit is not None and kind not in ("fixed", "floating"):
            lower, upper = ((-float("inf"), float("inf")) if kind in ("continuous", "planar", "spherical") else
                            (self.scalar(limit, "lower", 0), self.scalar(limit, "upper", 0)))
            if lower > upper:
                self.loss("JOINT_LIMIT_INVERTED", "joint_limits", "swapped inverted lower and upper limits", self.locations[limit],
                          "Correct the lower and upper limit values.", action="approximated")
                lower, upper = upper, lower
            effort = self.scalar(limit, "effort") if "effort" in limit.attrib else None
            velocity = self.scalar(limit, "velocity") if "velocity" in limit.attrib else None
            limits = JointLimits(lower, upper, effort, velocity)
        elif kind in ("revolute", "prismatic"):
            self.loss("URDF_LIMIT_MISSING", "joint_limits", "missing <limit>; leaving joint unbounded", self.locations[e],
                      "Provide position, effort and velocity limits for the joint.")
        dyn = e.find("dynamics")
        damping = self.scalar(dyn, "damping", 0) if dyn is not None else 0.
        friction = self.scalar(dyn, "friction", 0) if dyn is not None else 0.
        return Joint(name, kind, parent, child, self.origin(e), direction, limits, damping, friction,
                     source=self.source(self.locations[e]))

    def compute_inertial(self, e, collisions):
        parts = []
        approximated = False
        for geom in collisions:
            shape = geom.geometry
            try:
                if isinstance(shape, Mesh):
                    if shape not in self.mesh_mass:
                        self.mesh_mass[shape] = mesh_properties(self.path.parent / shape.path, shape.scale, shape.reference)
                    mass, com, inertia, hull, changed = self.mesh_mass[shape]
                    approximated |= hull
                    if changed:
                        self.loss("COLLISION_INERTIA_WINDING_REPAIRED", "derived_inertia", f"{geom.name!r}: {changed}",
                                  self.locations[e], "Provide a closed, consistently wound collision mesh.", action="approximated")
                elif isinstance(shape, Plane):
                    continue  # An infinite surface supplies no volume to integrate.
                else:
                    mass, inertia = primitive_properties(shape)
                    com = (0., 0., 0.)
                if not (isfinite(mass) and mass > 0 and np.isfinite(inertia).all() and np.isfinite(com).all()):
                    raise ValueError("collision volume does not give finite, positive mass properties")
                R = rotation(geom.origin.quat)
                parts.append((mass, R @ com + geom.origin.position, R @ inertia @ R.T))
            except Exception as exc:  # trimesh and its optional loaders raise format-specific errors
                ref = f" from {str(self.path.parent / shape.path)!r}" if isinstance(shape, Mesh) else ""
                self.loss("URDF_INERTIA_GEOMETRY_SKIPPED", "inertia", f"could not integrate {geom.name!r}{ref}",
                          Location(geom.source.element_path, geom.source.line, geom.source.file, geom.source.column),
                          "Provide an explicit inertial or a closed, nondegenerate collision mesh.",
                          native=native_exception("trimesh" if isinstance(shape, Mesh) else "URDF geometry", exc))
        hint = "Add an explicit <inertial> block to control the dynamics."
        if not parts:
            self.add("warning", "URDF_MISSING_INERTIAL", "no <inertial> or usable collision volume; link is massless",
                     self.locations[e], hint)
            return None
        self.loss("URDF_MISSING_INERTIAL", "inertia_inferred",
                  "no <inertial>; computed from collision volumes at 1000 kg/m³"
                  + (" (convex hull for non-volume meshes)" if approximated else ""),
                  self.locations[e], hint, action="approximated")
        mass = sum(m for m, _, _ in parts)
        com = sum(m * c for m, c, _ in parts) / mass
        inertia = np.zeros((3, 3))
        for m, c, I in parts:
            delta = c - com
            inertia += I + m * (np.dot(delta, delta) * np.eye(3) - np.outer(delta, delta))
        return Inertial(mass, vec(com), tensor_components(inertia), "computed")


def primitive_properties(shape):
    density = 1000.
    if isinstance(shape, Box):
        a, b, c = shape.size
        mass = a*b*c*density
        diagonal = (mass*(b*b+c*c)/12, mass*(a*a+c*c)/12, mass*(a*a+b*b)/12)
    elif isinstance(shape, Sphere):
        r = shape.radius
        mass = density * (4/3) * pi * r**3
        diagonal = (0.4 * mass * r*r,) * 3
    else:
        r, l = shape.radius, shape.length
        mass = density * pi*r*r*l
        cross = mass * (3*r*r+l*l) / 12
        axial = mass * r*r / 2
        if isinstance(shape, Capsule):
            cap_mass = density * (4/3) * pi * r**3
            axial += 0.4 * cap_mass * r*r
            cross += cap_mass * (0.4*r*r + l*l/4 + 3*l*r/8)
            mass += cap_mass
        diagonal = (cross, cross, axial)
    return mass, np.diag(diagonal)


def mesh_properties(path, scale, reference=Pose()):
    import trimesh

    # Scene transforms (including instances) must be applied before computing inertia.
    mesh = trimesh.load_scene(path, process=False).to_mesh()
    if path.suffix.lower() in (".gltf", ".glb"):
        mesh.apply_transform(np.array([[1, 0, 0, 0], [0, 0, -1, 0], [0, 1, 0, 0], [0, 0, 0, 1]]))
    if reference != Pose():
        R = rotation(reference.quat).T
        transform = np.eye(4)
        transform[:3, :3] = R
        transform[:3, 3] = -R @ reference.position
        mesh.apply_transform(transform)
    mesh.apply_scale(scale)
    # Weld STL triangle soup / OBJ UV seams without changing authored winding.
    mesh.merge_vertices(merge_tex=True, merge_norm=True)
    return mesh_volume_properties(mesh)


def mesh_volume_properties(mesh):
    solid, hull, changed = solid_mesh(mesh)
    if solid is None:
        return 0., np.zeros(3), np.zeros((3, 3)), hull, changed
    props = solid.mass_properties
    return float(props.volume * 1000), props.center_mass, props.inertia * 1000, hull, changed
