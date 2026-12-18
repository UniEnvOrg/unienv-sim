"""Structured overrides on top of an imported asset, like Genesis's surface / material objects.

An ``AssetOverrides`` patches the IR after import: every field left ``None`` keeps the imported
value. Targets are addressed by name or by a regular expression (a key starting with ``"re:"``),
e.g. ``links={"re:finger_.*": LinkOverride(friction=1.2)}``. Overrides are plain data: they
serialize to and from JSON with the rest of the SceneSpec.

Fields declared in the selected backend's ``PhysicsCapabilities.per_env_overrides`` can
hold a distribution. The core samples them and the adapter applies the row-packed values
at the owning spec's ``resample_on`` phase. Structural overrides are static asset patches.
"""

from __future__ import annotations

from dataclasses import dataclass, field, fields, replace
from math import cos, isfinite, sin
import re
from typing import Any, Dict, Mapping, Optional, Sequence, Tuple, Union

from ..scene.alternatives import Alternatives
from ..scene.dist import Dist, Value
from ..scene.spec import Pose, Vec3
from ._resources import replace_ir
from .convert import Diagnostic
from .ir import (SCALAR_JOINT_TYPES, Actuator, AssetIR, CollisionFilter, Frame, Geometry, Inertial, Joint,
                 JointLimits, PBRMaterial)


@dataclass
class MaterialOverride:
    """Patch of a ``PBRMaterial``; ``None`` keeps the imported value. Texture fields take file paths
    (distributions require a backend that declares the corresponding path)."""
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
    transmission: Optional[Value[float]] = None
    ior: Optional[Value[float]] = None


@dataclass
class LinkOverride:
    mass: Optional[Value[float]] = None
    com: Optional[Value[Vec3]] = None
    #: (ixx, iyy, izz, ixy, ixz, iyz); ``None`` keeps it (scaled with mass when only mass changes).
    inertia: Optional[Value[Tuple[float, float, float, float, float, float]]] = None
    #: Applied to every collision geom of the link.
    friction: Optional[Value[float]] = None
    restitution: Optional[Value[float]] = None
    #: Applied to every visual geom of the link.
    material: Optional[Union[MaterialOverride, PBRMaterial, Alternatives[PBRMaterial]]] = None
    #: Semantic class for this link. None inherits the entity class.
    semantic: Optional[str] = None


@dataclass
class GeomOverride:
    """Patch of one visual or collision geom, addressed as ``"link/geom"`` (or ``"re:..."``)."""
    geometry: Optional[Geometry] = None
    origin: Optional[Pose] = None
    material: Optional[Union[MaterialOverride, PBRMaterial, Alternatives[PBRMaterial]]] = None
    friction: Optional[Value[float]] = None
    restitution: Optional[Value[float]] = None
    groups: Optional[Tuple[str, ...]] = None
    enabled: Optional[bool] = None
    #: Restrict this rule to collision geoms, even if a visual shares its name.
    collision_only: Optional[bool] = None


@dataclass
class JointOverride:
    limits: Optional[JointLimits] = None
    damping: Optional[Value[float]] = None
    friction: Optional[Value[float]] = None
    armature: Optional[Value[float]] = None
    default_position: Optional[Value[float]] = None
    #: Bake the scalar joint pose into its parent transform, removing its state columns.
    fixed: Optional[bool] = None

    def __post_init__(self):
        if self.fixed is not None and not isinstance(self.fixed, bool):
            raise ValueError("JointOverride.fixed must be a static boolean")


@dataclass
class ActuatorOverride:
    """Patch of the actuator on a joint (addressed by joint name); created if the joint has none
    and ``kind`` is given."""
    kind: Optional[str] = None
    kp: Optional[Value[float]] = None
    kd: Optional[Value[float]] = None
    effort_limit: Optional[Value[float]] = None
    velocity_limit: Optional[Value[float]] = None
    ctrl_range: Optional[Value[Tuple[float, float]]] = None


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
    #: Collision-only overlays, kept separate from shared visual/collision rules.
    collision_geoms: Mapping[str, GeomOverride] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        """JSON-safe patch, using the same distribution and geometry tags as SceneSpec."""
        from ..scene._codec import encode

        return encode(self)

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "AssetOverrides":
        from ..scene._codec import decode

        return decode(data, cls)


def disables_colliders(overrides: AssetOverrides) -> bool:
    """Whether an authored collision-only rule can remove native contact shapes."""
    return (any(rule.collision_only and rule.enabled is False for rule in overrides.geoms.values()) or
            any(rule.enabled is False for rule in overrides.collision_geoms.values()))


