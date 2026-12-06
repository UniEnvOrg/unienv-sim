"""Structured overrides on top of an imported asset, like Genesis's surface / material objects.

An ``AssetOverrides`` patches the IR after import: every field left ``None`` keeps the imported
value. Targets are addressed by name or by a regular expression (a key starting with ``"re:"``),
e.g. ``links={"re:finger_.*": LinkOverride(friction=1.2)}``. Overrides are plain data: they
serialize to and from JSON with the rest of the SceneSpec.

Scalar physical properties may be distributions (``Value[...]``); those are sampled per
environment by the core like any SceneSpec field and applied through the world's components
(e.g. ``BodyProperties``) at the spec's ``resample_on`` time. Structural overrides (geometry,
joint types, added frames) are build-time only.
"""

from __future__ import annotations

from dataclasses import dataclass, field, fields, replace
from math import cos, isfinite, sin
import re
from typing import Any, Dict, Mapping, Optional, Sequence, Tuple

from ..scene.dist import Dist, Value
from ..scene.spec import Pose, Vec3
from .convert import Diagnostic
from .ir import (Actuator, AssetIR, Box, Capsule, CollisionFilter, Cylinder, Ellipsoid, Frame,
                 Geometry, Inertial, JointLimits, Mesh, PBRMaterial, Plane, Sphere)


@dataclass
class MaterialOverride:
    """Patch of a ``PBRMaterial``; ``None`` keeps the imported value. Texture fields take file paths
    (or a ``Choice`` of paths for per-environment textures)."""
    base_color: Optional[Value[Tuple[float, float, float, float]]] = None
    base_color_texture: Optional[Value[str]] = None
    metallic: Optional[Value[float]] = None
    roughness: Optional[Value[float]] = None
    metallic_roughness_texture: Optional[Value[str]] = None
    normal_texture: Optional[Value[str]] = None
    occlusion_texture: Optional[Value[str]] = None
    emissive: Optional[Value[Tuple[float, float, float]]] = None
    emissive_texture: Optional[Value[str]] = None
    metallic_texture: Optional[Value[str]] = None
    roughness_texture: Optional[Value[str]] = None
    opacity_texture: Optional[Value[str]] = None


@dataclass
class LinkOverride:
    mass: Optional[Value[float]] = None
    com: Optional[Vec3] = None
    #: (ixx, iyy, izz, ixy, ixz, iyz); ``None`` keeps it (scaled with mass when only mass changes).
    inertia: Optional[Tuple[float, float, float, float, float, float]] = None
    #: Applied to every collision geom of the link.
    friction: Optional[Value[float]] = None
    restitution: Optional[Value[float]] = None
    #: Applied to every visual geom of the link.
    material: Optional[MaterialOverride] = None


@dataclass
class GeomOverride:
    """Patch of one visual or collision geom, addressed as ``"link/geom"`` (or ``"re:..."``)."""
    geometry: Optional[Geometry] = None
    origin: Optional[Pose] = None
    material: Optional[MaterialOverride] = None
    friction: Optional[Value[float]] = None
    restitution: Optional[Value[float]] = None
    groups: Optional[Tuple[str, ...]] = None
    enabled: Optional[bool] = None


@dataclass
class JointOverride:
    limits: Optional[JointLimits] = None
    damping: Optional[Value[float]] = None
    friction: Optional[Value[float]] = None
    armature: Optional[Value[float]] = None
    default_position: Optional[Value[float]] = None


@dataclass
class ActuatorOverride:
    """Patch of the actuator on a joint (addressed by joint name); created if the joint has none
    and ``kind`` is given."""
    kind: Optional[str] = None
    kp: Optional[Value[float]] = None
    kd: Optional[Value[float]] = None
    effort_limit: Optional[float] = None
    velocity_limit: Optional[float] = None
    ctrl_range: Optional[Tuple[float, float]] = None


