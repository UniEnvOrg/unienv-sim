"""Build-time composition of part assets in one canonical IR namespace."""
from __future__ import annotations

from collections import Counter
from collections.abc import Mapping
from dataclasses import dataclass, field, fields, replace
from itertools import combinations, combinations_with_replacement
from math import isfinite, isclose
from pathlib import Path
import json
import re
from typing import Literal, TYPE_CHECKING

from .._quality import Quality, quality_floor, validate_floor
from ..scene.spec import Pose
from ..state.kinematics import joint_motion_pose
from ._resources import bind, resolve
from .convert import AssetError
from .exporters.primitives import collision_groups_exclude, groups_for
from .importers.primitives import compose_pose, inverse
from .ir import AssetIR, CollisionFilter, Frame, Joint, Mesh, SCALAR_JOINT_TYPES

NameMap = Mapping[str, tuple[str, str]]

if TYPE_CHECKING:
    from .asset import Asset, AssetHandle, AssetSourceValue, ConsistencyReport


@dataclass(frozen=True)
class PartInterface:
    """Role and semantic attachment frame names of a part."""

    role: Literal["arm", "eef", "mount", "base", "camera"]
    frames: Mapping[str, Frame]


@dataclass(frozen=True)
class Mount:
    """Attach a child at a named interface frame of a parent."""

    child: str
    parent: str
    at: str
    pose: Pose = Pose()
    prefix: str = ""
    exclude: tuple[tuple[str, str], ...] = ()
    keyframes: Mapping[str, Mapping[str, float]] | Literal["source"] = "source"


@dataclass(frozen=True)
class Composition:
    """A tree of part assets, with an optional re-exported interface."""

    root: str
    parts: Mapping[str, Asset]
    mounts: tuple[Mount, ...]
    frames: tuple[Frame, ...] = ()
    keyframes: Mapping[str, Mapping[str, float]] = field(default_factory=dict)
    default_keyframe: str = "home"
    interface: PartInterface | None = None
    sources: Mapping[str, AssetSourceValue] = field(default_factory=dict)
    strict: bool = True
    controllers: Mapping[str, Mapping] = field(default_factory=dict)

    #: Optional floors keyed by part name. An omitted part has no floor.
    min_visual_quality: Mapping[str, Quality] = field(default_factory=dict)
    min_collision_quality: Mapping[str, Quality] = field(default_factory=dict)

    def __post_init__(self):
        for key in ('min_visual_quality', 'min_collision_quality'):
            for part, tier in getattr(self, key).items():
                if part not in self.parts:
                    raise ValueError(f'{key} names unknown composition part {part!r}')
                validate_floor(f'{key}[{part!r}]', tier)


@dataclass(frozen=True)
class CompositionHandle:
    """The part handles and graft selected for one backend and consumer role."""

    parts: Mapping[str, AssetHandle]
    names: NameMap
    ir: AssetIR
    realization: Literal["supplied", "verbatim", "generated"]
    strict: bool = True
    replaying: bool = False
    unpatched_ir: AssetIR | None = None
    reason: str = ""

    def leaves(self):
        """Yield qualified names and source handles of the selected input tree."""
        for name, part in self.parts.items():
            if part.composition is not None:
                yield from ((f"{name}/{child}", leaf) for child, leaf in part.composition.leaves())
                if part.input_path is None:
                    continue
            yield name, part

    def require_exact_imports(self, consumer):
        """A generated realization cannot silently drop native-only physics."""
        from ..scene.alternatives import SelectionError
        from .loss_policy import ASSET_RULES
        from .source_selection import loss_fallbacks

        for name, part in self.leaves():
            decisions = loss_fallbacks(part.input_loss, "physics", consumer=consumer, ranked=False)
            if losses := [item.feature for item in decisions if item.category in {"approximated", "dropped", "refused"}]:
                detail = (f"Composition part {name!r} has an inexact portable physics import ({', '.join(dict.fromkeys(losses))}); "
                          "supply a composed source for this backend or convert the part")
                item = ASSET_RULES.decide("asset.composition.inexact_graft", name, detail=detail, consumer=consumer, role="physics")
                raise SelectionError(detail, items=(item,))

    def input_fingerprints(self):
        """Include the selected part tree's actual sources in a realization cache key."""
        from ._resources import source_fingerprint

        result = []
        for name, part in self.parts.items():
            result.append((name, source_fingerprint(part.input_path, part.selected_part_ir()),
                           part.composition.input_fingerprints() if part.composition is not None else ()))
        return tuple(result)


_MJCF_GROUP = re.compile(r"mjcf:([0-9a-f]+)/([0-9a-f]+)")


def _signature(group):
    match = _MJCF_GROUP.fullmatch(group)
    return tuple(int(bits, 16) for bits in match.groups()) if match else None


