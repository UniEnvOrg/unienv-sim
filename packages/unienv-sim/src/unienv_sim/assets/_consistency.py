"""Cross-format structural, inertial and FK parity checks."""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, replace

import numpy as np

from .ir import MINIMAL_LINK_INERTIAL


@dataclass(frozen=True)
class Difference:
    feature: str
    item: str
    field: str
    expected: object
    actual: object
    tolerance: str = "exact"
    source: object = None
    detail: str = ""
    # Export loss entries can address a qualified item or its local name.
    loss_items: tuple[str, ...] = ()

    def __str__(self):
        detail = f"; {self.detail}" if self.detail else ""
        return (f"{self.item}: {self.field}: expected {value_text(self.expected)}, got {value_text(self.actual)} "
                f"(tolerance: {self.tolerance}){detail}")


def value_text(value):
    def plain(v):
        if isinstance(v, (np.ndarray, np.generic)):
            return v.tolist()
        if isinstance(v, tuple):
            return tuple(plain(item) for item in v)
        if isinstance(v, list):
            return [plain(item) for item in v]
        return v

    return repr(plain(value))


def _diff(feature, item, field, expected, actual, *, obj=None, tolerance="exact", detail="", loss_items=()):
    return Difference(feature, item, field, expected, actual, tolerance, getattr(obj, "source", None), detail, loss_items)


def compare(expected, actual, joint_map=None, body_map=None, *, physics=True, samples=5):
    """Legacy text presentation for caller-supplied asset consistency reports."""
    return tuple(map(str, compare_structure(expected, actual, joint_map, body_map, physics=physics, samples=samples)))


def compare_cached(expected, actual, joint_map=None, body_map=None, *, physics=True):
    """Reuse a supplied-source structural check across loads of identical IRs.

    ``compare_structure`` depends on IR values, not resource file contents; the
    caller still imports each source with all its dependency checks. Include
    source format (it changes tolerances), all authored locations and aliases.
    Like the structural check itself, the key excludes geometry payloads;
    geometry/texture feature checks do not use this cache.
    """
    import json

    from . import _stat_cache as cache

    def compare_now():
        return compare(expected, actual, joint_map, body_map, physics=physics)

    try:
        # Bump the schema when comparison rules or FK semantics change.
        def structure(ir):
            # compare_structure only reads link identity/provenance, gravity
            # and inertia, joint data and FK. Copy the links without their
            # potentially huge triangle streams before encoding that input.
            return replace(ir, links=tuple(replace(link, visuals=(), collisions=()) for link in ir.links)).to_dict()

        key = json.dumps((4, structure(expected), structure(actual), joint_map, body_map, physics),
                         sort_keys=True, separators=(",", ":"), allow_nan=False)
        file = cache.entry(cache.cache_dir("consistency"), key)
        data = cache.read(file)
    except (OSError, TypeError, ValueError, KeyError):
        return compare_now()
    if isinstance(data, list) and all(isinstance(item, str) for item in data):
        return tuple(data)
    result = compare_now()
    cache.write(file, result)
    return result


