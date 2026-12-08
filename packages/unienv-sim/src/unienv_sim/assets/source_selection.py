"""Ranked source policy; conversion loss features are not diagnostic codes."""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, fields, is_dataclass, replace
from math import isclose
from pathlib import Path
from typing import Optional

from ..scene.alternatives import Selection
from ..scene.parity import ParityRefusal
from .convert import Role
from .ir import Provenance

from .loss_policy import APPEARANCE, ASSET_RULES, AUTHORING, DIAGNOSTIC_RULES, PHYSICS_ONLY


# Render transports need geometry and stable link identity, not a solver tree.
# Link poses and mount poses remain canonical on both sides of a hosted build.
_RENDER_JOINT_PROJECTIONS = frozenset({
    "joint", "joint_coupling", "joint_default", "joint_layout", "joint_limits", "joint_pivot", "joint_type",
    "usd_disabled_joint", "usd_joint", "usd_joint_limits", "usd_joint_loop", "usd_spherical_limits",
    "planar_dof_decomposition", "planar_dynamics_decomposition", "articulation_membership",
})


def loss_fallbacks(report, role, *, proxy=False, native_features=(), restored=None, accepted=(), consumer=None, ranked=True):
    """Project typed loss decisions to the consuming role, not to the file extension."""
    for loss in report.entries:
        feature = loss.feature
        if role == "physics" and feature in APPEARANCE or role == "render" and feature in PHYSICS_ONLY:
            continue
        base = f"asset.{feature}"
        rule_id = f"{base}.{loss.action}"
        detail = loss.detail
        if role == "render" and feature in _RENDER_JOINT_PROJECTIONS | {"frame"}:
            projection = "frame" if feature == "frame" else "joint"
            rule_id = f"asset.render_{projection}_projection.exact"
        elif feature in native_features:
            rule_id = f"{base}.native_source"
        elif restored is not None and (repair := restored(loss)):
            if isinstance(repair, tuple):
                rule_id, detail = repair
            else:
                rule_id = f"{base}.restored"
        elif loss.category in {"exact", "mapped"} and f"{base}.{loss.category}" in ASSET_RULES.rules:
            rule_id = f"{base}.{loss.category}"
        item = ASSET_RULES.decide(rule_id, loss.item or "asset", detail=detail,
                                  consumer=consumer, role=role, accepted=accepted)
        if item.refusal is not None and item.refusal.code == "no_rule":
            item = replace(item, feature=base)
        elif item.counted and (loss.category == "refused" or (
                ranked and role is not None and feature not in APPEARANCE | AUTHORING)):
            item = replace(item, category="refused", refusal=ParityRefusal("unsupported", item.category))
        yield item


def diagnostic_fallbacks(diagnostics, role, *, consumer, accepted=(), ranked=True):
    for diagnostic in diagnostics:
        code = diagnostic.code
        if code not in DIAGNOSTIC_RULES:
            continue
        if role == "render" and code in {"INERTIA_REPAIRED", "GLTF_RIGID_MESH", "USD_INERTIA_COMPUTED",
                                         "MJCF_COLLISION_MESH_REPAIRED", "URDF_EXTENSION_IGNORED", "JOINT_LIMIT_INVERTED"}:
            continue
        rule = "asset.diagnostic." + code.lower()
        item = ASSET_RULES.decide(rule, diagnostic.element or "asset", detail=diagnostic.message,
                                  role=role, consumer=consumer, accepted=accepted)
        if ranked and code in {"JOINT_LIMIT_INVERTED", "MJCF_COLLISION_MESH_REPAIRED", "URDF_EXTENSION_IGNORED"}:
            item = replace(item, category="refused", refusal=ParityRefusal("unsupported", item.category))
        yield item