@dataclass
class AssetOverrides:
    links: Mapping[str, LinkOverride] = field(default_factory=dict)
    geoms: Mapping[str, GeomOverride] = field(default_factory=dict)
    joints: Mapping[str, JointOverride] = field(default_factory=dict)
    actuators: Mapping[str, ActuatorOverride] = field(default_factory=dict)
    #: Frames to add (TCPs, camera mounts).
    add_frames: Sequence[Frame] = ()
    #: Merged into the imported filter (groups extended, pairs added).
    collision_filter: Optional[CollisionFilter] = None
    #: Uniform scale of the whole asset.
    scale: Optional[float] = None

    def to_dict(self) -> Dict[str, Any]:
        """JSON-safe patch, using the same distribution and geometry tags as SceneSpec."""
        from ..scene._codec import encode

        return encode(self)

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "AssetOverrides":
        from ..scene._codec import decode

        return decode(data, cls)


def _static(patch, *exclude):
    return {f.name: value for f in fields(patch)
            if f.name not in exclude and (value := getattr(patch, f.name)) is not None and not isinstance(value, Dist)}


def _material(material, patch):
    values = _static(patch)
    return replace(material or PBRMaterial(), **values) if values else material


def _patterns(mapping, targets, namespace, warn):
    by_name = {name: [] for name in targets}
    # Broader rules run first; exact names win, independent of JSON key order.
    for key in sorted(mapping, key=lambda key: (not key.startswith("re:"), key)):
        if key.startswith("re:"):
            try:
                pattern = re.compile(key[3:])
            except re.error as exc:
                warn("OVERRIDE_INVALID_PATTERN", f"invalid regex {key!r}: {exc}", namespace, key,
                     "Use a valid regular expression or an exact name.")
                continue
            matched = [name for name in by_name if pattern.fullmatch(name)]
        else:
            matched = [key] if key in by_name else []
        if not matched:
            warn("OVERRIDE_NO_MATCH", f"override {key!r} matched nothing", namespace, key,
                 "Use an existing name or a regex that fully matches at least one name.")
        for name in matched:
            by_name[name].append(mapping[key])
    return by_name


