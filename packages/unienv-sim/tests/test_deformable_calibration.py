"""The fit lowers measured error and applies as an explicit native override."""

import numpy as np
import pytest

from unienv_sim import DeformableMaterial, DeformableSpec, Rod, SceneSpec, make_world
from unienv_sim.assets.calibration import cache_calibration, fit_calibration
from unienv_sim.conformance.scenes import initialize
from unienv_sim.nodes import PointCloudNode, DeformableKeypointsNode, export_deformable_mesh


def test_calibration_fit_cache_and_application(monkeypatch, tmp_path):
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path))
    x = np.linspace(0, 1, 10)
    target = {"case": 7*x}
    fit = fit_calibration(lambda p: {"case": p["young"]*x}, target, {"young": (2, 1, 10)},
                          backend="mujoco", reference="independent")
    assert fit.relative_rmse["case"] < 1e-5
    assert fit.baseline_relative_rmse["case"] > .5
    first = cache_calibration({"fixture": 1}, lambda: fit)
    second = cache_calibration({"fixture": 1}, lambda: pytest.fail("regenerated cached calibration"))
    assert first == second and first.source
    material = first.apply(DeformableMaterial(overrides={"mujoco": {"radius": .005}}))
    assert material.overrides["mujoco"]["young"] == pytest.approx(7, rel=1e-5)
    assert material.overrides["mujoco"]["radius"] == .005
    assert material.calibration["mujoco"]["source"] == first.source


def test_mesh_point_observations_and_export(tmp_path):
    pytest.importorskip("mujoco")
    d = DeformableSpec("rod", "rod", Rod(.25, 4))
    world = make_world(SceneSpec(.01, deformables=[d]), physics="mujoco", num_envs=2)
    try:
        initialize(world)
        cloud = PointCloudNode(world, "cloud", "rod", velocities=True)
        keys = DeformableKeypointsNode(world, "ends", "rod", [3, 0])
        cloud.after_reload()
        keys.after_reload()
        np.testing.assert_allclose(keys.get_observation()["points"], cloud.get_observation()["points"][:, [3, 0]])
        assert cloud.get_observation()["velocities"].shape == (2, 4, 3)
        path = export_deformable_mesh(world, "rod", tmp_path / "rod.obj", env_id=1)
        assert any(line.startswith("f ") for line in path.read_text().splitlines())
        rows = world.build_report()["deformables"]["rod"]["fallbacks"]
        assert any(row["category"] == "approximated" for row in rows)
    finally:
        world.close()
