"""The staged sweep props' measurements, contacts and language, without a Hub dependency."""

import hashlib
import json
import runpy
import tomllib
from pathlib import Path

import numpy as np
import pytest

mj = pytest.importorskip("mujoco")
measure = runpy.run_path(str(Path(__file__).parents[1] / "measure_sweep_margin.py"))


def test_sweep_set():
    counts = {
        "coin": 3,
        "bottle_cap": 3,
        "washer": 3,
        "nut": 1,
        "receipt": 1,
        "cracker": 2,
        "crisp": 1,
        "toy_brick": 2,
        "pen_cap": 1,
        "eraser": 1,
        "sticky_notes": 1,
    }
    assert set(measure["NAMES"]) == {f"{category}_{i}" for category, n in counts.items() for i in range(n)}
    for category, mm in {
        "coin": [18, 24, 28],
        "bottle_cap": [26, 28, 38],
        "washer": [16, 24, 37],
        "cracker": [32, 36],
    }.items():
        for index, diameter in enumerate(mm):
            spec = measure["PROPS"] / f"{category}_{index}" / "package.toml"
            assert f"{diameter} mm" in tomllib.loads(spec.read_text())["metadata"]["description"]


@pytest.fixture(params=measure["NAMES"])
def prop(request):
    return request.param, measure["pad"](request.param)


def test_sweep_manifest_and_mass(prop):
    name, model = prop
    folder = measure["PROPS"] / name
    package = tomllib.loads((folder / "package.toml").read_text())
    hashes = json.loads((folder / "package.lock.json").read_text())["files"]
    assert package["id"] == f"objects/props/{name}"
    assert package["licenses"] == {"**": "CC0-1.0"}
    for path in package["files"]:
        assert hashlib.sha256((folder / path).read_bytes()).hexdigest() == hashes[path]
    words = package["metadata"]
    assert words["noun"] and words["category"] and words["description"]
    assert len(words["size_mm"]) == 3 and min(words["size_mm"]) > 0
    assert 3 <= len(set(words["language_annotations"])) <= 5
    notes = package["attribution"]
    assert notes["colliders"]
    assert all(row["source"] for row in notes["solids"].values())
    kg = sum(row["volume_mm3"] * row["density_kg_m3"] * 1e-9 for row in notes["solids"].values())
    assert model.nbody == 2 and model.nv == 6
    assert model.body_mass[1] == pytest.approx(kg, rel=1e-7)
    mu = float(notes["friction"].split(":")[0])
    np.testing.assert_allclose(model.geom_friction[model.geom_group == 3, 0], mu)


@pytest.mark.parametrize("name", measure["NAMES"])
def test_authored_contacts(name):
    # The tilt gauge deliberately overrides contact softness, so inspect the source.
    model = mj.MjModel.from_xml_path(str(measure["PROPS"] / name / "model.xml"))
    collisions = np.flatnonzero(model.geom_contype | model.geom_conaffinity)
    assert collisions.size
    for i in collisions:
        np.testing.assert_allclose(model.geom_solref[i], (0.004, 1))
        np.testing.assert_allclose(model.geom_solimp[i], (0.95, 0.99, 0.001, 0.5, 2))
        assert model.geom_priority[i] == 0


def test_sweep_envelopes(prop):
    # Compare support distances in axis and diagonal directions. Use actual
    # vertices, not the cached mesh boxes (MuJoCo diagonalises mesh inertia).
    _, model = prop
    data = mj.MjData(model)
    mj.mj_forward(model, data)
    directions = np.indices((3, 3, 3)).reshape(3, -1).T - 1.0
    directions = directions[np.any(directions, axis=1)]
    directions /= np.linalg.norm(directions, axis=1)[:, None]
    extent = {1: [], 3: []}
    for i in range(1, model.ngeom):  # skip support plane
        g = model.geom(i)
        axes = directions @ data.geom_xmat[i].reshape((3, 3))
        if g.type[0] == mj.mjtGeom.mjGEOM_BOX:
            support = np.abs(axes) @ g.size
        elif g.type[0] == mj.mjtGeom.mjGEOM_CYLINDER:
            support = np.linalg.norm(axes[:, :2], axis=1) * g.size[0] + np.abs(axes[:, 2]) * g.size[1]
        else:
            assert g.type[0] == mj.mjtGeom.mjGEOM_MESH
            idx = g.dataid[0]
            start = model.mesh_vertadr[idx]
            support = (axes @ model.mesh_vert[start : start + model.mesh_vertnum[idx]].T).max(axis=1)
        extent[g.group[0]].append(support + directions @ data.geom_xpos[i])
    np.testing.assert_allclose(np.max(extent[1], axis=0), np.max(extent[3], axis=0), atol=0.001)


def test_sweep_static_margin(prop):
    _, model = prop
    moves = measure["moves"]
    for direction in range(0, 360, 45):
        assert not moves(model, 30, direction, tip=True)
    expected = np.degrees(np.arctan(model.geom_friction[1, 0]))
    assert not moves(model, expected - 2, 0, tip=False)
    assert moves(model, expected + 2, 0, tip=False)