def compare_structure(expected, actual, joint_map=None, body_map=None, *, physics=True, samples=5):
    from ..state.kinematics import link_pose_map

    joint_map, body_map = joint_map or {}, body_map or {}
    problems = []

    def add(feature, item, field, before, after, **kwargs):
        problems.append(_diff(feature, item, field, before, after, **kwargs))

    def align(kind, original, supplied, mapping):
        for origin, values in (("authored", original), ("supplied", supplied)):
            for name, count in sorted(Counter(row.name for row in values).items()):
                if count > 1:
                    add(kind, name, f"{origin} name multiplicity", 1, count)
        src = {value.name: value for value in supplied}
        for name in sorted(mapping.keys() - src.keys()):
            add(kind, name, "name map source", "present", "absent")
        dst = {mapping.get(k, k): v for k, v in src.items()}
        if len(dst) != len(src):
            add(kind, kind, "name map cardinality", len(src), len(dst))
        authored = {v.name: v for v in original}
        for name in sorted(authored.keys() - dst.keys()):
            add(kind, name, "name", name, None, obj=authored[name])
        for name in sorted(dst.keys() - authored.keys()):
            add(kind, name, "name", None, name)
        return dst

    def close(a, b, atol=1e-7):
        return np.allclose(a, b, rtol=1e-5, atol=atol)

    def tolerance(atol):
        return f"rtol=1e-5, atol={atol:.6g}"

    links = align("body", expected.links, actual.links, body_map)
    joints = align("joint", expected.joints, actual.joints, joint_map)
    root = body_map.get(actual.root, actual.root)
    if expected.root != root:
        add("root_link", expected.root, "root", expected.root, root, obj=expected.links[0] if expected.links else None)
    comparable = not problems
    for j in expected.joints:
        if j.name not in joints:
            continue
        other = joints[j.name]
        pair = tuple(body_map.get(n, n) for n in (other.parent, other.child))
        if (j.parent, j.child) != pair:
            add("joint_pivot", j.name, "parent/child tree", (j.parent, j.child), pair, obj=j)
            comparable = False
        scalar = {"continuous", "revolute"}
        if j.type != other.type and not {j.type, other.type} <= scalar:
            add("joint_type", j.name, "type", j.type, other.type, obj=j)
            comparable = False
        a, b = j.limits, other.limits
        va, vb = ((x.lower, x.upper) if x else (-np.inf, np.inf) for x in (a, b))
        if not close(va, vb):
            add("joint_limits", j.name, "position limits", va, vb, obj=j, tolerance=tolerance(1e-7))
        if physics:
            if not close((j.stiffness, j.springref), (other.stiffness, other.springref)):
                add("joint_spring", j.name, "passive spring (stiffness, rest)", (j.stiffness, j.springref),
                    (other.stiffness, other.springref), obj=j, tolerance=tolerance(1e-7))
            if j.actuator_gravity_compensation != other.actuator_gravity_compensation:
                add("actuator_gravity_compensation", j.name, "actuator gravity compensation",
                    j.actuator_gravity_compensation, other.actuator_gravity_compensation, obj=j)
            for field in ("effort", "velocity", "effort_range"):
                va, vb = getattr(a, field, None), getattr(b, field, None)
                if va != vb and (va is None or vb is None or not close(va, vb)):
                    add(f"joint_{field}_limit", j.name, f"{field} limits", va, vb, obj=j, tolerance=tolerance(1e-7))
    if physics:
        for link in expected.links:
            if link.name not in links:
                continue
            other = links[link.name]
            if not close(link.gravity_compensation, other.gravity_compensation):
                add("gravity_compensation", link.name, "gravity compensation", link.gravity_compensation,
                    other.gravity_compensation, obj=link, tolerance=tolerance(1e-7))
            a, b = link.inertial, other.inertial
            # Generated native files carry the explicit common floor. Accept
            # exactly that floor for a marked massless child, not auto mass or
            # an arbitrary inertial. Two marked IR links still compare as None.
            if link.fixed_massless and b is not None:
                a = MINIMAL_LINK_INERTIAL
            if other.fixed_massless and a is not None:
                b = MINIMAL_LINK_INERTIAL
            if (a is None) != (b is None):
                add("inertia", link.name, "inertial presence", a is not None, b is not None, obj=link)
            if a is None or b is None:
                continue
            # Native formats serialize principal moments and a principal-axis
            # quaternion, and pose rounding couples every tensor component.
            # USD uses float32; MuJoCo's native writer uses six decimal digits.
            fmt = actual.provenance.source_format if actual.provenance else None
            precision = {"mjcf": 4e-6, "usd": 4 * np.finfo(np.float32).eps}.get(fmt, 0.)
            scale = max(max(map(abs, a.inertia)), max(map(abs, b.inertia)))
            for field, atol in (("mass", 1e-9), ("com", 1e-7), ("inertia", 1e-9 + precision * scale)):
                va, vb = getattr(a, field), getattr(b, field)
                if not close(va, vb, atol):
                    add("inertia", link.name, f"inertial.{field}", va, vb, obj=link, tolerance=tolerance(atol))
    if comparable:
        from ..scene.spec import Pose

        rng = np.random.default_rng(0)
        failed = set()
        authored = {l.name: l for l in expected.links}
        # The native MJCF writer rounds numbers to six significant digits;
        # compare rotation geometrically with a per-edge decimal error budget.
        mjcf = bool(actual.provenance and actual.provenance.source_format == "mjcf")
        depths = {expected.root: 0}
        position_budget = {expected.root: 0.}
        for j in expected.joints:
            depths[j.child] = 1 + depths.get(j.parent, 0)
            position_budget[j.child] = position_budget.get(j.parent, 0.) + depths[j.child] * (
                np.linalg.norm(j.origin.position) + np.linalg.norm(j.pivot)) * 3e-6
        for sample in range(samples):
            q = {}
            for j in expected.movable_joints:
                if j.type == "spherical":
                    v = rng.normal(size=4)
                    q[j.name] = tuple(v / np.linalg.norm(v))
                elif j.type == "floating":
                    v = rng.normal(size=4)
                    q[j.name] = Pose(tuple(rng.uniform(-1., 1., size=3)), tuple(v / np.linalg.norm(v)))
                elif j.type == "planar":
                    q[j.name] = tuple(rng.uniform(-1., 1., size=3))
                else:
                    lo, hi = (j.limits.lower, j.limits.upper) if j.limits else (-np.inf, np.inf)
                    lo = lo if np.isfinite(lo) else min(j.default_position, hi) - 1
                    hi = hi if np.isfinite(hi) else max(j.default_position, lo) + 1
                    q[j.name] = rng.uniform(lo, hi) if lo < hi else lo
            a = link_pose_map(expected, q)
            b = link_pose_map(actual, {joints[k].name: v for k, v in q.items()})
            for canonical, native in links.items():
                ap, bp = a[canonical], b[native.name]
                qa, qb = np.asarray(ap.quat), np.asarray(bp.quat)
                qa, qb = qa / np.linalg.norm(qa), qb / np.linalg.norm(qb)
                delta = min(np.linalg.norm(qa - qb), np.linalg.norm(qa + qb))
                angular = 4 * np.arcsin(min(1., delta / 2))
                angle_limit = 1e-6 + (4e-6 * depths.get(canonical, 0) if mjcf else 0.)
                p_limit = 1e-7 + (position_budget.get(canonical, 0.) if mjcf else 0.)
                checks = (("position", ap.position, bp.position, close(ap.position, bp.position, p_limit), tolerance(p_limit)),
                          ("rotation", ap.quat, bp.quat, angular <= angle_limit, f"angular error ≤ {angle_limit:.6g} rad"))
                for field, va, vb, equal, tol in checks:
                    if (canonical, field) not in failed and not equal:
                        add("fk", canonical, f"forward kinematics {field}", va, vb, obj=authored[canonical],
                            tolerance=tol, detail=f"reference sample {sample} (RNG seed 0)")
                        failed.add((canonical, field))
    return tuple(problems)


