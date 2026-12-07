"""Dense contact transport must preserve exact solver-based pressure."""
import numpy as np
import pytest

from unienv_sim import make_env, make_world
from unienv_sim.conformance.test_sensors import sensor_case
from unienv_sim.nodes import TactileNode


@pytest.mark.parametrize("slots", [1, 32], ids=["overflow", "dense"])
def test_tactile_dense_matches_ragged(monkeypatch, slots):
    pytest.importorskip("mujoco")
    from unienv_sim_mujoco import _tactile
    from unienv_sim_mujoco.sensors import _ragged_tactile

    monkeypatch.setattr(_tactile, "_SLOTS", slots)
    scene, kwargs = sensor_case("Tactile", "mujoco")
    world = make_world(scene, physics="mujoco", num_envs=3)
    node = TactileNode(world, "pad", **kwargs)
    env = make_env(world, [node])
    try:
        env.reset()
        baseline = _ragged_tactile(world, *kwargs["mount"], kwargs["pose"], kwargs["size"], kwargs["shape"], kwargs["depth"])
        for _ in range(100):
            env.step(None)
        native = world._model.sensor(world._dense_tactile[kwargs["mount"]][0])
        counts = world._sim.sensor_field("sensordata")[:, native.adr.item()]
        assert (counts > 1).all()
        np.testing.assert_allclose(node.get_observation()["pressure"], baseline(), atol=1e-6)
        mask = np.array([False, True, False])
        env.reset(mask=mask)
        assert np.isnan(node.get_observation()["pressure"][1]).all()
    finally:
        env.close()