def _group_names(ir):
    return dict.fromkeys((*ir.collision_filter.groups,
                         *(g for link in ir.links for geom in link.collisions for g in geom.groups)))


def _cross_part_weld_pairs(links, joints, owners, root):
    islands = {root: root}
    for joint in joints:
        islands[joint.child] = islands[joint.parent] if joint.type == "fixed" else joint.child
    members, colliders = {}, {}
    for link in links:
        island = islands[link.name]
        members.setdefault(island, set()).add(owners[link.name])
        if link.collisions:
            colliders.setdefault(island, []).append(link.name)
    for island, bodies in colliders.items():
        if len(members[island]) > 1:
            yield from (tuple(sorted(pair)) for pair in combinations(bodies, 2))


def _collision_filter(irs, prefixes, mount_pairs):
    """Merge IR filters with one global MJCF mask domain."""
    names = {group: _signature(group) for ir in irs.values() for group in _group_names(ir)}
    signatures = {g: bits for g, bits in names.items() if bits is not None}
    add_default = bool(signatures)
    groups, exclusions, custom_owners = {}, [], {}
    parent_child = any(ir.collision_filter.parent_child_collisions for ir in irs.values())
    exclude_pairs = list(mount_pairs)

    def group(prefix, name):
        return name if name in signatures else prefix + name

    geom_groups = {}
    for part, ir in irs.items():
        filt, prefix = ir.collision_filter, prefixes[part]
        exclude_pairs.extend((prefix + a, prefix + b) for a, b in filt.exclude_pairs)
        if parent_child and not filt.parent_child_collisions:
            exclude_pairs.extend((prefix + j.parent, prefix + j.child) for j in ir.joints)
        exclusions.extend((group(prefix, a), group(prefix, b)) for a, b in filt.group_exclusions
                          if a not in signatures or b not in signatures)
        for name in _group_names(ir):
            composed = group(prefix, name)
            if name not in signatures:
                if composed in custom_owners or _signature(composed) is not None:
                    raise AssetError(f"Composition part {part!r} duplicates or shadows collision group {composed!r}")
                custom_owners[composed] = part
            groups.setdefault(composed, []).extend(prefix + link for link in filt.groups.get(name, ()))
        for link in ir.links:
            for i, geom in enumerate(link.collisions):
                members = tuple(group(prefix, name) for name in geom.groups)
                if add_default and not groups_for(filt, link.name, geom):
                    members = ("mjcf:1/1",)
                    signatures.setdefault("mjcf:1/1", (1, 1))
                    groups.setdefault("mjcf:1/1", [])
                geom_groups[part, link.name, i] = members
    exclusions.extend((a, b) for (a, (ta, aa)), (b, (tb, ab)) in combinations_with_replacement(signatures.items(), 2)
                      if not ((ta & ab) or (tb & aa)))

    def pairs(values):
        return tuple(dict.fromkeys(tuple(sorted(pair)) for pair in values))

    return (CollisionFilter({name: tuple(dict.fromkeys(links)) for name, links in groups.items()},
                            pairs(exclusions), pairs(exclude_pairs), parent_child), geom_groups)


def eligible_pairs(ir: AssetIR) -> frozenset[tuple[str, str]]:
    """Sorted canonical link pairs with at least one eligible collider pair."""
    filt = ir.collision_filter
    excluded = {frozenset(pair) for pair in filt.exclude_pairs}
    if not filt.parent_child_collisions:
        excluded.update(frozenset((j.parent, j.child)) for j in ir.joints)
    memberships = {link.name: tuple(groups_for(filt, link.name, geom) for geom in link.collisions)
                   for link in ir.links if link.collisions}
    return frozenset(tuple(sorted((a, b))) for a, b in combinations(memberships, 2)
                     if frozenset((a, b)) not in excluded and
                     any(not collision_groups_exclude(filt.group_exclusions, x, y)
                         for x in memberships[a] for y in memberships[b]))


def _family(name, stem):
    return name == stem or name.startswith(stem + "_") and len(name) > len(stem) + 1


