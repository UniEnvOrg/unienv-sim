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

    import quadrants as qd
    from unienv_sim import Uniform, make_world
    from unienv_sim.conformance.scenes import arm_scene, host, initialize

    scene = arm_scene()
    scene.robots = [replace(scene.robots[0], initial_joint_positions={"elbow": Uniform(-.5, .5)})]
    world = make_world(scene, physics="genesis", num_envs=3, device=device, seed=seed)
    try:
        initialize(world)
        config = qd.lang.impl.get_runtime().prog.config()
        initial = host(world.state()["arm"]["joint_pos"]).tolist()
        world.set_actuator_targets("arm", "position", np.repeat([[.2, .45]], 3, axis=0))
        trajectory = []
        for _ in range(24):
            world.step()
            state = world.state()["arm"]
            trajectory.append(np.concatenate((host(state["joint_pos"]), host(state["joint_vel"])), axis=1).tolist())
        return dict(initial=initial, trajectory=trajectory, compiler_seed=config.random_seed)
    finally:
        world.close()


def _assert_rng_isolation(device):
    import random
    import torch

    from unienv_sim import make_world
    from unienv_sim.conformance.scenes import arm_scene, initialize

    scene = arm_scene()
    def draws():
        return [random.random(), np.random.rand(), torch.rand(()).item(), torch.rand((), device=device).item()]

    def reset_host_seed():
        random.seed(1234)
        np.random.seed(1234)
        torch.manual_seed(1234)

    reset_host_seed()
    expected = draws()
    for _ in range(2):
        # Cover both the cold init and the already-initialized path.
        reset_host_seed()
        probe = make_world(scene, physics="genesis", num_envs=3, device=device, seed=11)
        try:
            initialize(probe)
            assert draws() == expected
        finally:
            probe.close()

def _child(device, task):
    # Run serially and let each subprocess shut down its native runtime.
    result = subprocess.run([sys.executable, str(Path(__file__).resolve()), device, str(task)],
                            capture_output=True, text=True, env={**os.environ, "QD_RANDOM_SEED": "0"}, timeout=600)
    assert result.returncode == 0, result.stdout + result.stderr
    return result.stdout


@pytest.mark.slow
def test_build_does_not_change_caller_rng(genesis_device):
    pytest.importorskip("genesis")
    _child(genesis_device, "rng-isolation")


@pytest.mark.slow
def test_global_seed_replays_in_fresh_processes(genesis_device):
    pytest.importorskip("genesis")
    def run(seed):
        return json.loads(next(line.removeprefix("REPLAY ") for line in _child(genesis_device, seed).splitlines()
                               if line.startswith("REPLAY ")))

    a, b, c = [run(seed) for seed in (11, 11, 29)]
    assert a["compiler_seed"] == b["compiler_seed"] == c["compiler_seed"] == 0
    np.testing.assert_array_equal(a["initial"], b["initial"])
    np.testing.assert_allclose(a["trajectory"], b["trajectory"], atol=1e-6, rtol=0)
    assert not np.allclose(a["initial"], c["initial"])
    assert not np.allclose(a["trajectory"], c["trajectory"])


if __name__ == "__main__":
    if sys.argv[2] == "rng-isolation":
        _assert_rng_isolation(sys.argv[1])
    else:
        print("REPLAY " + json.dumps(_rollout(sys.argv[1], int(sys.argv[2]))))