def _static(patch, *exclude):
    return {f.name: value for f in fields(patch)
            if f.name not in exclude and (value := getattr(patch, f.name)) is not None and not isinstance(value, Dist)}


def _material(material, patch, resolver, geom, ir):
    if isinstance(patch, (Alternatives, PBRMaterial, Dist)):
        if resolver is not None:
            return resolver(patch, geom, ir)
        from .materials import MATERIAL_CHANNELS, MaterialResolver

        return MaterialResolver("canonical", ("*",), MATERIAL_CHANNELS)(patch, geom)
    values = _static(patch)
    return replace(material or PBRMaterial(), **values) if values else material


def _overlay_material(current, patch):
    from .materials import validate_replacement

    validate_replacement(current, "material replacement")
    if any(isinstance(getattr(patch, f.name), Dist) for f in fields(patch)):
        raise ValueError("A sampled material patch cannot be combined with a complete material replacement")
    changes = _static(patch)
    if isinstance(current, Alternatives):
        return replace(current, options=tuple(replace(option, value=replace(option.value, **changes))
                                              for option in current.options))
    return replace(current, **changes)


def _pattern_order(key):
    return not key.startswith("re:"), key


def _patterns(mapping, targets, namespace, warn):
    by_name = {name: [] for name in targets}
    # Broader rules run first; exact names win, independent of JSON key order.
    for key in sorted(mapping, key=_pattern_order):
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


def _geom_patterns(overrides, shared_targets, collision_targets, warn):
    """Match shared and scoped rules independently, interleaved by selector precedence."""
    shared = {key: (key, "geoms", rule) for key, rule in overrides.geoms.items() if not rule.collision_only}
    scoped = {key: (key, "geoms", rule) for key, rule in overrides.geoms.items() if rule.collision_only}
    overlays = {key: (key, "collision_geoms", rule) for key, rule in overrides.collision_geoms.items()}
    visual = _patterns(shared, shared_targets, "geoms", warn)
    collision = _patterns(scoped, collision_targets, "geoms", warn)
    overlay = _patterns(overlays, collision_targets, "collision_geoms", warn)
    return visual, {name: sorted((*visual[name], *rules, *overlay[name]), key=lambda entry: _pattern_order(entry[0]))
                    for name, rules in collision.items()}


def disabled_collision_keys(overrides, targets):
    """Return native collision keys whose effective enabled override is false.

    Shared rules can win over collision-only rules. Resolve both against the
    native targets, including explicit MJCF pair endpoints with zero masks.
    """
    targets = tuple(targets)
    _, rules = _geom_patterns(overrides, targets, targets, lambda *_: None)
    disabled = set()
    for key, patches in rules.items():
        for _, _, patch in reversed(patches):
            if patch.enabled is not None:
                if patch.enabled is False:
                    disabled.add(key)
                break
    return disabled