def _validate_interface(part, interface, ir):
    if interface is None:
        raise AssetError(f"Composition part {part!r} has no attachment interface")
    required = {"eef": ("mount", "tcp"), "mount": ("parent",), "arm": (), "base": (), "camera": ()}
    families = {"arm": "flange", "mount": "child", "base": "mount"}
    role = interface.role
    if role not in required:
        raise AssetError(f"Composition part {part!r} has unknown role {role!r}")
    if role == "camera" and ir.movable_joints:
        raise AssetError(f"Composition camera part {part!r} must be rigid")
    links = {link.name for link in ir.links}
    for name, frame in interface.frames.items():
        if frame.link not in links:
            raise AssetError(f"Composition part {part!r} frame {name!r} names missing link {frame.link!r}")
    for name in required[role]:
        if name not in interface.frames:
            raise AssetError(f"Composition part {part!r} lacks required {role} frame {name!r}")
    stem = families.get(role)
    if stem and not any(_family(name, stem) or (role == "mount" and _family(name, "camera_mount"))
                        for name in interface.frames):
        raise AssetError(f"Composition part {part!r} lacks a required {role} frame {stem!r}")
    if role == "arm" and (base := interface.frames.get("base")) is not None and (base.link != ir.root or base.origin != Pose()):
        raise AssetError(f"Composition part {part!r} arm frame 'base' must coincide with its root link {ir.root!r}")


def _has_anchored_scene_base(ir):
    # On branches predating the typed scene_base field, distinguish a floating
    # subtree anchored to a static scene from an internal free joint.
    if ir.root != "world" or not ir.provenance or ir.provenance.source_format != "mjcf":
        return False
    floating = [j for j in ir.joints if j.type == "floating"]
    if len(floating) != 1 or floating[0].parent != ir.root:
        return False
    mobile = {floating[0].child}
    for joint in ir.joints:
        if joint.parent in mobile:
            mobile.add(joint.child)
        elif joint.type != "fixed" and joint is not floating[0]:
            return False
    return True


def _layout(c, irs):
    if c.root not in c.parts:
        raise AssetError(f"Composition root {c.root!r} is not a part")
    if set(irs) != set(c.parts):
        raise AssetError(f"Composition part IRs differ from the recipe: {sorted(set(irs) ^ set(c.parts))}")
    interfaces = {part: asset.interface for part, asset in c.parts.items()}
    for part, ir in irs.items():
        _validate_interface(part, interfaces[part], ir)
        if getattr(ir, "scene_base", None) is not None or _has_anchored_scene_base(ir):
            raise AssetError(f"Composition part {part!r} has a forbidden scene_base")
    incoming = {}
    for m in c.mounts:
        if m.child not in c.parts or m.parent not in c.parts:
            raise AssetError(f"Composition mount {m.child!r} → {m.parent!r}/{m.at} names an unknown part")
        if m.child == c.root or m.child in incoming:
            raise AssetError(f"Composition part {m.child!r} is the root or is mounted more than once at {m.at!r}")
        incoming[m.child] = m
    for part in c.parts:
        seen = set()
        cursor = part
        while cursor != c.root:
            if cursor in seen:
                raise AssetError(f"Composition mount cycle at part {cursor!r} frame {incoming[cursor].at!r}")
            seen.add(cursor)
            if cursor not in incoming:
                raise AssetError(f"Composition part {cursor!r} is unmounted")
            cursor = incoming[cursor].parent
    prefixes = {c.root: "", **{m.child: m.prefix for m in c.mounts}}
    pairs, joints = [], {}
    for part in _part_order(c):
        if part == c.root:
            continue
        m = incoming[part]
        parent, child = interfaces[m.parent], interfaces[m.child]
        at = parent.frames.get(m.at)
        if at is None:
            raise AssetError(f"Composition parent part {m.parent!r} has no attachment frame {m.at!r} for {m.child!r}")
        allowed = ((parent.role in {"base", "mount"} and child.role in {"arm", "mount"})
                   or (parent.role in {"arm", "mount"} and child.role in {"eef", "mount"}))
        stem = {"base": "mount", "arm": "flange", "mount": "child"}.get(parent.role)
        accessory = _family(m.at, "camera_mount")
        if child.role == "camera":
            allowed = (parent.role == "mount" and (accessory or _family(m.at, "child"))) or (
                parent.role == "arm" and accessory)
        elif parent.role == "eef":
            allowed = child.role == "mount" and accessory
        else:
            allowed = allowed and _family(m.at, stem)
        if not allowed:
            raise AssetError(f"Composition part {m.child!r} ({child.role}) cannot attach to "
                             f"{m.parent!r} ({parent.role}) at frame {m.at!r}")
        if child.role == "camera" and "mount" not in child.frames:
            raise AssetError(f"Composition camera part {part!r} has no mechanical 'mount' frame")
        input_name = {"eef": "mount", "mount": "parent", "camera": "mount"}.get(child.role)
        ir = irs[m.child]
        attach = child.frames[input_name] if input_name else Frame("root", ir.root)
        origin = _root_frame(m.child, attach, ir)
        a, b = prefixes[m.parent] + at.link, m.prefix + ir.root
        joints[m.child] = Joint(m.prefix + "mount", "fixed", a, b,
                                compose_pose(compose_pose(at.origin, m.pose), inverse(origin)))
        pairs.extend(((a, b), *m.exclude))
    return prefixes, joints, pairs


