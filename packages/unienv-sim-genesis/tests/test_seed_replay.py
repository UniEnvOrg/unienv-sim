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


def _assert_native_seed_forwarding(device):
    import random
    from unittest.mock import patch

    import genesis as gs
    import torch

    from unienv_sim import make_world
    from unienv_sim.conformance.scenes import arm_scene, initialize

    for seed in (11, 29):
        world = make_world(arm_scene(), physics="genesis", num_envs=3, device=device, seed=seed)
        check_count = 0
        native_scene_init = gs.Scene.__init__

        def check_seed(scene, *args, **kwargs):
            nonlocal check_count
            expected = world.sampler.global_seed % (2**31)
            assert random.getstate() == random.Random(expected).getstate()
            actual_np, expected_np = np.random.get_state(), np.random.RandomState(expected).get_state()
            np.testing.assert_array_equal(actual_np[1], expected_np[1])
            assert actual_np[2:] == expected_np[2:]
            assert torch.default_generator.initial_seed() == expected
            if device.startswith("cuda"):
                assert torch.cuda.initial_seed() == expected
            check_count += 1
            native_scene_init(scene, *args, **kwargs)

        try:
            with patch.object(gs.Scene, "__init__", check_seed):
                initialize(world)
            assert check_count == 1
        finally:
            world.close()


def _assert_cpu_build_leaves_cuda_uninitialized():
    from unittest.mock import patch

    import torch

    from unienv_sim import make_world
    from unienv_sim.conformance.scenes import arm_scene, initialize

    assert torch.cuda.is_available() and not torch.cuda.is_initialized()
    world = make_world(arm_scene(), physics="genesis", num_envs=3, device="cpu", seed=11)
    try:
        # A lazy CUDA seed can leak even if initialization itself is avoided.
        with patch.object(torch.cuda, "manual_seed_all", side_effect=AssertionError("CPU world seeded CUDA")):
            initialize(world)
        assert not torch.cuda.is_initialized()
    finally:
        world.close()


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
def test_native_build_receives_world_seed(genesis_device):
    pytest.importorskip("genesis")
    _child(genesis_device, "seed-forwarding")


@pytest.mark.slow
@pytest.mark.gpu
def test_cpu_build_leaves_cuda_uninitialized():
    pytest.importorskip("genesis")
    _child("cpu", "cpu-with-cuda-visible")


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
    elif sys.argv[2] == "seed-forwarding":
        _assert_native_seed_forwarding(sys.argv[1])
    elif sys.argv[2] == "cpu-with-cuda-visible":
        _assert_cpu_build_leaves_cuda_uninitialized()
    else:
        print("REPLAY " + json.dumps(_rollout(sys.argv[1], int(sys.argv[2]))))
