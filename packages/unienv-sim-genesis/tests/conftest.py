"""Genesis pins its device on the first native initialization in a process."""

from contextlib import ExitStack
from importlib.util import find_spec
import os

import pytest


@pytest.fixture(scope="session")
def genesis_device():
    torch = pytest.importorskip("torch")
    return os.getenv("UNIENV_GENESIS_TEST_DEVICE", "cuda" if torch.cuda.is_available() else "cpu")


@pytest.fixture(autouse=True)
def renderer_requirements(request):
    if request.node.get_closest_marker("gpu") is None:
        return
    device = request.getfixturevalue("genesis_device")
    if not device.startswith("cuda") or not pytest.importorskip("torch").cuda.is_available():
        pytest.skip("requires a CUDA Genesis test device")
    for marker, package in (("madrona", "gs_madrona"), ("nyx", "gs_nyx_plugin")):
        if request.node.get_closest_marker(marker) and find_spec(package) is None:
            pytest.skip(f"requires {package}")


@pytest.fixture
def world_factory(genesis_device):
    from unienv_sim import make_world

    with ExitStack() as stack:
        def make(scene, *, physics="genesis", **options):
            if physics == "genesis" or genesis_device == "cpu":
                options.setdefault("device", genesis_device)
            # Split CPU physics does not accept a CUDA array device. With no
            # explicit device, Genesis resolves CUDA for its own renderer.
            world = make_world(scene, physics=physics, **options)
            stack.callback(world.close)
            return world

        yield make