def _part_order(c):
    # Preserve authored order except where a referenced parent must come first
    # to keep the canonical joint list a valid topological walk.
    parents = {mount.child: mount.parent for mount in c.mounts}
    ordered = {c.root: None}
    for mount in c.mounts:
        chain, part = [], mount.child
        while part not in ordered:
            chain.append(part)
            part = parents[part]
        ordered.update(dict.fromkeys(reversed(chain)))
    return ordered


def _root_frame(part, frame, ir):
    # Attachment must be rigidly located relative to the child root.
    joints = {j.child: j for j in ir.joints}
    link, pose = frame.link, frame.origin
    while link != ir.root:
        joint = joints.get(link)
        if joint is None or joint.type != "fixed":
            raise AssetError(f"Composition part {part!r} attachment frame {frame.name!r} must be fixed to its root")
        pose, link = compose_pose(joint.origin, pose), joint.parent
    return pose


def _geometry(geom, reference, name):
    shape = geom.geometry
    if isinstance(shape, Mesh):
        geom = replace(geom, geometry=replace(shape, path=reference(shape.path)))
    material = getattr(geom, "material", None)
    if material is not None:
        textures = {f.name: reference(ref) for f in fields(material)
                    if f.name.endswith("_texture") and (ref := getattr(material, f.name))}
        if textures:
            geom = replace(geom, material=replace(material, **textures))
    return replace(geom, name=name)


def graft(c: Composition, irs: Mapping[str, AssetIR]) -> tuple[AssetIR, NameMap]:
    """Graft part IRs into one entity, in root-then-mount order."""
    prefixes, attachments, pairs = _layout(c, irs)
    ordered = {part: irs[part] for part in (c.root, *attachments)}
    filt, groups = _collision_filter(ordered, prefixes, pairs)
    links, joints, frames, actuators, couplings, closures, tendons, fixed_sum, spatial = ([] for _ in range(9))
    names, namespaces, resources, quality_parts = {}, {}, {}, {}
    for index, (part, ir) in enumerate(ordered.items()):
        prefix = prefixes[part]
        local_resources = {}

        def reference(ref):
            # Bind each part's resources behind stable, part-local names. Absolute
            # resolver/cache locations aren't part of the composed asset identity.
            if ref not in local_resources:
                name = f"parts/{index:04d}/{len(local_resources):04d}/{Path(ref).name}"
                resources[name] = resolve(ir, ref)
                local_resources[ref] = name
            return local_resources[ref]

        def rename(kind, local):
            composed = prefix + local
            used = namespaces.setdefault(kind, {})
            if composed in used:
                raise AssetError(f"Composition part {part!r} duplicates {kind} name {composed!r}")
            used[composed] = part
            names.setdefault(composed, (part, local))
            return composed

        def p(local):
            return prefix + local

        if part in attachments:
            attach = attachments[part]
            rename("joint", "mount")
            joints.append(attach)
        floor = (c.min_visual_quality.get(part), c.min_collision_quality.get(part))
        inner_scopes = getattr(ir, '_quality_parts', {})
        for link in ir.links:
            name = rename("link", link.name)
            # Keep part ownership separate from the source geometry.
            if (row := inner_scopes.get(link.name)) is not None:
                inner, *inner_floor = row
                quality_parts[name] = (f'{part}/{inner}', *(quality_floor(a, b) if a is not None else b
                                                          for a, b in zip(floor, inner_floor)))
            else:
                quality_parts[name] = (part, *floor)
            # Geometry names are link-local in the portable IR.
            visuals = tuple(_geometry(g, reference, p(g.name)) for g in link.visuals)
            colliders = tuple(replace(_geometry(g, reference, p(g.name)), groups=groups[part, link.name, i])
                              for i, g in enumerate(link.collisions))
            links.append(replace(link, name=name, visuals=visuals, collisions=colliders))
        joints.extend(replace(j, name=rename("joint", j.name), parent=p(j.parent), child=p(j.child)) for j in ir.joints)
        part_frames = {frame.name: frame for frame in ir.frames}
        for name, frame in c.parts[part].interface.frames.items():
            authored = replace(frame, name=name)
            if name in part_frames and authored != part_frames[name]:
                raise AssetError(f"Composition part {part!r} interface frame {name!r} disagrees with its IR frame")
            part_frames[name] = authored
        frames.extend(replace(frame, name=rename("frame", frame.name), link=p(frame.link)) for frame in part_frames.values())
        actuators.extend(replace(a, name=rename("actuator", a.name), joint=p(a.joint),
                                 tendon=p(a.tendon) if a.tendon is not None else None) for a in ir.actuators)
        fixed_sum.extend(replace(a, name=rename("actuator", a.name), tendon=p(a.tendon),
                                 terms=tuple((p(n), coef) for n, coef in a.terms)) for a in ir.fixed_sum_drives)
        spatial.extend(replace(a, name=rename("actuator", a.name), tendon=p(a.tendon),
                               route=tuple(replace(w, name=p(w.name), side_site=p(w.side_site) if w.side_site else None)
                                           for w in a.route)) for a in ir.spatial_tendon_drives)
        couplings.extend(replace(x, follower=p(x.follower), leader=p(x.leader) if x.leader is not None else None)
                         for x in ir.couplings)
        closures.extend(replace(x, name=rename("loop closure", x.name), link_a=p(x.link_a), link_b=p(x.link_b))
                        for x in ir.loop_closures)
        tendons.extend(replace(x, name=rename("tendon", x.name), joints=tuple((p(n), coef) for n, coef in x.joints))
                       for x in ir.tendons)
    link_names = {link.name for link in links}
    for mount in c.mounts:
        for a, b in mount.exclude:
            if a == b or a not in link_names or b not in link_names:
                raise AssetError(f"Composition part {mount.child!r} at {mount.at!r}: invalid excluded pair {(a, b)!r}")
    frame_names = {frame.name for frame in frames}
    for frame in c.frames:
        if frame.name in frame_names or frame.link not in link_names:
            raise AssetError(f"Composition part {c.root!r}: invalid or duplicate exported frame {frame.name!r}")
        frame_names.add(frame.name)
        frames.append(frame)
    root = ordered[c.root]
    # A fixed mount also welds its fixed descendants to the opposite part.
    # Record those pairs explicitly for engines that don't filter by weld ID.
    welded = _cross_part_weld_pairs(links, joints, namespaces["link"], root.root)
    filt = replace(filt, exclude_pairs=tuple(dict.fromkeys((*filt.exclude_pairs, *welded))))
    keyframes = _merge_keyframes(c, ordered, prefixes)
    default_keyframe = c.default_keyframe if c.default_keyframe in keyframes else None
    from ._controllers import controller_defaults, prefix_controllers

    controllers = {}
    for part, selected in ordered.items():
        for name, row in prefix_controllers(selected.controllers, prefixes[part]).items():
            if name in controllers:
                raise AssetError(f"Composition part {part!r} duplicates controller {name!r}")
            controllers[name] = row
    for name, row in controller_defaults(c.controllers).items():
        controllers[name] = {**controllers.get(name, {}), **row}
    controllers = controller_defaults(controllers, links=link_names | frame_names,
                                      joints={j.name for j in joints if j.type in SCALAR_JOINT_TYPES})
    ir = AssetIR(root.name, root.root, tuple(links), tuple(joints), tuple(frames), tuple(actuators), tuple(couplings),
                 tuple(closures), tuple(tendons), filt, keyframes=keyframes, default_keyframe=default_keyframe,
                 controllers=controllers, fixed_sum_drives=tuple(fixed_sum), spatial_tendon_drives=tuple(spatial),
                 frozen_joints={prefixes[part] + name: q for part, source in ordered.items()
                                for name, q in source.frozen_joints.items()})
    ir = at_default_keyframe(ir)
    if c.interface is not None:
        _validate_interface(c.root, c.interface, ir)
    object.__setattr__(ir, '_quality_parts', quality_parts)
    return bind(ir, resources) if resources else ir, names