def comparison_source(expected, actual, joints, bodies, *, render_only=False):
    """Ignore an empty native world wrapper and importer-synthesized fixed-edge names.

    The physical link names remain intact, so verbatim asset attachments need
    no additional alias. Only a single identity edge can be contracted: fixed
    for physics, or an importer-generated USD free root for render-only use
    (the root transform is supplied by canonical state).
    """
    from ..scene.spec import Pose
    from ._resources import replace_ir

    if actual.root == "world" and bodies.get(actual.root, actual.root) != expected.root:
        world = next((link for link in actual.links if link.name == actual.root), None)
        children = [joint for joint in actual.joints if joint.parent == actual.root]
        detachable = (len(children) == 1 and (children[0].type == "fixed" or
                      (render_only and children[0].type == "floating" and actual.provenance is not None
                       and actual.provenance.source_format == "usd" and children[0].name.startswith("__usd_"))))
        if (world is not None and not (world.visuals or world.collisions or world.inertial)
                and detachable and children[0].origin == Pose()
                and bodies.get(children[0].child, children[0].child) == expected.root
                and not any(frame.link == world.name for frame in actual.frames)
                and not any(world.name in (loop.link_a, loop.link_b) for loop in actual.loop_closures)
                and not any(world.name in pair for pair in actual.collision_filter.exclude_pairs)
                and not any(world.name in members for members in actual.collision_filter.groups.values())):
            actual = replace_ir(actual, root=children[0].child,
                                links=tuple(link for link in actual.links if link is not world),
                                joints=tuple(joint for joint in actual.joints if joint != children[0]))
    if actual.provenance is not None and actual.provenance.source_format in {"mjcf", "usd"}:
        # Unlike movable joints, fixed edge names in these imports may be
        # synthesized from link names. They don't occupy state slices.
        fixed = {(joint.parent, joint.child): joint.name for joint in expected.joints if joint.type == "fixed"}
        joints = dict(joints)
        for joint in actual.joints:
            pair = bodies.get(joint.parent, joint.parent), bodies.get(joint.child, joint.child)
            if joint.type == "fixed" and pair in fixed:
                joints.setdefault(joint.name, fixed[pair])
    return actual, joints


def _equal(a, b):
    if type(a) is type(b) and is_dataclass(a):
        return all(_equal(getattr(a, f.name), getattr(b, f.name)) for f in fields(a) if f.compare)
    if isinstance(a, (tuple, list)) and isinstance(b, (tuple, list)):
        return len(a) == len(b) and all(_equal(x, y) for x, y in zip(a, b))
    if isinstance(a, Mapping) and isinstance(b, Mapping):
        return a.keys() == b.keys() and all(_equal(a[k], b[k]) for k in a)
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return isclose(a, b, rel_tol=1e-5, abs_tol=1e-7)
    return a == b


def dynamics_differences(expected, actual, *, collision=True):
    """Meaning not covered by the tree, drive and contact eligibility comparison."""
    def match(left, right, key, kind):
        a, b = ({key(x): x for x in values} for values in (left, right))
        for name in sorted(a.keys() | b.keys()):
            if not _equal(a.get(name), b.get(name)):
                yield f"{kind} {name!r} differs: {a.get(name)!r} versus {b.get(name)!r}"

    joints = {joint.name: joint for joint in actual.joints}
    for joint in expected.joints:
        for field in ("default_position", "damping", "friction", "armature"):
            a, b = getattr(joint, field), getattr(joints[joint.name], field)
            if not _equal(a, b):
                yield f"joint {joint.name!r} {field} differs: {a!r} versus {b!r}"
    for key, kind in (("frames", "frame"), ("couplings", "coupling"), ("loop_closures", "loop closure"), ("tendons", "tendon")):
        yield from match(getattr(expected, key), getattr(actual, key),
                         lambda x: x.follower if key == "couplings" else x.name, kind)
    if collision:
        links = {link.name: link for link in actual.links}
        for link in expected.links:
            before = {geom.name: geom for geom in link.collisions}
            after = {geom.name: geom for geom in links[link.name].collisions}
            for name in sorted(before.keys() & after.keys()):
                a, b = before[name], after[name]
                for field in ("origin", "contact", "mesh_approximation"):
                    if not _equal(getattr(a, field), getattr(b, field)):
                        yield f"collision {link.name!r}/{name!r} {field} differs"
                if type(a.geometry) is not type(b.geometry) or not _equal(a.geometry, b.geometry):
                    # Different filenames can encode equivalent or deliberately
                    # different meshes. Do not compare path spellings as geometry.
                    from .ir import Mesh

                    if not (isinstance(a.geometry, Mesh) and isinstance(b.geometry, Mesh)
                            and _equal(a.geometry.scale, b.geometry.scale)
                            and _equal(a.geometry.reference, b.geometry.reference)):
                        yield f"collision {link.name!r}/{name!r} geometry differs"
    if bool(expected.deformable_rest) != bool(actual.deformable_rest):
        yield "deformable rest representation differs"


