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
        report = world.build_report()
        rows = report["deformables"]["rod"]["fallbacks"]
        assert rows == [item for item in report["fallbacks"] if item["subject_id"] == "deformable/rod"]
        assert any(row["category"] == "approximated" for row in rows)
    finally:
        world.close()


def test_channel_scaling_starts_at_bound_and_rejects_poor_approximation():
    target = {"case": np.array([[1., 1e-4], [2., 2e-4]])}
    # First channel is perfect regardless of the coefficient; the second has
    # a physically much smaller scale and its useful optimum starts at zero.
    def measure(params):
        return {"case": target["case"] * [1., params["tiny"]]}

    fit = fit_calibration(measure, target, {"tiny": (0., 0., 2.)}, backend="mujoco", reference="genesis")
    assert fit.overrides["tiny"] == pytest.approx(1., rel=1e-5)
    assert fit.baseline_channel_relative_rmse["case"] == pytest.approx((0., 1.))
    assert fit.converged and fit.evaluations > 2
    from dataclasses import replace

    approximate = replace(fit, relative_rmse={"case": .08}, channel_relative_rmse={"case": (0., .12)})
    with pytest.raises(ValueError, match="case.*accept the approximation"):
        approximate.apply(DeformableMaterial())
    assert approximate.apply(DeformableMaterial(), max_relative_rmse=None).calibration["mujoco"]


def test_volume_calibration_uses_a_guided_platen_and_face_average():
    from unienv_sim.conformance.deformable_cases import _measure, calibration_scene, material_for

    scene, times = calibration_scene("volume_compression", material_for("volume_compression"))
    assert scene.robots[0].name == "load"
    assert scene.robots[0].asset.ir.joints[0].type == "prismatic"
    assert times[0] >= .9
    rest = np.array([[0., 0., .1], [1., 0., .1], [0., 0., .2], [1., 0., .2]])
    out = rest + [0, 0, .15]
    out[2:, 2] += [-.03, .01]  # peak-to-peak would report expansion
    assert _measure("volume_compression", out, rest) == pytest.approx([.01])


def test_flex_contact_override_maps_independently_of_bulk_damping():
    pytest.importorskip("mujoco")
    from dataclasses import replace
    from unienv_sim.conformance.deformable_cases import calibration_scene, material_for

    material = replace(material_for("volume_bounce"), overrides={"mujoco": {
        "contact_time_constant": .008, "contact_damping_ratio": .6, "damping": .002}})
    scene, _ = calibration_scene("volume_bounce", material)
    world = make_world(scene, physics="mujoco", num_envs=1)
    try:
        initialize(world)
        m, _ = world.native
        np.testing.assert_allclose(m.flex_solref, [[.008, .6]])
        np.testing.assert_allclose(m.flex_damping, [.002])
    finally:
        world.close()


def test_calibrate_reports_held_out_conditions_and_gates_application(monkeypatch, tmp_path):
    pytest.importorskip("mujoco")
    from unienv_sim.conformance import deformable_cases as cases

    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path))

    def fake_trace(backend, case, material, *, device, platen_mass=.75):
        assert device == "cpu"
        gain = 1. if backend == "genesis" else material.overrides[backend]["young"]
        # Candidate can fit the training point exactly, but not either holdout.
        slope = 0. if backend == "genesis" else .3
        return np.array([[gain + slope * (platen_mass - .75)]])

    monkeypatch.setattr(cases, "trace", fake_trace)
    params = {"young": (.5, .1, 2.)}
    args = ("mujoco", ("volume_compression",), DeformableMaterial(), params)
    result = cases.calibrate(*args, device="cpu", reference_device="cpu")
    assert result.channel_relative_rmse["volume_compression"][0] < 1e-5
    assert result.validation_channel_relative_rmse["volume_compression/platen_mass=0.25"] == pytest.approx((.15,))
    assert result.baseline_validation_channel_relative_rmse["volume_compression/platen_mass=1.5"] == pytest.approx((.275,))
    assert cases.calibrate(*args, device="cpu", reference_device="cpu") == result
    with pytest.raises(ValueError, match="held out"):
        result.apply(args[2])
    calibrated = result.apply(args[2], max_relative_rmse=None)
    assert calibrated.calibration["mujoco"]
    scene, _ = cases.calibration_scene("volume_compression", calibrated)
    world = make_world(scene, physics="mujoco", num_envs=1)
    try:
        world.freeze_scene()
        row = world.build_report()["deformables"]["sample"]
        calibration, = [item for item in row["fallbacks"] if item["rule_id"] == "deformable.calibration"]
        assert calibration["category"] == "approximated"
        assert "held-out per-channel" in calibration["detail"]
    finally:
        world.close()