def at_default_keyframe(ir):
    """Express joint origins at the default key without changing absolute-coordinate FK."""
    from ._resources import replace_ir

    if ir.default_keyframe is None:
        return ir
    initial = ir.keyframes[ir.default_keyframe]
    return replace_ir(ir, joints=tuple(replace(j, origin=compose_pose(j.origin, joint_motion_pose(j, initial[j.name])),
                                              default_position=initial[j.name])
                                     if j.name in initial and j.default_position != initial[j.name] else j for j in ir.joints))


def _merge_keyframes(c, irs, prefixes):
    overrides = {m.child: m.keyframes for m in c.mounts if m.keyframes != "source"}
    keys = {part: overrides.get(part, ir.keyframes) for part, ir in irs.items()}
    defaults = {part: {j.name: j.default_position for j in ir.joints if j.type in SCALAR_JOINT_TYPES}
                for part, ir in irs.items()}

    def validate(positions, allowed, subject):
        if not isinstance(positions, Mapping):
            raise AssetError(f"Composition {subject} keyframes must be a mapping")
        for key, row in positions.items():
            if not isinstance(key, str) or not key or not isinstance(row, Mapping):
                raise AssetError(f"Composition {subject}: invalid keyframe {key!r}")
            for joint, value in row.items():
                if joint not in allowed or isinstance(value, bool) or not isinstance(value, (int, float)) or not isfinite(value):
                    raise AssetError(f"Composition {subject} keyframe {key!r}: invalid scalar position for {joint!r}")

    for part, table in keys.items():
        validate(table, defaults[part], f"part {part!r}")
    merged_defaults = {prefixes[part] + joint: value for part, row in defaults.items() for joint, value in row.items()}
    validate(c.keyframes, merged_defaults, "recipe")
    names = dict.fromkeys((*keys[c.root], *(key for table in keys.values() for key in table), *c.keyframes))
    if merged_defaults:
        if not isinstance(c.default_keyframe, str) or not c.default_keyframe:
            raise AssetError("Composition default_keyframe must be a nonempty name")
        names.setdefault(c.default_keyframe, None)
    result = {}
    for key in sorted(names):
        merged = {}
        for part, ir in irs.items():
            table = keys[part]
            local = {**defaults[part], **table.get(ir.default_keyframe or "home", {}), **table.get(key, {})}
            merged.update((prefixes[part] + joint, value) for joint, value in local.items())
        result[key] = {**merged, **c.keyframes.get(key, {})}
    return result


