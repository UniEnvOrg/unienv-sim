"""Runtime selection and lifetime helpers for Isaac adapter tests."""

import os

import pytest

from unienv_sim.conformance.pytest_plugin import requested_backends


def pytest_configure(config):
    config.addinivalue_line("markers", "gpu: needs a live CUDA simulator")
    config.addinivalue_line("markers", "newton: requires the Newton/Warp runtime")
    config.addinivalue_line("markers", "physx: runs on OvPhysX")
    config.addinivalue_line("markers", "ovrtx: runs on either OVRTX route")


@pytest.fixture
def isaac_backend(request):
    valid = {"isaaclab-newton", "ovphysx"}
    if request.config.getoption("--backend", default=None):
        selected = valid.intersection(requested_backends(request.config))
        if len(selected) > 1:
            pytest.fail("Run one Isaac Lab backend per test process")
        backend = next(iter(selected), None)
    else:
        backend = os.environ.get("UNIENV_ISAAC_BACKEND")
    if request.node.get_closest_marker("newton") and backend != "isaaclab-newton":
        pytest.skip("requires Newton/Warp")
    if request.node.get_closest_marker("physx") and backend != "ovphysx":
        pytest.skip("requires a PhysX runtime")
    if backend not in valid:
        pytest.skip("select an installed Isaac runtime with --backend or UNIENV_ISAAC_BACKEND")
    return backend


@pytest.fixture
def isaac_world():
    """Close any worlds still open at teardown."""
    from unienv_sim import make_world

    worlds = []

    def create(*args, **kwargs):
        world = make_world(*args, **kwargs)
        worlds.append(world)
        return world

    yield create
    for world in reversed(worlds):
        world.close()
