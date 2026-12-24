"""Check the emitted overlay, including USD composition, on a tiny synthetic part."""

import shutil
from pathlib import Path

import numpy as np
import pytest

pytest.importorskip("pxr.Usd")
pytest.importorskip("open3d")
pytest.importorskip("mujoco")
pytest.importorskip("coacd")
pytest.importorskip("trimesh")


def test_only_binding_overs_and_physics_recipe_change(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2]))
    from test_simready_build_collision import subset_tetrahedron

    from library.objects.simready import build_collision as builder
    from scripts import refit_colliders as cli

    root = tmp_path / "tetrahedron"
    root.mkdir()
    source = root / "simready_usd" / "source.usda"
    subset_tetrahedron(source)
    builder._build(
        "tetrahedron",
        source,
        root,
        source_rel="simready_usd/source.usda",
        fit="hull",
        model="volume",
        target_mass=0.15,
    )
    (root / "package.toml").write_text("""id = "objects/simready/tetrahedron"
version = "0.1.7"
[attribution.physics]
author = "UniEnv"
mass_kg = 0.15
collision = "old"
[attribution.physics.generated]
tool = "test"
version = "1"
params = { max_convex_hull = 2 }

[metadata]
version = "unchanged"
""")
    # Two undersized pieces must become one. A stale over would be easy to miss
    # if we only counted collision meshes in the data layer.
    small = builder.trimesh.points.PointCloud(
        np.vstack([np.eye(3) * 0.08, np.zeros(3)])
    ).convex_hull
    stage = builder._collision_layer("tetrahedron", [small, small])
    stage.GetRootLayer().Export(str(root / "collision.usda"))
    asset = root / "asset.usda"
    binding = "/Body/Contact"
    asset.write_text(cli._rebind(asset.read_text(), [binding, binding]))
    before = {p: p.read_bytes() for p in root.rglob("*") if p.is_file()}
    out = tmp_path / "review"
    info = cli.refit(root, out, sheet=True)
    assert info["status"] == "target", info
    assert cli.refit(root, out) == info
    with pytest.raises(ValueError, match="time limit"):
        cli.refit(root, out, seconds=1)
    assert (out / "tetrahedron.png").exists()
    dest = out / info["folder"]
    original = cli._bindings(asset.read_text())
    edited = cli._bindings((dest / "asset.usda").read_text())
    assert original[::2] == edited[::2] and len(edited[1]) == 1
    assert edited[1][0]["material"] == binding
    recipe = cli.tomllib.loads((dest / "package.toml").read_text())
    assert recipe["metadata"] == {"version": "unchanged"}
    assert recipe["version"] == "0.1.8" and recipe["attribution"]["physics"]["mass_kg"] == 0.15
    assert recipe["attribution"]["physics"]["generated"]["rung"] == "F"
    assert recipe["attribution"]["physics"]["generated"]["source_params"] == {"max_convex_hull": 2}
    with monkeypatch.context() as patch:
        patch.setattr(cli, "version", lambda package: "new")
        with pytest.raises(ValueError, match="fitter"):
            cli.refit(root, out)

    # Refit the emitted recipe. The fitted hull is already exact, so F cannot
    # buy 1 mm. C must receive the original recipe despite a short deadline.
    shutil.copytree(root / "simready_usd", dest / "simready_usd")
    second = cli.refit(dest, tmp_path / "second", seconds=0.1)
    recorded = next(t for t in second["trials"] if t["rung"] == "C")
    assert recorded["options"]["parts"] == [{"max_convex_hull": 2, "decimate": False}]
    assert all(p.read_bytes() == v for p, v in before.items())
    asset.write_text(asset.read_text().replace('over "hull_00"', 'over "custom"'))
    refused = cli.refit(root, tmp_path / "invalid")
    assert refused["status"] == "skipped" and "binding" in refused["reason"]

    # A single owner with an empty generated scope must also be unbound on
    # the visual. Never fill the gap by inventing a material.
    asset.write_text(original[0] + original[2])
    assert cli.refit(root, tmp_path / "mismatch")["status"] == "skipped"
    stage = cli.Usd.Stage.Open(str(source))
    stage.GetPrimAtPath("/Body/Mesh").RemoveProperty("material:binding:physics")
    stage.GetRootLayer().Save()
    # Some generated layers reference a UV-remapped visual beside asset.usda.
    assert stage.GetRootLayer().Export(str(root / "udim.usdc"))
    asset.write_text(asset.read_text().replace("simready_usd/source.usda", "udim.usdc"))
    output = tmp_path / "unbound"
    legacy = cli.refit(root, output)
    assert legacy["status"] == "target" and legacy["default_material"]
    assert (output / legacy["folder"] / "asset.usda").read_bytes() == asset.read_bytes()
