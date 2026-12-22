"""The generated cameras and mounts need separate normals across sharp edges."""
import re
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[3]


@pytest.mark.parametrize("part", [
    "cameras/zed_mini", "cameras/zed_2", "cameras/zed_2i",
    "mounts/droid_zed_mini_wrist_mount", "mounts/kinova_gen3_a50_adapter",
    "mounts/allegro_fr3_adapter", "mounts/aloha_fr3_adapter",
    "mounts/leap_v1_fr3_adapter", "mounts/umi_gripper_fr3_adapter",
])
def test_compiled_mount_normals(part):
    mj = pytest.importorskip("mujoco")
    xml, = (ROOT / "library/robots/parts" / part).glob("*.xml")
    model = mj.MjModel.from_xml_path(str(xml))
    visible = (model.geom_group != 3) & (model.geom_type == mj.mjtGeom.mjGEOM_MESH)
    assert visible.any()
    for i in np.unique(model.geom_dataid[visible]):
        first = model.mesh_faceadr[i]
        rows = slice(first, first + model.mesh_facenum[i])
        faces = model.mesh_face[rows]
        xyz = model.mesh_vert[faces + model.mesh_vertadr[i]].astype(float)
        normals = model.mesh_normal[model.mesh_facenormal[rows] + model.mesh_normaladr[i]]
        np.testing.assert_allclose(np.linalg.norm(normals, axis=2), 1., atol=1e-6)
        edges = np.roll(xyz, -1, axis=1) - xyz
        cross = np.cross(edges[:, 0], edges[:, 1])
        area2 = np.linalg.norm(cross, axis=1)
        dot = np.einsum("fcj,fj->fc", normals, cross)
        best = np.full(model.mesh_vertnum[i], -np.inf)
        np.maximum.at(best, faces, dot)
        assert (best > 0).all()
        # MuJoCo's float32 recentering can flip the winding of Boolean slivers
        # below 0.1 µm altitude. Check all other corners, not just the best one.
        stable = area2 > 1e-7 * np.linalg.norm(edges, axis=2).max(axis=1)
        assert (dot[stable] > .5 * area2[stable, None]).all()


def test_add_obj_normals_preserves_bytes(tmp_path):
    pytest.importorskip("trimesh")
    pytest.importorskip("scipy")
    # The collinear face borrows incident normals at its first two corners;
    # the third vertex has only the degenerate face, so it falls back to +Z.
    original = (b"# visual\nv 0 0 0\nv 1 0 0\nv 0 0 1\nv 2 0 0\nvt .5 .5\n"
                b"usemtl cut\nf  1/1 2/1 3/1\nusemtl dark\nf 1 2 4  # 123\n")
    path = tmp_path / "part.obj"
    path.write_bytes(original)
    subprocess.run([sys.executable, ROOT / "scripts/add_obj_normals.py", path], check=True)
    result = path.read_bytes()
    normals = [line.split()[1:] for line in result.splitlines() if line.startswith(b"vn ")]
    np.testing.assert_allclose(np.asarray(normals, float), [[0, -1, 0]] * 5 + [[0, 0, 1]])
    stripped = re.sub(rb"^vn .*\n", b"", result, flags=re.MULTILINE)
    assert re.sub(rb"(\d)(/\d+)?/\/?\d+", rb"\1\2", stripped) == original


def test_zed_2_glass_clears_front_panel():
    mj = pytest.importorskip("mujoco")
    model = mj.MjModel.from_xml_path(str(ROOT / "library/robots/parts/cameras/zed_2/model.xml"))
    data = mj.MjData(model)
    mj.mj_forward(model, data)
    panel = data.geom("front_panel")
    mesh = model.geom("front_panel").dataid[0]
    start = model.mesh_vertadr[mesh]
    vertices = model.mesh_vert[start:start + model.mesh_vertnum[mesh]]
    front = panel.xpos[0] + (vertices @ panel.xmat.reshape(3, 3)[0]).max()
    for side in ("left", "right"):
        name = side + "_lens_glass"
        glass = model.geom(name)
        assert glass.contype[0] == glass.conaffinity[0] == 0
        # The +X end of the glass cylinder must not be coplanar with the panel.
        assert data.geom(name).xpos[0] + glass.size[1] - front == pytest.approx(.0001, abs=1e-7)
