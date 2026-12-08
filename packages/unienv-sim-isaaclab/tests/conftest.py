"""Runtime selection and lifetime helpers for Isaac adapter tests."""

import os

import pytest

from unienv_sim.conformance.pytest_plugin import requested_backends


def pytest_configure(config):
    config.addinivalue_line("markers", "gpu: needs a live CUDA simulator")
    config.addinivalue_line("markers", "kit: requires the Kit/PhysX runtime")
    config.addinivalue_line("markers", "newton: requires the Newton/Warp runtime")
    config.addinivalue_line("markers", "physx: runs on either PhysX runtime")
    config.addinivalue_line("markers", "ovrtx: runs on either Kit-less OVRTX route")


@pytest.fixture
def isaac_backend(request):
    valid = {"isaaclab", "isaaclab-newton", "ovphysx"}
    if request.config.getoption("--backend", default=None):
        selected = valid.intersection(requested_backends(request.config))
        if len(selected) > 1:
            pytest.fail("Run one Isaac Lab backend per test process")
        backend = next(iter(selected), None)
    else:
        backend = os.environ.get("UNIENV_ISAAC_BACKEND")
    if request.node.get_closest_marker("kit") and backend != "isaaclab":
        pytest.skip("requires Kit/RTX")
    if request.node.get_closest_marker("newton") and backend != "isaaclab-newton":
        pytest.skip("requires Newton/Warp")
    if request.node.get_closest_marker("physx") and backend not in {"isaaclab", "ovphysx"}:
        pytest.skip("requires a PhysX runtime")
    if request.node.get_closest_marker("ovrtx") and backend not in {"isaaclab-newton", "ovphysx"}:
        pytest.skip("requires a Kit-less OVRTX runtime")
    if backend not in valid:
        pytest.skip("select an installed Isaac runtime with --backend or UNIENV_ISAAC_BACKEND")
    return backend


@pytest.fixture
def isaac_world():
    """Close worlds that do not need to release Kit for a second world in the test."""
    from unienv_sim import make_world

    worlds = []

    def create(*args, **kwargs):
        world = make_world(*args, **kwargs)
        worlds.append(world)
        return world

    yield create
    for world in reversed(worlds):
        world.close()
