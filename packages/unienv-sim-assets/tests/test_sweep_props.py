"""Check both the authored OBJ corner normals and MuJoCo's compiled result."""
import sys
from pathlib import Path
from runpy import run_path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[3]


def _alignment(triangles, normals):
    a, b, c = triangles.transpose(1, 0, 2)
    face = np.cross(b - a, c - a)
    face /= np.linalg.norm(face, axis=1, keepdims=True)
    return (face[:, None, :] * normals).sum(axis=2)


@pytest.mark.parametrize("texture_size", [None, (14, 14)])
def test_hollow_mesh_corner_normals(tmp_path, texture_size):
    pytest.importorskip("scipy")
    pytest.importorskip("PIL")
    sys.path.insert(0, str(ROOT / "scripts"))
    try:
        props = run_path(str(ROOT / "scripts/generate_sweep_props.py"))
    finally:
        sys.path.pop(0)
    mesh = props["tube"](7, 2, 4)
    path = tmp_path / "tube.obj"
    props["write_mesh"](path, mesh, texture_size)
    lines = path.read_text().splitlines()
    normals = np.array([line.split()[1:] for line in lines if line.startswith("vn ")], dtype=float)
    corners = [[s.split("/") for s in line.split()[1:]] for line in lines if line.startswith("f ")]
    assert all(bool(uv) == (texture_size is not None) for face in corners for _, uv, _ in face)
    indices = np.asarray(corners)[:, :, 2].astype(int) - 1
    actual = normals[indices]
    np.testing.assert_allclose(np.linalg.norm(actual, axis=2), 1.)
    assert (_alignment(mesh.triangles, actual) > .5).all()
    # At one rim vertex the top stays flat and the two neighbouring wall facets share a normal.
    rim = mesh.faces == mesh.faces[0, 0]
    unique = np.unique(actual[rim].round(6), axis=0)
    assert len(unique) == 2
    assert abs(unique[0] @ unique[1]) < 1e-6


def test_compiled_thread_normals():
    mj = pytest.importorskip("mujoco")
    model = mj.MjModel.from_xml_path(str(ROOT / "library/objects/props/nut_0/model.xml"))
    assert model.nmesh == 1
    dots = _alignment(model.mesh_vert[model.mesh_face], model.mesh_normal[model.mesh_facenormal])
    best = np.full(model.nmeshnormal, -np.inf)
    np.maximum.at(best, model.mesh_facenormal, dots)
    assert (best > 0).all()
    # An incorrectly generated +Z normal on a thread ridge agrees with one
    # flank but opposes the other. Require alignment for *every* corner too.
    assert (dots > .5).all()
