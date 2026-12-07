"""Fresh-process replay of the shared rigid-arm scene on Genesis."""

import json
import os
from pathlib import Path
import subprocess
import sys

import numpy as np
import pytest


def _rollout(device, seed):
    from dataclasses import replace
    import random

    import quadrants as qd
    import torch
    from unienv_sim import Uniform, make_world
    from unienv_sim.conformance.scenes import arm_scene, host, initialize

    scene = arm_scene()
    scene.robots = [replace(scene.robots[0], initial_joint_positions={"elbow": Uniform(-.5, .5)})]
    world = make_world(scene, physics="genesis", num_envs=3, device=device, seed=seed)
    try:
        initialize(world)
        config = qd.lang.impl.get_runtime().prog.config()
        host_draws = [random.random(), np.random.rand(), torch.rand((), device=device).item()]
        initial = host(world.state()["arm"]["joint_pos"]).tolist()
        world.set_actuator_targets("arm", "position", np.repeat([[.2, .45]], 3, axis=0))
        trajectory = []
        for _ in range(24):
            world.step()
            state = world.state()["arm"]
            trajectory.append(np.concatenate((host(state["joint_pos"]), host(state["joint_vel"])), axis=1).tolist())
        return dict(initial=initial, trajectory=trajectory, compiler_seed=config.random_seed, host_draws=host_draws)
    finally:
        world.close()


def test_global_seed_replays_in_fresh_processes():
    pytest.importorskip("genesis")
    torch = pytest.importorskip("torch")
    device = os.getenv("UNIENV_GENESIS_TEST_DEVICE", "cuda" if torch.cuda.is_available() else "cpu")
    env = {**os.environ, "QD_RANDOM_SEED": "0"}

    def run(seed):
        # Run serially: the first child warms the native Quadrants cache and
        # exits normally before the next starts. Never delete a shared cache.
        result = subprocess.run([sys.executable, str(Path(__file__).resolve()), device, str(seed)],
                                capture_output=True, text=True, env=env, timeout=600)
        assert result.returncode == 0, result.stdout + result.stderr
        return json.loads(next(line.removeprefix("REPLAY ") for line in result.stdout.splitlines()
                               if line.startswith("REPLAY ")))

    a, b, c = [run(seed) for seed in (11, 11, 29)]
    assert a["compiler_seed"] == b["compiler_seed"] == c["compiler_seed"] == 0
    np.testing.assert_array_equal(a["host_draws"], b["host_draws"])
    assert np.all(np.asarray(a["host_draws"]) != np.asarray(c["host_draws"]))
    np.testing.assert_array_equal(a["initial"], b["initial"])
    np.testing.assert_allclose(a["trajectory"], b["trajectory"], atol=1e-6, rtol=0)
    assert not np.allclose(a["initial"], c["initial"])
    assert not np.allclose(a["trajectory"], c["trajectory"])


if __name__ == "__main__":
    print("REPLAY " + json.dumps(_rollout(sys.argv[1], int(sys.argv[2]))))
