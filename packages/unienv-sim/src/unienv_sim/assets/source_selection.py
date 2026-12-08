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
from .ir import Mesh, Provenance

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


def _equal(a, b, *, rel_tol=1e-5, abs_tol=1e-7):
    def equal(x, y):
        return _equal(x, y, rel_tol=rel_tol, abs_tol=abs_tol)

    if type(a) is type(b) and is_dataclass(a):
        return all(equal(getattr(a, f.name), getattr(b, f.name)) for f in fields(a) if f.compare)
    if isinstance(a, (tuple, list)) and isinstance(b, (tuple, list)):
        return len(a) == len(b) and all(equal(x, y) for x, y in zip(a, b))
    if isinstance(a, Mapping) and isinstance(b, Mapping):
        return a.keys() == b.keys() and all(equal(a[k], b[k]) for k in a)
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return isclose(a, b, rel_tol=rel_tol, abs_tol=abs_tol)
    return a == b


def dynamics_differences(expected, actual, *, collision=True):
    """Meaning not covered by the tree, drive and contact eligibility comparison."""
    def equal(a, b):
        return _equal(a, b) if collision else _equal(a, b, rel_tol=1e-12, abs_tol=1e-14)

    def match(left, right, key, kind):
        a, b = ({key(x): x for x in values} for values in (left, right))
        for name in sorted(a.keys() | b.keys()):
            if not equal(a.get(name), b.get(name)):
                yield f"{kind} {name!r} differs: {a.get(name)!r} versus {b.get(name)!r}"

    joints = {joint.name: joint for joint in actual.joints}
    for joint in expected.joints:
        if joint.name not in joints:
            continue  # Structural comparison reports a missing edge.
        for field in ("default_position", "damping", "friction", "armature"):
            a, b = getattr(joint, field), getattr(joints[joint.name], field)
            if not equal(a, b):
                yield f"joint {joint.name!r} {field} differs: {a!r} versus {b!r}"
    for key, kind in (("frames", "frame"), ("couplings", "coupling"), ("loop_closures", "loop closure"), ("tendons", "tendon")):
        yield from match(getattr(expected, key), getattr(actual, key),
                         lambda x: x.follower if key == "couplings" else x.name, kind)
    if not collision:
        yield from match(expected.actuators, actual.actuators, lambda a: a.name, "actuator")
        for name in ("keyframes", "default_keyframe"):
            a, b = getattr(expected, name), getattr(actual, name)
            if not equal(a, b):
                yield f"{name} differs: {a!r} versus {b!r}"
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
                if not _same_shape(expected, actual, a.geometry, b.geometry):
                    yield f"collision {link.name!r}/{name!r} geometry differs"
    if bool(expected.deformable_rest) != bool(actual.deformable_rest):
        yield "deformable rest representation differs"


def _same_mesh_bytes(expected, actual, a, b):
    from ._resources import resolve
    from .ir import file_hash

    try:
        first, second = resolve(expected, a), resolve(actual, b)
        return first == second or file_hash(first) == file_hash(second)
    except (OSError, ValueError):
        return False


def _same_shape(expected, actual, a, b):
    if isinstance(a, Mesh) and isinstance(b, Mesh):
        return _equal(a, replace(b, path=a.path)) and _same_mesh_bytes(expected, actual, a.path, b.path)
    return _equal(a, b)


