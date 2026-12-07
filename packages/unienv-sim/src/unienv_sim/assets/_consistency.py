"""Cross-format structural, inertial and FK parity checks."""
from __future__ import annotations

import numpy as np

from ..state.kinematics import link_pose_map
from ._kinematics import rotation


def compare(expected, actual, joint_map=None, body_map=None, *, physics=True, samples=5):
    joint_map, body_map = joint_map or {}, body_map or {}
    problems = []

    def align(kind, original, supplied, mapping):
        plural = "bodies" if kind == "body" else "joints"
        src = {value.name: value for value in supplied}
        if unknown := mapping.keys() - src.keys():
            problems.append(f"unknown {kind} map sources: {sorted(unknown)}")
        dst = {mapping.get(k, k): v for k, v in src.items()}
        if len(dst) != len(src):
            problems.append(f"{kind} map is not one-to-one")
        expected_names = {v.name for v in original}
        if missing := expected_names - dst.keys():
            problems.append(f"missing {plural}: {sorted(missing)}")
        if extra := dst.keys() - expected_names:
            problems.append(f"unexpected {plural}: {sorted(extra)}")
        return dst

    def close(a, b, atol=1e-7):
        return np.allclose(a, b, rtol=1e-5, atol=atol)

    links = align("body", expected.links, actual.links, body_map)
    joints = align("joint", expected.joints, actual.joints, joint_map)
    if expected.root != body_map.get(actual.root, actual.root):
        problems.append("root link differs")
    comparable = not problems
    for j in expected.joints:
        if j.name not in joints:
            continue
        other = joints[j.name]
        if (j.parent, j.child) != tuple(body_map.get(n, n) for n in (other.parent, other.child)):
            problems.append(f"joint {j.name}: parent/child tree differs")
            comparable = False
        scalar = {"continuous", "revolute"}
        if j.type != other.type and not {j.type, other.type} <= scalar:
            problems.append(f"joint {j.name}: type differs ({j.type} vs {other.type})")
            comparable = False
        a = j.limits
        b = other.limits
        if not close((a.lower, a.upper) if a else (-np.inf, np.inf), (b.lower, b.upper) if b else (-np.inf, np.inf)):
            problems.append(f"joint {j.name}: position limits differ")
        if physics:
            for field in ("effort", "velocity"):
                va, vb = getattr(a, field, None), getattr(b, field, None)
                if va != vb and (va is None or vb is None or not close(va, vb)):
                    problems.append(f"joint {j.name}: {field} limits differ")
    if physics:
        def close_tensor(lhs, rhs):
            # MJCF writes the inertial quaternion and principal moments with
            # limited decimal precision. Converting back couples the entries.
            scale = max(max(map(abs, lhs)), max(map(abs, rhs))) if (
                actual.provenance and actual.provenance.source_format == "mjcf") else 0.
            return close(lhs, rhs, atol=1e-9 + 4e-6 * scale)

        for link in expected.links:
            if link.name not in links:
                continue
            a, b = link.inertial, links[link.name].inertial
            if (a is None) != (b is None) or (a and b and not (
                close(a.mass, b.mass, 1e-9) and close(a.com, b.com) and close_tensor(a.inertia, b.inertia)
            )):
                problems.append(f"body {link.name}: inertia differs")
    if comparable:
        rng = np.random.default_rng(0)
        failed_links = set()
        for _ in range(samples):
            q = {}
            for j in expected.movable_joints:
                if j.type == "spherical":
                    v = rng.normal(size=4)
                    q[j.name] = tuple(v / np.linalg.norm(v))
                elif j.type == "floating":
                    from ..scene.spec import Pose

                    v = rng.normal(size=4)
                    q[j.name] = Pose(tuple(rng.uniform(-1., 1., size=3)), tuple(v / np.linalg.norm(v)))
                elif j.type == "planar":
                    q[j.name] = tuple(rng.uniform(-1., 1., size=3))
                elif j.type != "floating":
                    lo, hi = (j.limits.lower, j.limits.upper) if j.limits else (-np.inf, np.inf)
                    lo = lo if np.isfinite(lo) else min(j.default_position, hi) - 1
                    hi = hi if np.isfinite(hi) else max(j.default_position, lo) + 1
                    q[j.name] = rng.uniform(lo, hi) if lo < hi else lo
            a = link_pose_map(expected, q)
            b = link_pose_map(actual, {joints[k].name: v for k, v in q.items()})
            for canonical, native in links.items():
                if not close(a[canonical].position, b[native.name].position) or not close(
                        rotation(a[canonical].quat), rotation(b[native.name].quat)):
                    failed_links.add(canonical)
        problems.extend(f"body {name}: forward kinematics differs" for name in sorted(failed_links))
    return tuple(problems)