def collision_variant(expected, actual):
    """Separate authored collision-shape changes from non-geometry differences."""
    from functools import lru_cache
    from os.path import relpath

    from ._resources import resolve, resource_files
    from .ir import Mesh, file_hash

    @lru_cache(maxsize=None)
    def contents(root):
        return {"" if path == root else relpath(path, root.parent): file_hash(file)
                for path, file in resource_files(root).items()}

    def same_ref(a, b):
        try:
            return contents(resolve(expected, a)) == contents(resolve(actual, b))
        except (OSError, ValueError):
            return False

    def same_shape(a, b):
        if isinstance(a, Mesh) and isinstance(b, Mesh):
            return _equal(a, replace(b, path=a.path)) and same_ref(a.path, b.path)
        return _equal(a, b)

    def same_visual(a, b):
        if not _equal(a.origin, b.origin) or not same_shape(a.geometry, b.geometry):
            return False
        if a.material is None or b.material is None:
            return a.material is b.material
        refs = {f.name: getattr(a.material, f.name) for f in fields(a.material) if f.name.endswith("_texture")}
        for name, first in refs.items():
            second = getattr(b.material, name)
            if bool(first) != bool(second) or first and not same_ref(first, second):
                return False
        return _equal(a.material, replace(b.material, **refs))

    def groups(ir, link, geom):
        return frozenset(geom.groups) | frozenset(g for g, members in ir.collision_filter.groups.items()
                                                  if link in members or f"{link}/{geom.name}" in members)

    def same_settings(a, b, link):
        return _equal(a.contact, b.contact) and groups(expected, link, a) == groups(actual, link, b)

    problems, changed = [], []
    left, right = expected.collision_filter, actual.collision_filter
    def pair_set(pairs):
        return {frozenset(pair) for pair in pairs}
    if (left.parent_child_collisions != right.parent_child_collisions or
            pair_set(left.exclude_pairs) != pair_set(right.exclude_pairs) or
            pair_set(left.group_exclusions) != pair_set(right.group_exclusions)):
        problems.append("collision filter policy differs")
    native = {link.name: link for link in actual.links}
    if expected.deformable_rest or actual.deformable_rest:
        problems.append("collision-only variants require a rigid asset")
    for link in expected.links:
        other = native[link.name]
        av, bv = {geom.name: geom for geom in link.visuals}, {geom.name: geom for geom in other.visuals}
        if av.keys() != bv.keys() or any(not same_visual(av[n], bv[n]) for n in av):
            problems.append(f"visual geometry or material differs on link {link.name!r}")
        a, b = link.collisions, other.collisions
        if len(a) == len(b):
            same_contact = all(same_settings(x, y, link.name) for x, y in zip(a, b))
        else:
            # A one-to-many decomposition has no one-to-one correspondence.
            # Inherit one unambiguous contact policy for the whole link.
            same_contact = bool(a and b) and all(same_settings(x, y, link.name) for x in a for y in b)
        if not same_contact:
            problems.append(f"collider presence or contact settings differ on link {link.name!r}")
        elif len(a) != len(b) or any(not _equal(x.origin, y.origin) or x.mesh_approximation != y.mesh_approximation
                                    or not same_shape(x.geometry, y.geometry) for x, y in zip(a, b)):
            changed.append((link.name, a, b))
    if problems or not changed:
        return tuple(problems), {}
    from .loaded_parity import collision_hull_metrics

    return (), {name: collision_hull_metrics(expected, actual, a, b) for name, a, b in changed}


def consumer_keys(backend, role, families, variant=None):
    families = tuple(f for f in families if f not in (backend, "*"))
    return (*((f"{backend}.{variant}",) if variant else ()),
            *((f"{backend}:{role}",) if role else ()), backend,
            *(f"{f}:{role}" for f in families if role), *families,
            *((f"*:{role}",) if role else ()), "*")


def installed_keys(backends):
    known = {"*", "*:physics", "*:render"}
    for spec in backends.values():
        if spec.render:
            known.update(f"{spec.name}.{variant}" for variant in spec.render.capabilities.renderers)
        for role in ("physics", "render"):
            if getattr(spec, role):
                for name in (spec.name, *spec.families):
                    known.update((name, f"{name}:{role}"))
    return known


@dataclass(frozen=True)
class AssetSelection:
    """A ranked asset choice, including source provenance and rejected higher options."""
    source_key: str
    role: Optional[Role]
    target: Optional[str]
    selection: Selection[Path]
    canonical: Optional[Provenance]
    source: Optional[Provenance]
    resolved_path: Path
    native: bool
    considered: tuple[dict, ...] = ()
    collision_variant: Optional[dict] = None

    def to_metadata(self):
        from dataclasses import asdict

        items = self.selection.fallbacks
        fallbacks = [item for item in items if item.is_fallback]
        # As in the build ledger, a retained native feature is a decision, not a fallback.
        return {**self.selection.to_metadata(), "consumer": self.selection.consumer, "role": self.role,
                "source_key": self.source_key, "target": self.target, "path": str(self.resolved_path) if self.resolved_path is not None else None,
                "native": self.native, "canonical": asdict(self.canonical) if self.canonical else None,
                "source": asdict(self.source) if self.source else None,
                "fallbacks": [str(item) for item in fallbacks], "fallback_items": [asdict(item) for item in fallbacks],
                "decisions": [asdict(item) for item in items], "considered": list(self.considered),
                **({"collision_variant": self.collision_variant} if self.collision_variant else {})}