class CompositionMismatch(AssetError):
    """A native realization failed its build-time check against the graft."""


def check_realization(graft: AssetIR, realized: AssetIR, names: NameMap, *, toolchain=(), transport_losses=(),
                      inputs=(), native_differences=(), state_by_name=False) -> ConsistencyReport:
    """Compare native structure, collision eligibility and keys against the graft.

    Only adapters that bind every portable state row by name may opt into
    comparing the bound order instead of the raw native order.
    """
    from . import _stat_cache as cache
    from ._consistency import compare_cached, compare_features
    from .asset import ConsistencyReport
    from ._rename import rename_ir
    from .source_selection import comparison_source

    if state_by_name:
        # A native alias or a discarded world wrapper must not hide a duplicate
        # in the raw rows used by the adapter's binding.
        duplicates = _state_name_duplicates(realized)
        if duplicates:
            return ConsistencyReport("composition", False, (*duplicates, *native_differences))
    realized, joint_aliases = comparison_source(graft, realized, {}, {})
    if state_by_name:
        realized, problems = _portable_state_order(graft, rename_ir(realized, joint_aliases, {}))
        if problems:
            return ConsistencyReport("composition", False, (*problems, *native_differences))
        joint_aliases = {}
    skip_velocity = {loss.item for loss in transport_losses if loss.feature == "joint_velocity_limit"}
    if skip_velocity:
        # These are explicitly reported by the ordinary MJCF exporter;
        # the realization check should not turn that same loss into a refusal.
        from ._resources import replace_ir

        graft = replace_ir(graft, joints=tuple(
            replace(j, limits=replace(j.limits, velocity=None)) if j.name in skip_velocity and j.limits else j
            for j in graft.joints))
    identity = json.dumps((7, graft.to_dict(), realized.to_dict(), dict(names), toolchain, inputs, native_differences, state_by_name),
                          sort_keys=True, separators=(",", ":"))
    file = cache.entry(cache.cache_dir("composition-consistency"), identity)
    cached = cache.read(file)
    if isinstance(cached, list) and all(isinstance(item, str) for item in cached):
        return ConsistencyReport("composition", not cached, tuple(cached))
    problems = list(compare_cached(graft, realized, joint_aliases))
    if not problems:
        problems.extend(text for feature, _, text in compare_features(graft, realized, joint_aliases, {}, physics=True, render=False)
                        if feature not in {"collision", "collision_filter"})

    def owner(*links):
        return ", ".join("/".join(names[link]) for link in links if link in names)

    expected, actual = eligible_pairs(graft), eligible_pairs(realized)
    for a, b in sorted(expected ^ actual):
        status = "missing" if (a, b) in expected else "unexpected"
        problems.append(f"{status} eligible collision pair {a!r}, {b!r} ({owner(a, b)})")
    realized = rename_ir(realized, joint_aliases, {})
    problems.extend(_semantic_differences(graft, realized))
    if graft.default_keyframe != realized.default_keyframe:
        problems.append(f"default keyframe: expected {graft.default_keyframe!r}, got {realized.default_keyframe!r}")
    for key in sorted(graft.keyframes.keys() | realized.keyframes.keys()):
        left, right = graft.keyframes.get(key), realized.keyframes.get(key)
        if (left is None or right is None or left.keys() != right.keys()
                or any(not isclose(x, right[joint], rel_tol=5e-6, abs_tol=1e-8) for joint, x in left.items())):
            problems.append(f"keyframe {key!r}: expected {left!r}, got {right!r}")
    problems.extend(native_differences)
    cache.write(file, problems)
    return ConsistencyReport("composition", not problems, tuple(problems))