def apply_overrides(ir: AssetIR, overrides: AssetOverrides, *, material_resolver=None) -> Tuple[AssetIR, Tuple[Diagnostic, ...]]:
    """Apply static patches without mutating the imported IR or authored overrides.

    Whole-asset scaling runs first; patch values are then in the scaled asset's
    units. Regex rules use full matches and run in lexical order, then exact
    keys. Geometry rules override link-wide visual/contact defaults. Dynamic
    fields stay unapplied for the core's per-environment sampler.
    """
    from .importers.primitives import name_for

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
            from .scaling import scale_ir

            ir = scale_ir(ir, scale)
            if ir.deformable_rest:
                warn("OVERRIDE_DEFORMABLE_UNSCALED", "external deformable rest file is unchanged", "scale", scale,
                     "Scale the external rest asset explicitly.")
    link_rules = _patterns(overrides.links, (l.name for l in ir.links), "links", warn)
    joint_rules = _patterns(overrides.joints, (j.name for j in ir.joints), "joints", warn)
    drive_rules = _patterns(overrides.actuators, (j.name for j in ir.joints), "actuators", warn)
    collisions = tuple(f"{link.name}/{geom.name}" for link in ir.links for geom in link.collisions)
    targets = (*collisions, *(f"{link.name}/{geom.name}" for link in ir.links for geom in link.visuals))
    visual_rules, collision_rules = _geom_patterns(overrides, targets, collisions, warn)
    links = []
    for link in ir.links:
        old = link.inertial
        inertial_patch = {}
        contact = {}
        material = []
        for patch in link_rules[link.name]:
            static = _static(patch, "material", "restitution", "friction", "semantic")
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
                material_patches = list(material) if kind == "visual" else []
                local_contact = dict(contact)
                enabled = True
                rules = visual_rules if kind == "visual" else collision_rules
                for _, _, patch in rules[key]:
                    values = _static(patch, "material", "enabled", "friction", "restitution", "groups", "collision_only")
                    props.update(values)
                    if patch.enabled is not None:
                        enabled = patch.enabled
                    if kind == "visual" and patch.material is not None:
                        material_patches.append(patch.material)
                    if kind == "collision":
                        if patch.groups is not None:
                            props["groups"] = patch.groups
                        local_contact.update({k: v for k, v in _static(patch).items() if k in ("friction", "restitution")})
                if enabled:
                    resolved_material = False
                    if material_patches:
                        # A complete replacement shadows earlier link/geom rules.
                        first = next((i for i in reversed(range(len(material_patches)))
                                      if not isinstance(material_patches[i], MaterialOverride)), 0)
                        selected = material_patches[first]
                        trailing = material_patches[first + 1:]
                        if isinstance(selected, (Alternatives, PBRMaterial)):
                            for patch in trailing:
                                selected = _overlay_material(selected, patch)
                            props["material"] = _material(geom.material, selected, material_resolver, key, ir)
                            resolved_material = True
                        else:
                            props["material"] = geom.material
                            for patch in material_patches[first:]:
                                props["material"] = _material(props["material"], patch, material_resolver, key, ir)
                    if (kind == "visual" and not resolved_material and material_resolver is not None and material_resolver.authored
                            and (effective := props.get("material", geom.material)) is not None):
                        props["material"] = material_resolver(effective, key, ir)
                    if kind == "collision" and local_contact:
                        if "friction" in local_contact and "static_friction" in geom.contact.backends.get("usd", {}):
                            # A portable scalar override sets both USD coefficients;
                            # don't retain the source's now-stale static value.
                            values = dict(geom.contact.backends["usd"], static_friction=local_contact["friction"])
                            local_contact["backends"] = dict(geom.contact.backends, usd=values)
                        props["contact"] = replace(geom.contact, **local_contact)
                    out.append(replace(geom, **props))
        links.append(replace(link, inertial=old, visuals=tuple(visuals), collisions=tuple(collisions),
                             fixed_massless=link.fixed_massless and old is None))
    joints = []
    frozen = {}
    for joint in ir.joints:
        props = {}
        for patch in joint_rules[joint.name]:
            props.update(_static(patch))
        fixed = props.pop("fixed", False)
        if fixed and joint.type != "fixed":
            if joint.type not in SCALAR_JOINT_TYPES:
                raise ValueError(f"Cannot freeze {joint.type} joint {joint.name!r}: expected a scalar joint")
            key = ir.keyframes.get(ir.default_keyframe or "home", {})
            q = next((p.default_position for p in reversed(joint_rules[joint.name]) if p.default_position is not None),
                     key.get(joint.name, joint.default_position))
            if isinstance(q, Dist) or not isfinite(q):
                raise ValueError(f"Frozen joint {joint.name!r} requires a finite, static default_position")
            frozen[joint.name] = float(q)
            joints.append(joint)
            continue
        limits = props.get("limits")
        if joint.type == "continuous" and limits and isfinite(limits.lower) and isfinite(limits.upper):
            props["type"] = "revolute"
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
        patch = drive_patches.get(drive.joint, {})
        if drive.kind == 'pid' and patch:
            raise ValueError(f'PID actuator overrides are not represented: {drive.name}')
        drives.append(replace(drive, **patch))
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
    result = replace_ir(ir, links=tuple(links), joints=tuple(joints), actuators=tuple(drives),
                        frames=(*ir.frames, *overrides.add_frames), collision_filter=filt)
    if frozen:
        result = _freeze_joints(result, frozen)
        diagnostics.extend(Diagnostic("info", "JOINT_FROZEN", f"joint {name} frozen at {q}", path, element=name)
                           for name, q in frozen.items())
    return result, tuple(diagnostics)


