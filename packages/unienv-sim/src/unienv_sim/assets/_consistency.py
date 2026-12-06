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
        for link in expected.links:
            if link.name not in links:
                continue
            a, b = link.inertial, links[link.name].inertial
            if (a is None) != (b is None) or (a and b and not (
                close(a.mass, b.mass, 1e-9) and close(a.com, b.com) and close(a.inertia, b.inertia, 1e-9)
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