def certify_realization(composition, actual, label, *, state_by_name=False, **check_options):
    """Check a native readback and apply the composition's build/replay policy."""
    from warnings import warn

    report = check_realization(composition.ir, actual, composition.names, state_by_name=state_by_name, **check_options)
    if not report.ok:
        message = f"{label}: realization of {composition.ir.name!r} differs from its graft: {'; '.join(report.problems)}"
        if composition.replaying:
            normalized = _comparison_for_replay(composition.ir, actual)
            if state_by_name:
                normalized, _ = _portable_state_order(composition.ir, normalized)
            _check_state_layout(_state_layout(composition.ir), normalized, composition.ir.name)
        elif composition.strict:
            raise CompositionMismatch(message)
        warn(message, UserWarning, stacklevel=3)
    return report


def _state_name_duplicates(ir):
    return tuple(f"duplicate native {kind} name {name!r} ({count} rows)"
                 for kind, rows in (("link", ir.links), ("joint", ir.joints))
                 for name, count in sorted(Counter(row.name for row in rows).items()) if count > 1)


def _portable_state_order(expected, actual):
    """Return bound row order only for an exact, unique name bijection."""
    from ._resources import replace_ir

    problems = []
    for kind, reference, values in (("link", expected.links, actual.links),
                                    ("joint", expected.joints, actual.joints)):
        before, after = (Counter(row.name for row in rows) for rows in (reference, values))
        for name in sorted(before.keys() | after.keys()):
            if before[name] != after[name] or before[name] != 1:
                problems.append(f"{kind} {name!r}: name-bound rows require one on each side; "
                                f"got {before[name]} graft, {after[name]} realized")
    if problems:
        return actual, problems  # Replay can still apply its ordinary layout policy.

    def ordered(reference, values):
        found = {value.name: value for value in values}
        return tuple(found[row.name] for row in reference)

    return replace_ir(actual, links=ordered(expected.links, actual.links),
                      joints=ordered(expected.joints, actual.joints)), ()


def _comparison_for_replay(expected, actual):
    from ._rename import rename_ir
    from .source_selection import comparison_source

    actual, aliases = comparison_source(expected, actual, {}, {})
    return rename_ir(actual, aliases, {})


def require_part_constraints(canonical, selected, consumer, name):
    """A collision variant cannot redefine the closed chain used by the graft check."""
    for field, label, key in (("loop_closures", "loop closure", lambda c: c.name),
                              ("couplings", "joint coupling", lambda c: c.follower)):
        expected = {key(c): c for c in getattr(canonical, field)}
        actual = {key(c): c for c in getattr(selected, field)}
        for item, constraint in expected.items():
            if actual.get(item) != constraint:
                raise CompositionMismatch(f"{consumer}: part {name!r} selected source must preserve {label} {item!r}")


def _semantic_differences(expected, actual):
    def close(a, b):
        return isclose(a, b, rel_tol=1e-5, abs_tol=1e-7)

    def same_pose(a, b):
        return (all(close(x, y) for x, y in zip(a.position, b.position)) and
                any(all(close(x, sign * y) for x, y in zip(a.quat, b.quat)) for sign in (1, -1)))

    def same_coupling(a, b):
        return (a.leader == b.leader and close(a.offset, b.offset)
                and (a.leader is None or close(a.multiplier, b.multiplier)))

    def same_closure(a, b):
        if (a.link_a, a.link_b) == (b.link_b, b.link_a):
            b = replace(b, link_a=b.link_b, link_b=b.link_a, anchor_a=b.anchor_b, anchor_b=b.anchor_a)
        if (a.link_a, a.link_b, a.kind) != (b.link_a, b.link_b, b.kind):
            return False
        if a.kind == "point":
            return all(close(x, y) for pa, pb in ((a.anchor_a, b.anchor_a), (a.anchor_b, b.anchor_b))
                       for x, y in zip(pa.position, pb.position))
        return same_pose(compose_pose(a.anchor_a, inverse(a.anchor_b)),
                         compose_pose(b.anchor_a, inverse(b.anchor_b)))

    def same_interval(a, b):
        if a is None or b is None:
            return a is b
        return all(close(x, y) for x, y in zip(a, b))

    joints_a, joints_b = ({j.name: j for j in ir.joints} for ir in (expected, actual))

    def same_tendon(a, b):
        def binding(tendon):
            out = {}
            for joint, coefficient in tendon.joints:
                out[joint] = out.get(joint, 0.) + coefficient
            return out

        left, right = binding(a), binding(b)
        return (left.keys() == right.keys() and all(close(x, right[joint]) for joint, x in left.items())
                and close(a.stiffness, b.stiffness) and close(a.damping, b.damping)
                and same_interval(a.range, b.range)
                and ((a.stiffness == b.stiffness == 0.) or
                     same_interval(a.spring_length or (0., 0.), b.spring_length or (0., 0.))))

    # FK checks positions, not passive joint coefficients. Contact eligibility
    # and keyframes are compared separately by check_realization.
    for name in sorted(joints_a.keys() & joints_b.keys()):
        for field in ("default_position", "damping", "friction", "armature", "stiffness", "springref"):
            if not close(getattr(joints_a[name], field), getattr(joints_b[name], field)):
                yield f"joint {name!r}: {field} differs from the graft"
    if expected.deformable_rest != actual.deformable_rest:
        yield "deformable rest representation differs from the graft"

    for field, label, key, equal in (
        ("frames", "semantic frame", lambda x: x.name, lambda a, b: a.link == b.link and same_pose(a.origin, b.origin)),
        ("couplings", "joint coupling", lambda x: x.follower, same_coupling),
        ("loop_closures", "loop closure", lambda x: x.name, same_closure),
        ("tendons", "fixed tendon", lambda x: x.name, same_tendon),
    ):
        groups = tuple(getattr(ir, field) for ir in (expected, actual))
        for origin, group in zip(("graft", "realized"), groups):
            for name, count in sorted(Counter(map(key, group)).items()):
                if count > 1:
                    yield f"duplicate {label} {name!r} in {origin} ({count} rows)"
        before, after = ({key(x): x for x in group} for group in groups)
        # Realizations can have extra sites (e.g. generated closure anchors).
        keys = before.keys() if field == "frames" else before.keys() | after.keys()
        for name in sorted(keys):
            if name not in before or name not in after or not equal(before[name], after[name]):
                yield f"{label} {name!r}: missing or differs from the graft"


