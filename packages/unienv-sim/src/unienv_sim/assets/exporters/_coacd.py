"""Content-addressed CoACD pieces for unresolved MuJoCo collision requests."""
from hashlib import sha256
from zipfile import BadZipFile

import numpy as np

from ...plugins._metadata import installed_version
from ..cache_store import derived_file
from ..ir import TriangleMesh
from ._mesh import collision_mesh

_OPTIONS = {"seed": 0, "threshold": 0.05}


def cache_inputs():
    # Keep both the mesh cache and any enclosing MJCF export tied to the toolchain.
    return (1, tuple(_OPTIONS.items()), *(installed_version(p) for p in ("coacd", "trimesh", "numpy", "scipy")))


def _indexed(vertices, faces):
    if (vertices.ndim != 2 or vertices.shape[1] != 3 or len(vertices) < 4
            or faces.ndim != 2 or faces.shape[1] != 3 or not len(faces)
            or faces.dtype.kind not in "iu" or faces.min() < 0 or faces.max() >= len(vertices)
            or not np.isfinite(vertices).all()):
        raise ValueError("expected finite 3-D indexed triangles")


def _read_pieces(path):
    import trimesh

    try:
        with np.load(path, allow_pickle=False) as data:
            count = len(data.files) // 2
            if not count or len(data.files) != 2 * count:
                raise ValueError("no valid CoACD pieces")
            result = []
            for i in range(count):
                v, f = data[f"v{i}"], data[f"f{i}"]
                _indexed(v, f)
                hull = trimesh.Trimesh(v, f, process=False)
                if not hull.is_volume:
                    raise ValueError(f"CoACD piece {i} is not a closed positive-volume hull")
                result.append(hull)
            return result
    except (BadZipFile, EOFError, KeyError, TypeError) as exc:
        raise ValueError("invalid cached CoACD pieces") from exc


def decompose(out, shape):
    import coacd
    import trimesh

    # Ignore normals, materials and UV splits. Mesh resources have already been
    # decoded into the geom-local frame with reference transform and scale.
    geometry = shape if isinstance(shape, TriangleMesh) else collision_mesh(out, shape)
    vertices, faces = np.asarray(geometry.vertices), np.asarray(geometry.faces)
    _indexed(vertices, faces)
    surface = trimesh.Trimesh(vertices, faces, process=True, validate=True)
    surface.remove_unreferenced_vertices()
    v = np.asarray(surface.vertices, dtype="<f8", order="C")
    f = np.asarray(surface.faces, dtype="<i4", order="C")
    _indexed(v, f)
    if np.linalg.matrix_rank(v - v[0]) < 3:
        raise ValueError("a coplanar mesh cannot be decomposed into solid collision pieces")
    inputs = cache_inputs()
    digest = sha256(repr((inputs, v.shape, f.shape)).encode())
    digest.update(memoryview(v).cast("B"))
    digest.update(memoryview(f).cast("B"))

    def write(path):
        pieces = coacd.run_coacd(coacd.Mesh(v, f), **_OPTIONS)
        if not pieces:
            raise ValueError("CoACD produced no collision pieces")
        arrays = {}
        for i, (verts, faces) in enumerate(pieces):
            vertices, faces = np.asarray(verts, dtype="<f4"), np.asarray(faces)
            _indexed(vertices, faces)
            arrays[f"v{i}"] = vertices
            arrays[f"f{i}"] = faces.astype("<i4", copy=False)
        np.savez(path, **arrays)

    return derived_file("mjcf-coacd", digest.hexdigest(), ".npz", write, read=_read_pieces)
