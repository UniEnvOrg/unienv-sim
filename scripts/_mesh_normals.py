"""Crease-aware visual shading for the standalone OBJ generators."""
# SPDX-License-Identifier: Apache-2.0

from math import cos, pi

import numpy as np

# Smooth segmented walls without rounding the thread ridges, chamfers or rims.
CREASE_ANGLE_DEG = 30


def corner_normals(mesh):
    """Area-weighted normal of the local smooth faces at each triangle corner."""
    normals = mesh.face_normals
    adjacent = mesh.vertex_faces[mesh.faces]  # face, corner, neighbour; padded with -1
    dots = np.einsum("fi,fcni->fcn", normals, normals[adjacent])
    smooth = (adjacent >= 0) & (dots >= cos(CREASE_ANGLE_DEG * pi / 180))
    smooth |= adjacent == np.arange(len(normals))[:, None, None]
    weighted = normals * mesh.area_faces[:, None]
    total = np.einsum("fcn,fcni->fci", smooth, weighted[adjacent])
    # Zero-area Boolean triangles have no face normal. Borrow the largest
    # incident triangle at each corner without changing the mesh topology.
    for i, j in np.argwhere(np.linalg.norm(total, axis=2) == 0):
        faces = adjacent[i, j]
        faces = faces[faces >= 0]
        largest = faces[mesh.area_faces[faces].argmax()]
        total[i, j] = normals[largest] if mesh.area_faces[largest] > 0 else (0., 0., 1.)
    result = total / np.linalg.norm(total, axis=2, keepdims=True)
    if not np.isfinite(result).all():
        raise ValueError("Non-finite OBJ corner normal")
    return result