def decode_interface(data):
    """Read a manifest interface with frame-local xyz/wxyz poses."""
    from ..scene._codec import decode

    if not isinstance(data, Mapping) or set(data) != {"role", "frames"} or not isinstance(data["frames"], Mapping):
        raise ValueError("interface must contain role and frames objects")
    frames = {}
    for name, value in data["frames"].items():
        if not isinstance(value, Mapping) or "link" not in value:
            raise ValueError(f"interface frame {name!r} requires a link")
        if "pose" in value:
            pose = value["pose"]
            if len(pose) != 7:
                raise ValueError(f"interface frame {name!r} pose must have seven xyz/wxyz components")
            frames[name] = Frame(name, value["link"], Pose(tuple(pose[:3]), tuple(pose[3:])))
        else:
            frames[name] = decode({**value, "name": name}, Frame)
    return PartInterface(data["role"], frames)


def _document(c):
    from ..scene._codec import encode
    from ..scene.spec import AssetSourceValue

    return {"root": c.root, "parts": {name: part.to_dict() for name, part in c.parts.items()},
            **({"controllers": c.controllers} if c.controllers else {}),
            **{key: dict(getattr(c, key)) for key in ("min_visual_quality", "min_collision_quality") if getattr(c, key)},
            "mounts": encode(c.mounts, tuple[Mount, ...]), "frames": encode(c.frames, tuple[Frame, ...]),
            "keyframes": c.keyframes, "default_keyframe": c.default_keyframe,
            "interface": encode(c.interface, PartInterface | None),
            "sources": encode(c.sources, Mapping[str, AssetSourceValue]), "strict": c.strict}


def _from_document(data, *, replaying=True):
    from ..scene._codec import decode
    from ..scene.spec import AssetSourceValue
    from .asset import Asset

    def part(value):
        return Asset.load(value) if isinstance(value, str) else Asset.from_dict(value, replaying=replaying)

    interface = data.get("interface")
    return Composition(data["root"], {name: part(value) for name, value in data["parts"].items()},
                       decode(data["mounts"], tuple[Mount, ...]), decode(data.get("frames", []), tuple[Frame, ...]),
                       data.get("keyframes", {}), data.get("default_keyframe", "home"),
                       decode_interface(interface) if interface is not None else None,
                       decode(data.get("sources", {}), Mapping[str, AssetSourceValue]), data.get("strict", True),
                       controllers=data.get("controllers", {}),
                       min_visual_quality=data.get("min_visual_quality", {}),
                       min_collision_quality=data.get("min_collision_quality", {}))


def _state_layout(ir):
    from ..state.layout import joint_slices

    return {"bodies": [link.name for link in ir.links],
            "joints/DoFs": [[name, *coords] for name, coords in joint_slices(ir).items()],
            "actuator count": len(ir.actuators)}


def _check_state_layout(recorded, ir, name):
    if recorded is not None:
        actual = _state_layout(ir)
        if changed := [key for key in actual if recorded.get(key) != actual[key]]:
            raise CompositionMismatch(f"Incompatible replay state for {name!r}: {', '.join(changed)} differ from the recording")
