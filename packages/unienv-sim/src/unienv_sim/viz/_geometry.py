"""Small, dependency-free tessellations for debug shapes (world-space triangles)."""

from functools import lru_cache

from unienv_interface.backends import NumpyComputeBackend

import numpy as np

from ..state.kinematics import _rotate


@lru_cache(maxsize=None)
def _unit_ball(subdivisions):
    ring = np.array([[1, 0, 0], [0, 1, 0], [-1, 0, 0], [0, -1, 0]])
    triangles = np.array([[ring[i], ring[(i + 1) % 4], [0, 0, 1]] for i in range(4)] +
                         [[ring[(i + 1) % 4], ring[i], [0, 0, -1]] for i in range(4)], dtype=float)
    for _ in range(subdivisions):
        a, b, c = triangles.transpose(1, 0, 2)
        ab, bc, ca = a + b, b + c, c + a
        triangles = np.array([[a, ab, ca], [ab, b, bc], [ca, bc, c], [ab, bc, ca]])
        triangles = triangles.transpose(0, 2, 1, 3).reshape(-1, 3, 3)
        triangles /= np.linalg.norm(triangles, axis=-1, keepdims=True)
    return triangles


_theta = np.arange(8) * (2 * np.pi / 8)


def _tube(start, end, radius, tip_radius):
    axis = end - start
    length = np.linalg.norm(axis, axis=-1, keepdims=True)
    axis = axis / np.where(length > 0, length, 1)
    tangent = np.cross(axis, np.eye(3)[np.argmin(np.abs(axis), axis=-1)])
    norm = np.linalg.norm(tangent, axis=-1, keepdims=True)
    tangent /= np.where(norm > 0, norm, 1)
    ring = (np.cos(_theta)[:, None] * tangent[..., None, :] +
            np.sin(_theta)[:, None] * np.cross(axis, tangent)[..., None, :])
    a, b = start[..., None, :] + max(0, radius) * ring, end[..., None, :] + max(0, tip_radius) * ring
    aa, bb = np.roll(a, -1, axis=-2), np.roll(b, -1, axis=-2)
    tris = [np.stack((a, aa, b), -2), np.stack((aa, a, np.broadcast_to(start[..., None, :], a.shape)), -2)]
    if tip_radius > 0:
        tris += [np.stack((aa, bb, b), -2), np.stack((b, bb, np.broadcast_to(end[..., None, :], b.shape)), -2)]
    return np.concatenate(tris, axis=-3)


def _arrow(start, end, width):
    delta = end - start
    distance = np.linalg.norm(delta, axis=-1, keepdims=True)
    head = np.minimum(distance * 0.4, width * 4)
    neck = end - delta * (head / np.where(distance > 0, distance, 1))
    return np.concatenate((_tube(start, neck, width / 2, width / 2), _tube(neck, end, width * 1.25, 0)), axis=-3)


def surfaces(kind, data, color):
    """Yield (env, triangle, vertex, xyz) surfaces and their RGBA, with broadcastable env axis."""
    if kind == "arrow" and data["width"] > 0:
        yield _arrow(data["start"], data["end"], data["width"]), color
    elif kind == "frame" and data["scale"] > 0:
        pose, scale = data["pose"], data["scale"]
        directions = _rotate(pose[:, None, 3:], np.eye(3), NumpyComputeBackend)
        for i, rgb in enumerate(np.eye(3)):
            yield _arrow(pose[:, :3], pose[:, :3] + directions[:, i] * scale, 0.06 * scale), (*rgb, 1)
    elif kind == "points" and data["size"] > 0:
        positions = data["positions"]
        triangles = positions[:, :, None, None, :] + _unit_ball(0) * (data["size"] / 2)
        yield triangles.reshape(len(positions), -1, 3, 3), color
    elif kind == "lines" and data["width"] > 0:
        segments, radius = data["segments"], data["width"] / 2
        yield _tube(segments[:, :, 0], segments[:, :, 1], radius, radius).reshape(len(segments), -1, 3, 3), color
    elif kind == "sphere" and data["radius"] > 0:
        yield data["center"][:, None, None, :] + data["radius"] * _unit_ball(2), color
    elif kind == "mesh":
        vertices, faces = data["vertices"], data["faces"]
        yield vertices[np.arange(len(vertices))[:, None, None], faces], color
