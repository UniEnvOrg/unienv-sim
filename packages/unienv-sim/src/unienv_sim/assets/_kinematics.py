"""Export pose math and FK fallback for pivots, references and non-scalar joints.

The shared state FK handles the scalar zero-reference subset. Full-IR FK stays
here until that implementation supports the importer's additional joint data.
"""
from __future__ import annotations

import math

import numpy as np

from ..scene.spec import Pose


def qmul(a, b):
    w, x, y, z = a
    s, u, v, t = b
    return (w*s-x*u-y*v-z*t, w*u+x*s+y*t-z*v, w*v-x*t+y*s+z*u, w*t+x*v-y*u+z*s)


def rotation(q):
    w, x, y, z = np.asarray(q) / np.linalg.norm(q)
    return np.array([[1-2*(y*y+z*z), 2*(x*y-w*z), 2*(x*z+w*y)],
                     [2*(x*y+w*z), 1-2*(x*x+z*z), 2*(y*z-w*x)],
                     [2*(x*z-w*y), 2*(y*z+w*x), 1-2*(x*x+y*y)]])


def quaternion(matrix):
    # Recover even near 180 degrees by using the largest diagonal component.
    m = np.asarray(matrix)
    k = np.array([[m[0,0]-m[1,1]-m[2,2], m[0,1]+m[1,0], m[0,2]+m[2,0], m[2,1]-m[1,2]],
                  [m[0,1]+m[1,0], m[1,1]-m[0,0]-m[2,2], m[1,2]+m[2,1], m[0,2]-m[2,0]],
                  [m[0,2]+m[2,0], m[1,2]+m[2,1], m[2,2]-m[0,0]-m[1,1], m[1,0]-m[0,1]],
                  [m[2,1]-m[1,2], m[0,2]-m[2,0], m[1,0]-m[0,1], np.trace(m)]])
    _, v = np.linalg.eigh(k)
    x, y, z, w = v[:, -1]
    return (w, x, y, z) if w >= 0 else (-w, -x, -y, -z)


def compose(a, b):
    return Pose(tuple(np.asarray(a.position) + rotation(a.quat) @ b.position), qmul(a.quat, b.quat))


def inverse(pose):
    w, x, y, z = pose.quat
    q = (w, -x, -y, -z)
    return Pose(tuple(-rotation(q) @ pose.position), q)


def matrix(pose):
    result = np.eye(4)
    result[:3, :3] = rotation(pose.quat)
    result[:3, 3] = pose.position
    return result


def motion(joint, value):
    if joint.type == "floating":
        return value if isinstance(value, Pose) else Pose()
    if joint.type == "fixed":
        return Pose()
    if joint.type == "planar":
        if not isinstance(value, (tuple, list, np.ndarray)):
            return Pose()
        normal = np.asarray(joint.axis) / np.linalg.norm(joint.axis)
        u = np.cross(normal, np.eye(3)[np.argmin(np.abs(normal))])
        u /= np.linalg.norm(u)
        a, b, theta = value
        quat = (math.cos(theta/2), *(normal * math.sin(theta/2)))
        pivot = np.asarray(getattr(joint, "pivot", (0, 0, 0)))
        return Pose(tuple(a*u + b*np.cross(normal, u) + pivot - rotation(quat) @ pivot), quat)
    if joint.type == "spherical":
        q = value if value is not None else Pose().quat
    else:
        axis = np.asarray(joint.axis) / np.linalg.norm(joint.axis)
        delta = value - joint.default_position
        if joint.type == "prismatic":
            return Pose(tuple(axis * delta))
        q = (math.cos(delta/2), *(axis * math.sin(delta/2)))
    p = np.asarray(getattr(joint, "pivot", (0, 0, 0)))
    return Pose(tuple(p - rotation(q) @ p), q)


def fk(ir, positions=None, root=Pose()):
    positions = positions or {}
    joints = ir.movable_joints
    if all(j.type != "planar" and not j.default_position and not any(getattr(j, "pivot", ())) for j in joints):
        from ..state.kinematics import body_poses_from_joints

        q = []
        for j in joints:
            if j.type == "floating":
                pose = positions.get(j.name, Pose())
                q.extend((*pose.position, *pose.quat))
            elif j.type == "spherical":
                q.extend(positions.get(j.name, Pose().quat))
            else:
                q.append(positions.get(j.name, 0.))
        rows = body_poses_from_joints(ir, np.asarray([(*root.position, *root.quat)], dtype=float),
                                     np.asarray([q], dtype=float))[0]
        return {l.name: Pose(tuple(row[:3]), tuple(row[3:])) for l, row in zip(ir.links, rows)}
    result = {ir.root: root}
    for j in ir.joints:
        value = positions.get(j.name, None if j.type == "spherical" else j.default_position)
        result[j.child] = compose(compose(result[j.parent], j.origin), motion(j, value))
    return result


def tensor(inertia):
    x, y, z, xy, xz, yz = inertia
    return np.array([[x, xy, xz], [xy, y, yz], [xz, yz, z]])