def apply_overrides(ir: AssetIR, overrides: AssetOverrides) -> Tuple[AssetIR, Tuple[Diagnostic, ...]]:
    """Apply static patches without mutating the imported IR or authored overrides.

    Whole-asset scaling runs first; patch values are then in the scaled asset's
    units. Regex rules use full matches and run in lexical order, then exact
    keys. Geometry rules override link-wide visual/contact defaults. Dynamic
    fields stay unapplied for the core's per-environment sampler.
    """
    from .importers._common import name_for

    diagnostics = []
    path = ir.provenance.source_path if ir.provenance else None

    def warn(code, message, namespace, name, hint):
        diagnostics.append(Diagnostic("warning", code, message, path,
                                      element=f"overrides/{namespace}[{name!r}]", hint=hint))

    scale = overrides.scale
    if scale is not None and scale != 1:
        if not isfinite(scale) or scale <= 0:
            warn("OVERRIDE_INVALID_SCALE", "uniform scale must be finite and positive; kept authored scale",
                 "scale", scale, "Specify a positive scale factor.")
        else:
            ir = _scaled(ir, scale)
            if ir.deformable_rest:
                warn("OVERRIDE_DEFORMABLE_UNSCALED", "external deformable rest file is unchanged", "scale", scale,
                     "Scale the external rest asset explicitly.")
    link_rules = _patterns(overrides.links, (l.name for l in ir.links), "links", warn)
    joint_rules = _patterns(overrides.joints, (j.name for j in ir.joints), "joints", warn)
    drive_rules = _patterns(overrides.actuators, (j.name for j in ir.joints), "actuators", warn)
    geom_rules = _patterns(overrides.geoms, (f"{l.name}/{g.name}" for l in ir.links
                                            for g in (*l.visuals, *l.collisions)), "geoms", warn)
    links = []
    for link in ir.links:
        old = link.inertial
        inertial_patch = {}
        contact = {}
        material = []
        for patch in link_rules[link.name]:
            static = _static(patch, "material", "restitution", "friction")
            inertial_patch.update(static)
            contact.update({k: v for k, v in _static(patch).items() if k in ("friction", "restitution")})
            if patch.material is not None:
                material.append(patch.material)
        if inertial_patch:
            if old is None and not {"mass", "inertia"} <= inertial_patch.keys():
                warn("OVERRIDE_INERTIAL_INCOMPLETE", "cannot patch a massless link without both mass and inertia",
                     "links", link.name, "Supply both mass and a physical inertia tensor.")
            elif old is None:
                old = Inertial(**inertial_patch)
            else:
                if "mass" in inertial_patch and "inertia" not in inertial_patch and old.mass > 0:
                    inertial_patch["inertia"] = tuple(v * inertial_patch["mass"] / old.mass for v in old.inertia)
                old = replace(old, **inertial_patch)
        visuals, collisions = [], []
        for kind, geoms, out in (("visual", link.visuals, visuals), ("collision", link.collisions, collisions)):
            for geom in geoms:
                key = f"{link.name}/{geom.name}"
                props = {}
                local_contact = dict(contact)
                enabled = True
                if kind == "visual":
                    props["material"] = geom.material
                    for patch in material:
                        props["material"] = _material(props["material"], patch)
                for patch in geom_rules[key]:
                    values = _static(patch, "material", "enabled", "friction", "restitution", "groups")
                    props.update(values)
                    if patch.enabled is not None:
                        enabled = patch.enabled
                    if kind == "visual" and patch.material is not None:
                        props["material"] = _material(props["material"], patch.material)
                    if kind == "collision":
                        if patch.groups is not None:
                            props["groups"] = patch.groups
                        local_contact.update({k: v for k, v in _static(patch).items() if k in ("friction", "restitution")})
                if enabled:
                    if kind == "collision" and local_contact:
                        props["contact"] = replace(geom.contact, **local_contact)
                    out.append(replace(geom, **props))
        links.append(replace(link, inertial=old, visuals=tuple(visuals), collisions=tuple(collisions)))
    joints = []
    for joint in ir.joints:
        props = {}
        for patch in joint_rules[joint.name]:
            props.update(_static(patch))
        if "default_position" in props:
            props["origin"] = _reference_pose(joint, props["default_position"])
        joints.append(replace(joint, **props))
    drives = []
    names = {a.name for a in ir.actuators}
    existing = {a.joint for a in ir.actuators}

    def drive_values(name):
        values = {}
        for patch in drive_rules.get(name, ()):
            values.update(_static(patch))
        if "kind" in values and values["kind"] not in ("position", "velocity", "effort"):
            warn("OVERRIDE_ACTUATOR_KIND_INVALID", f"unknown actuator kind {values.pop('kind')!r}",
                 "actuators", name, "Choose position, velocity, or effort.")
        return values

    drive_patches = {name: drive_values(name) for name in drive_rules}
    for drive in ir.actuators:
        drives.append(replace(drive, **drive_patches.get(drive.joint, {})))
    for name, values in drive_patches.items():
        if name in existing or not values:
            continue
        if "kind" not in values:
            warn("OVERRIDE_ACTUATOR_KIND_REQUIRED", "joint has no actuator to patch", "actuators", name,
                 "Specify kind when creating an actuator.")
            continue
        drives.append(Actuator(name_for(name, names), name, **values))

    filt = ir.collision_filter
    patch = overrides.collision_filter
    if patch is not None:
        groups = dict(filt.groups)
        for name, members in patch.groups.items():
            groups[name] = tuple(dict.fromkeys((*groups.get(name, ()), *members)))
        filt = CollisionFilter(groups, _pairs(filt.group_exclusions, patch.group_exclusions),
                               _pairs(filt.exclude_pairs, patch.exclude_pairs),
                               filt.parent_child_collisions or patch.parent_child_collisions)
    return replace(ir, links=tuple(links), joints=tuple(joints), actuators=tuple(drives),
                   frames=(*ir.frames, *overrides.add_frames), collision_filter=filt), tuple(diagnostics)