def compare_features(expected, actual, joint_map, body_map, *, physics, render):
    for d in compare_feature_values(expected, actual, joint_map, body_map, physics=physics, render=render):
        yield d.feature, d.item, str(d)


def compare_feature_values(expected, actual, joint_map, body_map, *, physics, render):
    """Yield (loss feature, authored item, detail) for non-kinematic model parity.

    Group labels need not survive conversion: compare the permitted pair relation.
    Embedded PBR without an explicit IR override has no portable scalar descriptor.
    """
    from collections import defaultdict
    from dataclasses import fields
    from functools import lru_cache
    from hashlib import sha256
    import re

    from ._resources import resolve

    def close(a, b):
        return np.allclose(a, b, rtol=1e-5, atol=1e-7)

    def geom_name(name, prefix, ir):
        # The MJCF exporter allocates globally unique native names. Only strip
        # its known generated prefix in an actual MJCF export.
        if ir is actual and ir.provenance and ir.provenance.source_format == "mjcf":
            return re.sub(fr"^{prefix}_[0-9]+_", "", name)
        return name

    if physics:
        widths = {"fixed": (0, 0), "spherical": (4, 3), "floating": (7, 6), "planar": (3, 3)}

        def joint_slices(ir, aliases):
            qpos = qvel = 0
            result = {}
            for j in ir.joints:
                nq, nv = widths.get(j.type, (1, 1))
                if nq:
                    result[aliases.get(j.name, j.name)] = (qpos, qpos + nq, qvel, qvel + nv)
                qpos += nq
                qvel += nv
            return result

        expected_joints = {j.name: j for j in expected.joints}
        sl_a, sl_b = joint_slices(expected, {}), joint_slices(actual, joint_map)
        for name in sorted(sl_a.keys() & sl_b.keys()):
            if sl_a[name] != sl_b[name]:
                yield _diff("joint_layout", name, "qpos/qvel slices", sl_a[name], sl_b[name], obj=expected_joints[name])

        def drives(ir, aliases):
            d = defaultdict(dict)
            for a in ir.actuators:
                d[aliases.get(a.joint, a.joint)][a.name] = a
            return d

        for origin, ir in (("authored", expected), ("supplied", actual)):
            for name, count in sorted(Counter(a.name for a in ir.actuators).items()):
                if count > 1:
                    yield _diff("actuator", name, f"{origin} name multiplicity", 1, count)
        tolerance = "rtol=1e-5, atol=1e-7"
        drives_a, drives_b = drives(expected, {}), drives(actual, joint_map)
        for joint in sorted(drives_a.keys() | drives_b.keys()):
            group, candidates = drives_a.get(joint, {}), drives_b.get(joint, {})
            used = set()
            for name, a in group.items():
                b = candidates.get(name)
                if b is None and len(group) == 1 and len(candidates) == 1:
                    b = next(iter(candidates.values()))
                if b is None:
                    yield _diff("actuator", name, "actuator joint binding", joint, None, obj=a)
                    continue
                used.add(b.name)
                for feature, attrs in (("actuator", ("kind",)), ("actuator_gains", ("kp", "kd")),
                                       ("actuator_transmission", ("gear", "control_scale", "effort_gain", "effort_bias")),
                                       ("actuator_limits", ("effort_limit", "velocity_limit", "ctrl_range"))):
                    for f in attrs:
                        x, y = getattr(a, f), getattr(b, f)
                        numerical = isinstance(x, (int, float, tuple)) and isinstance(y, (int, float, tuple))
                        equal = close(x, y) if numerical else x == y
                        if not equal:
                            yield _diff(feature, name, f, x, y, obj=a, tolerance=tolerance if numerical else "exact")
            for name in sorted(candidates.keys() - used):
                yield _diff("actuator", name, "actuator joint binding", None, joint, obj=expected_joints.get(joint))

        def collision(ir, aliases):
            f = ir.collision_filter
            own, groups = {}, {}
            for link in ir.links:
                for g in link.collisions:
                    k = aliases.get(link.name, link.name), geom_name(g.name, "collision", ir)
                    own[k] = g
                    groups[k] = frozenset((*g.groups, *(group for group, links in f.groups.items() if link.name in links)))
            excluded = {frozenset(pair) for pair in f.group_exclusions}
            pairs = {frozenset(aliases.get(n, n) for n in pair) for pair in f.exclude_pairs}
            if not f.parent_child_collisions:
                pairs.update(frozenset((aliases.get(j.parent, j.parent), aliases.get(j.child, j.child)))
                             for j in ir.joints if j.parent != "world")

            @lru_cache(maxsize=4096)
            def blocked(a, b):
                return any(frozenset((x, y)) in excluded for x in a for y in b)

            return own, groups, pairs, blocked

        own, groups_a, pairs, blocked = collision(expected, {})
        actual_own, groups_b, actual_pairs, actual_blocked = collision(actual, body_map)
        for key in sorted(own.keys() ^ actual_own.keys()):
            before, after = own.get(key), actual_own.get(key)
            yield _diff("collision", "/".join(key), "collider presence", before is not None, after is not None,
                        obj=before, loss_items=(key[1],))
        keys = sorted(own.keys() & actual_own.keys())
        for i, a in enumerate(keys):
            for b in keys[:i]:
                if a[0] == b[0]:
                    continue
                pair = frozenset((a[0], b[0]))
                allowed = not (pair in pairs or blocked(groups_a[a], groups_a[b]))
                reloaded = not (pair in actual_pairs or actual_blocked(groups_b[a], groups_b[b]))
                if allowed != reloaded:
                    yield _diff("collision_filter", "/".join(a), "contact eligibility", allowed, reloaded,
                                obj=own[a], detail=f"other collider: {'/'.join(b)} at {own[b].source}",
                                loss_items=("/".join(sorted(pair)), expected.name))

    if render:
        from .ir import Mesh

        vis = {(body_map.get(l.name, l.name), geom_name(g.name, "visual", actual)): g
               for l in actual.links for g in l.visuals}

        def pixel_digest(payload, mode="RGBA"):
            from io import BytesIO

            from PIL import Image

            try:
                with Image.open(BytesIO(payload)) as image:
                    pixels = image.convert(mode)
                    return sha256(str(pixels.size).encode() + pixels.tobytes()).hexdigest()
            except (OSError, ValueError):
                return None

        @lru_cache(maxsize=128)
        def embedded(path, opaque=False):
            if path.suffix.lower() not in (".gltf", ".glb"):
                return None
            try:
                from base64 import b64decode
                from urllib.parse import unquote, unquote_to_bytes, urlsplit

                from pygltflib import GLTF2
                from .importers.gltf import _material

                gltf = GLTF2().load(str(path))

                def uri_bytes(uri):
                    if uri.startswith("data:"):
                        header, _, content = uri.partition(",")
                        content = unquote_to_bytes(content)
                        return b64decode(content) if header.endswith(";base64") else content
                    parts = urlsplit(uri)
                    if not parts.scheme and not parts.netloc:
                        return (path.parent / unquote(parts.path)).read_bytes()
                    raise ValueError("non-local glTF resource")

                @lru_cache(maxsize=4)
                def buffer_bytes(index):
                    uri = gltf.buffers[index].uri
                    return uri_bytes(uri) if uri else gltf.binary_blob()

                def image_ref(image):
                    if image.uri:
                        payload = uri_bytes(image.uri)
                    elif image.bufferView is not None:
                        view = gltf.bufferViews[image.bufferView]
                        offset = view.byteOffset or 0
                        payload = buffer_bytes(view.buffer)[offset:offset + view.byteLength]
                    else:
                        return None
                    digest = pixel_digest(payload, "RGB" if opaque else "RGBA")
                    return f"@gltf-pixels:{digest}" if digest is not None else None

                return _material(gltf, [p for mesh in gltf.meshes for p in mesh.primitives],
                                 [image_ref(image) for image in gltf.images])
            except (ImportError, ValueError, OSError, TypeError, AttributeError, IndexError):
                return None

        @lru_cache(maxsize=256)
        def digest(path, mode="RGBA"):
            try:
                return pixel_digest(path.read_bytes(), mode)
            except (OSError, ImportError):
                return None

        for link in expected.links:
            for a in link.visuals:
                material = a.material
                if material is None:
                    continue
                b = vis.get((link.name, a.name))
                other_material = b.material if b else None
                is_embedded = other_material is None and b is not None and isinstance(b.geometry, Mesh)
                if is_embedded:
                    other_material = embedded(resolve(actual, b.geometry.path))
                if other_material is None:
                    yield _diff("material", f"{link.name}/{a.name}", "PBR binding", material.name or "present", None,
                                obj=material if material.source else a, loss_items=(a.name,))
                    continue
                for f in fields(material):
                    x, y = getattr(material, f.name), getattr(other_material, f.name)
                    if f.name in ("name", "source", "bake"):
                        continue
                    tolerance = "exact"
                    if f.name.endswith("_texture"):
                        tolerance = "identical decoded RGBA pixels"
                        if x and y:
                            # Opaque alpha is not sampled. Still compare every
                            # used RGB byte; don't waive changes to the texture.
                            opaque = f.name == "base_color_texture" and material.alpha_mode == other_material.alpha_mode == "opaque"
                            mode = "RGB" if opaque else "RGBA"
                            if is_embedded:
                                other_texture = getattr(embedded(resolve(actual, b.geometry.path), opaque), f.name)
                                other_digest = other_texture.removeprefix("@gltf-pixels:") if other_texture else None
                            else:
                                other_digest = digest(resolve(actual, y), mode)
                            d = digest(resolve(expected, x), mode)
                            tolerance = f"identical decoded {mode} pixels"
                            identical = d is not None and d == other_digest
                            x, y = f"{x} (pixel digest {d})", f"{y} (pixel digest {other_digest})"
                        else:
                            identical = x is None and y is None
                    elif isinstance(x, (int, float, tuple)) and isinstance(y, (int, float, tuple)):
                        tolerance = "rtol=1e-5, atol=1e-7"
                        identical = close(x, y)
                    else:
                        identical = x == y
                    if not identical:
                        yield _diff("material", f"{link.name}/{a.name}", f"PBR.{f.name}", x, y,
                                    obj=material if material.source else a, tolerance=tolerance, loss_items=(a.name,))