def compare_features(expected, actual, joint_map, body_map, *, physics, render):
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

        sl_a, sl_b = joint_slices(expected, {}), joint_slices(actual, joint_map)
        for name in sorted(sl_a.keys() & sl_b.keys()):
            if sl_a[name] != sl_b[name]:
                yield "joint_layout", name, f"canonical joint slices changed from {sl_a[name]} to {sl_b[name]}"

        def drives(ir, aliases):
            d = defaultdict(dict)
            for actuator in ir.actuators:
                d[aliases.get(actuator.joint, actuator.joint)][actuator.name] = actuator
            return d

        drives_a, drives_b = drives(expected, {}), drives(actual, joint_map)
        for joint, group in drives_a.items():
            candidates = drives_b[joint]
            for name, a in group.items():
                b = candidates.get(name)
                if b is None and len(group) == 1 and len(candidates) == 1:
                    b = next(iter(candidates.values()))
                if b is None:
                    yield "actuator", name, f"actuator on joint {joint!r} missing"
                    continue
                if not close((a.kp, a.kd), (b.kp, b.kd)):
                    yield "actuator_gains", name, f"expected kp/kd {(a.kp, a.kd)}, got {(b.kp, b.kd)}"
                if a.kind != b.kind:
                    yield "actuator", name, f"actuator kind {a.kind!r} changed to {b.kind!r}"
                if a.gear != b.gear or not close((a.control_scale, a.effort_gain, a.effort_bias),
                                               (b.control_scale, b.effort_gain, b.effort_bias)):
                    yield "actuator_transmission", name, "actuator gear or control-to-effort mapping changed"
            if len(candidates) > len(group):
                yield "actuator", joint, "unexpected additional actuators"
        for joint in drives_b.keys() - drives_a.keys():
            if drives_b[joint]:
                yield "actuator", joint, "unexpected actuator target"

        def collision(ir, aliases):
            f = ir.collision_filter
            own = {}
            for link in ir.links:
                for g in link.collisions:
                    own[aliases.get(link.name, link.name), geom_name(g.name, "collision", ir)] = frozenset((*g.groups, *(group for group, links in f.groups.items() if link.name in links)))
            excluded = {frozenset(pair) for pair in f.group_exclusions}
            pairs = {frozenset(aliases.get(n, n) for n in pair) for pair in f.exclude_pairs}
            if not f.parent_child_collisions:
                pairs.update(frozenset((aliases.get(j.parent, j.parent), aliases.get(j.child, j.child)))
                             for j in ir.joints if j.parent != "world")

            @lru_cache(maxsize=4096)
            def blocked(a, b):
                return any(frozenset((x, y)) in excluded for x in a for y in b)

            return own, pairs, blocked

        own, pairs, blocked = collision(expected, {})
        actual_own, actual_pairs, actual_blocked = collision(actual, body_map)
        # When geometry labels differ, a topology-based comparison cannot silently assume they correspond.
        if own.keys() != actual_own.keys():
            missing = sorted(own.keys() - actual_own.keys())
            added = sorted(actual_own.keys() - own.keys())
            yield "collision", "", f"collider correspondence differs: {len(missing)} missing {missing[:3]!r}; {len(added)} new {added[:3]!r}"
        keys = sorted(own.keys() & actual_own.keys())
        changed = 0
        example = None
        for i, a in enumerate(keys):
            for b in keys[:i]:
                if a[0] == b[0]:
                    continue
                pair = frozenset((a[0], b[0]))
                if ((pair in pairs or blocked(own[a], own[b])) !=
                    (pair in actual_pairs or actual_blocked(actual_own[a], actual_own[b]))):
                    changed += 1
                    example = (a, b)
        if changed:
            yield "collision_filter", "", f"{changed} matched geom pairs changed contact eligibility; e.g. {example!r}"

    if render:
        from .ir import Mesh

        vis = {(body_map.get(l.name, l.name), geom_name(g.name, "visual", actual)): g
               for l in actual.links for g in l.visuals}

        def pixel_digest(payload):
            from io import BytesIO

            from PIL import Image

            try:
                with Image.open(BytesIO(payload)) as image:
                    rgba = image.convert("RGBA")
                    return sha256(str(rgba.size).encode() + rgba.tobytes()).hexdigest()
            except (OSError, ValueError):
                return None

        @lru_cache(maxsize=128)
        def embedded(path):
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
                    digest = pixel_digest(payload)
                    return f"@gltf-pixels:{digest}" if digest is not None else None

                return _material(gltf, [p for mesh in gltf.meshes for p in mesh.primitives],
                                 [image_ref(image) for image in gltf.images])
            except (ImportError, ValueError, OSError, TypeError, AttributeError, IndexError):
                return None

        @lru_cache(maxsize=256)
        def digest(path):
            try:
                return pixel_digest(path.read_bytes())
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
                    yield "material", a.name, f"explicit material on {link.name}/{a.name} has no verifiable PBR binding"
                    continue
                for f in fields(material):
                    x, y = getattr(material, f.name), getattr(other_material, f.name)
                    if f.name == "name":
                        continue
                    if f.name.endswith("_texture"):
                        if x and y:
                            other_digest = y.removeprefix("@gltf-pixels:") if is_embedded else digest(resolve(actual, y))
                            identical = (d := digest(resolve(expected, x))) is not None and d == other_digest
                        else:
                            identical = x is None and y is None
                    elif isinstance(x, (int, float, tuple)) and isinstance(y, (int, float, tuple)):
                        identical = close(x, y)
                    else:
                        identical = x == y
                    if not identical:
                        yield "material", a.name, f"{link.name}/{a.name}: PBR field {f.name!r} differs"