def native_mjcf_differences(expected, actual, joint_map, body_map):
    """Inspect public compiled MJCF data that the portable reader cannot express."""
    src, dst = expected.provenance, actual.provenance
    if dst is None or dst.source_format != "mjcf":
        return (), ()
    import mujoco as mj
    import numpy as np

    paths = (src.source_path if src and src.source_format == "mjcf" else None, dst.source_path)
    if paths[0] == paths[1]:
        return (), ()
    base, model = (mj.MjSpec.from_file(path).compile() if path is not None else None for path in paths)

    def pairs(m, names):
        if m is None:
            return set()
        # Explicit pairs bypass the ordinary geom masks. The IR only has the
        # latter, so check the native pair relation separately, at link level.
        return {frozenset(names.get(m.body(i).name, m.body(i).name) for i in m.geom_bodyid[[a, b]])
                for a, b in zip(m.pair_geom1, m.pair_geom2)}

    if pairs(base, {}) != pairs(model, body_map):
        return ("native explicit contact pair topology differs",), ()
    if model.nu != (base.nu if base is not None else len(expected.actuators)):
        return ("native actuator state layout differs",), ()

    differences = []

    def compare(label, field, a, b):
        if not np.array_equal(a, b):
            differences.append(f"{label} {field}: expected {np.asarray(a).tolist()!r}, got {np.asarray(b).tolist()!r}")

    # Native-specific parameters; portable inertia, passive dynamics and
    # drive terms are compared using the read-back IR above this layer.
    for kind, names, fields, defaults in (
        ("body", body_map, ("gravcomp", "margin"), (0., 0.)),
        ("joint", joint_map, ("stiffness", "stiffnesspoly", "springyield", "actgravcomp"), (0., 0., 0., 0)),
        ("tendon", {}, ("armature", "frictionloss", "stiffnesspoly", "dampingpoly"), (0., 0., 0., 0.)),
        ("actuator", {}, ("armature", "damping", "dampingpoly", "delay"), (0., 0., 0., 0.)),
    ):
        tag = "jnt" if kind == "joint" else kind
        count = "nu" if kind == "actuator" else f"n{tag}"
        obj_type = mj.mjtObj.__members__["mjOBJ_" + kind.upper()]
        for i in range(getattr(model, count)):
            name = mj.mj_id2name(model, obj_type, i) or f"__mj_{kind}_{i}"
            name = names.get(name, name)
            j = mj.mj_name2id(base, obj_type, name) if base is not None else -1
            # Match native unnamed elements in order when both sources use them.
            if j < 0 and base is not None and i < getattr(base, count) and name == f"__mj_{kind}_{i}":
                if mj.mj_id2name(base, obj_type, i) is None:
                    j = i
            for field, default in zip(fields, defaults):
                key = f"{tag}_{field}"
                b = getattr(model, key)[i]
                a = getattr(base, key)[j] if j >= 0 else np.full_like(b, default)
                compare(f"{kind} {name!r}", field, a, b)
            if kind == "joint":
                sl = slice(model.jnt_dofadr[i], model.jnt_dofadr[i + 1] if i + 1 < model.njnt else model.nv)
                b = model.dof_dampingpoly[sl]
                a = base.dof_dampingpoly[base.jnt_dofadr[j]:base.jnt_dofadr[j] + len(b)] if j >= 0 else np.zeros_like(b)
                compare(f"joint {name!r}", "dampingpoly", a, b)
    return (), tuple(differences)


def native_inertial_differences(expected, actual):
    """Report inertial deltas below the cross-format structural tolerance too."""
    native = {link.name: link.inertial for link in actual.links}
    for link in expected.links:
        a, b = link.inertial, native[link.name]
        if (a is None) != (b is None):
            yield f"body {link.name!r} inertial presence: expected {a is not None!r}, got {b is not None!r}"
        if a is None or b is None:
            continue
        for field in ("mass", "com", "inertia"):
            x, y = getattr(a, field), getattr(b, field)
            if not _equal(x, y, rel_tol=1e-12, abs_tol=1e-14):
                yield f"body {link.name!r} inertial.{field}: expected {x!r}, got {y!r}"


def collision_variant(expected, actual, *, native):
    """Check geometry eligibility and separate native contact parameters from shape evidence."""
    from functools import lru_cache
    from os.path import relpath

    from ._resources import resolve, resource_files
    from .ir import file_hash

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

    problems, changed, differences = [], [], []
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
            correspondence = zip(a, b)
            same_groups = all(groups(expected, link.name, x) == groups(actual, link.name, y)
                              for x, y in zip(a, b))
        else:
            # A decomposition has no one-to-one correspondence. The group
            # policy must be unambiguous for the whole link.
            correspondence = ((x, y) for x in a for y in b)
            same_groups = (bool(a and b) and len({groups(expected, link.name, x) for x in a} |
                                                {groups(actual, link.name, y) for y in b}) == 1)
        if not same_groups:
            problems.append(f"collider presence or contact groups differ on link {link.name!r}")
            continue
        if not native and len(a) != len(b) and any(not _equal(a[0].contact, x.contact, rel_tol=0, abs_tol=0) for x in a[1:]):
            problems.append(f"decomposition cannot inherit ambiguous canonical contact settings on link {link.name!r}")
            continue
        if native:
            differences.extend(f"collider {link.name!r}/{x.name!r} → {y.name!r} contact: expected {x.contact!r}, got {y.contact!r}"
                               for x, y in correspondence if not _equal(x.contact, y.contact, rel_tol=1e-12, abs_tol=1e-14))
        if len(a) != len(b) or any(not _equal(x.origin, y.origin) or x.mesh_approximation != y.mesh_approximation
                                   or not same_shape(x.geometry, y.geometry) for x, y in zip(a, b)):
            changed.append((link.name, a, b))
    if problems or not changed:
        return tuple(problems), {}, tuple(differences)
    from .loaded_parity import collision_hull_metrics

    return (), {name: collision_hull_metrics(expected, actual, a, b) for name, a, b in changed}, tuple(differences)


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