def _freeze_joints(ir, frozen):
    from ..state.kinematics import joint_motion_pose
    from .importers.primitives import compose_pose

    for drive in ir.actuators:
        if drive.joint in frozen:
            raise ValueError(f"Cannot freeze actuated joint {drive.joint!r} ({drive.name})")
    for drive in ir.fixed_sum_drives:
        for name, _ in drive.terms:
            if name in frozen:
                raise ValueError(f"Cannot freeze actuated joint {name!r} ({drive.name})")
    for tendon in ir.tendons:
        for name, _ in tendon.joints:
            if name in frozen:
                raise ValueError(f"Cannot freeze joint {name!r} in tendon {tendon.name!r}")
    for coupling in ir.couplings:
        a, b = coupling.follower, coupling.leader
        if b is None and a in frozen:
            raise ValueError(f"Cannot freeze joint {a!r} constrained by a constant equality")
        if (a in frozen) != (b in frozen):
            raise ValueError(f"Cannot freeze only one endpoint of joint coupling {a!r}, {b!r}")

    # A loop contains precisely the tree path between its endpoints, not
    # the common ancestors which transport the entire loop together.
    parents = {j.child: j for j in ir.joints}

    def path(link):
        names = set()
        while link in parents:
            joint = parents[link]
            if joint.name in names:
                raise ValueError(f"Cycle at joint {joint.name!r} while checking loop closures")
            names.add(joint.name)
            link = joint.parent
        return names

    for loop in ir.loop_closures:
        for name in (path(loop.link_a) ^ path(loop.link_b)) & frozen.keys():
            raise ValueError(f"Cannot freeze joint {name!r} in loop closure {loop.name!r}")

    def bake(j):
        if j.name not in frozen:
            return j
        pose = compose_pose(j.origin, joint_motion_pose(j, frozen[j.name]))
        return Joint(j.name, "fixed", j.parent, j.child, pose, source=j.source)

    keys = {k: {name: q for name, q in values.items() if name not in frozen} for k, values in ir.keyframes.items()}
    return replace_ir(ir, joints=tuple(map(bake, ir.joints)), keyframes=keys,
                      frozen_joints={**ir.frozen_joints, **frozen},
                      couplings=tuple(c for c in ir.couplings if c.follower not in frozen))


def _pairs(before, after):
    return tuple(dict.fromkeys(tuple(sorted(pair)) for pair in (*before, *after)))


def _reference_pose(joint, q):
    import numpy as np

    from .importers.primitives import compose_pose, rotation, vec

    axis = np.asarray(joint.axis)
    length = np.linalg.norm(axis)
    if not isfinite(length) or not length:
        return joint.origin
    axis = axis / length
    delta = q - joint.default_position
    if joint.type == "prismatic":
        return compose_pose(joint.origin, Pose(vec(axis * delta)))
    if joint.type in ("revolute", "continuous"):
        quat = (cos(delta/2), *vec(axis * sin(delta/2)))
        move = vec(joint.pivot - rotation(quat) @ joint.pivot)
        return compose_pose(joint.origin, Pose(move, quat))
    return joint.origin


def _merge_filter(base, patch):
    if patch is None:
        return base
    groups = dict(base.groups)
    for key, members in patch.groups.items():
        groups[key] = tuple(dict.fromkeys((*groups.get(key, ()), *members)))
    return CollisionFilter(groups, tuple(dict.fromkeys((*base.group_exclusions, *patch.group_exclusions))),
                           tuple(dict.fromkeys((*base.exclude_pairs, *patch.exclude_pairs))), patch.parent_child_collisions)


def merge_overrides(base: AssetOverrides, patch: AssetOverrides) -> AssetOverrides:
    """Overlay an authored patch document without evaluating distributions."""
    def mapped(a, b):
        result = dict(a)
        for key, value in b.items():
            if key in result:
                changes = {f.name: getattr(value, f.name) for f in fields(value) if getattr(value, f.name) is not None}
                if "material" in changes and result[key].material is not None:
                    current = result[key].material
                    material = changes["material"]
                    if isinstance(material, MaterialOverride) and isinstance(current, MaterialOverride):
                        changes["material"] = replace(current, **{f.name: getattr(material, f.name) for f in fields(material)
                                                                   if getattr(material, f.name) is not None})
                    elif isinstance(material, MaterialOverride) and isinstance(current, (Alternatives, PBRMaterial)):
                        changes["material"] = _overlay_material(current, material)
                value = replace(result[key], **changes)
            result[key] = value
        return result

    def geom_split(value):
        shared = {key: rule for key, rule in value.geoms.items() if not rule.collision_only}
        scoped = {key: rule for key, rule in value.geoms.items() if rule.collision_only}
        return shared, mapped(scoped, value.collision_geoms)

    cf = (_merge_filter(base.collision_filter, patch.collision_filter) if base.collision_filter is not None
          else patch.collision_filter)
    frames = {f.name: f for f in (*base.add_frames, *patch.add_frames)}
    shared, scoped = geom_split(base)
    shared_patch, scoped_patch = geom_split(patch)
    return AssetOverrides(links=mapped(base.links, patch.links), geoms=mapped(shared, shared_patch),
                          joints=mapped(base.joints, patch.joints), actuators=mapped(base.actuators, patch.actuators),
                          add_frames=tuple(frames.values()), collision_filter=cf,
                          scale=patch.scale if patch.scale is not None else base.scale,
                          collision_geoms=mapped(scoped, scoped_patch))
