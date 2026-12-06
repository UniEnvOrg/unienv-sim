"""Export-only pose, matrix and inertia conversion helpers."""
from __future__ import annotations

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


def tensor(inertia):
    x, y, z, xy, xz, yz = inertia
    return np.array([[x, xy, xz], [xy, y, yz], [xz, yz, z]])