def _pairs(before, after):
    return tuple(dict.fromkeys(tuple(sorted(pair)) for pair in (*before, *after)))


def _reference_pose(joint, q):
    import numpy as np

    from .importers._common import compose, rotation, vec

    axis = np.asarray(joint.axis)
    length = np.linalg.norm(axis)
    if not isfinite(length) or not length:
        return joint.origin
    axis = axis / length
    delta = q - joint.default_position
    if joint.type == "prismatic":
        return compose(joint.origin, Pose(vec(axis * delta)))
    if joint.type in ("revolute", "continuous"):
        quat = (cos(delta/2), *vec(axis * sin(delta/2)))
        move = vec(joint.pivot - rotation(quat) @ joint.pivot)
        return compose(joint.origin, Pose(move, quat))
    return joint.origin


def _scaled(ir, scale):
    """Scale lengths and kinematics, retaining masses and explicitly authored gains/force limits."""
    from .ir import TriangleMesh

    def vector(v):
        return tuple(x * scale for x in v)

    def pose(p):
        return replace(p, position=vector(p.position))

    def geom(g):
        s = g.geometry
        if isinstance(s, (Box, Plane)):
            s = replace(s, size=vector(s.size))
        elif isinstance(s, (Sphere, Capsule, Cylinder)):
            dims = {"radius": s.radius * scale}
            if not isinstance(s, Sphere):
                dims["length"] = s.length * scale
            s = replace(s, **dims)
        elif isinstance(s, Ellipsoid):
            s = replace(s, radii=vector(s.radii))
        elif isinstance(s, Mesh):
            s = replace(s, scale=vector(s.scale))
        elif isinstance(s, TriangleMesh):
            s = replace(s, vertices=tuple(vector(v) for v in s.vertices))
        return replace(g, geometry=s, origin=pose(g.origin))

    links = tuple(replace(l, inertial=(None if l.inertial is None else replace(l.inertial,
                          com=vector(l.inertial.com), inertia=tuple(x * scale**2 for x in l.inertial.inertia))),
                          visuals=tuple(map(geom, l.visuals)), collisions=tuple(map(geom, l.collisions))) for l in ir.links)
    factor = {j.name: scale if j.type == "prismatic" else 1. for j in ir.joints}
    joints = []
    for j in ir.joints:
        limits = j.limits
        if limits and j.type == "prismatic":
            limits = replace(limits, lower=limits.lower*scale, upper=limits.upper*scale,
                             velocity=limits.velocity*scale if limits.velocity is not None else None)
        joints.append(replace(j, origin=pose(j.origin), pivot=vector(j.pivot), limits=limits,
                              default_position=j.default_position * factor[j.name]))
    drives = tuple(replace(a, velocity_limit=a.velocity_limit * scale if a.velocity_limit is not None else None,
                           ctrl_range=vector(a.ctrl_range) if a.ctrl_range is not None and a.kind != "effort" else a.ctrl_range)
                   if factor.get(a.joint) == scale else a for a in ir.actuators)
    couplings = tuple(replace(c, multiplier=c.multiplier * factor.get(c.follower, 1.) / factor.get(c.leader, 1.),
                             offset=c.offset * factor.get(c.follower, 1.)) for c in ir.couplings)
    # Keep the tendon coordinate, adjusting coefficients of linear joint coordinates.
    tendons = tuple(replace(t, joints=tuple((j, c / factor.get(j, 1.)) for j, c in t.joints)) for t in ir.tendons)
    loops = tuple(replace(l, anchor_a=pose(l.anchor_a), anchor_b=pose(l.anchor_b)) for l in ir.loop_closures)
    return replace(ir, links=links, joints=tuple(joints), actuators=drives, couplings=couplings, tendons=tendons,
                   loop_closures=loops, frames=tuple(replace(f, origin=pose(f.origin)) for f in ir.frames))
