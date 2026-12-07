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


@pytest.fixture(autouse=True)
def restore_rng(request, genesis_device):
    torch = pytest.importorskip("torch")
    from unienv_sim_genesis._rng import preserve_rng

    # Subprocess-only cases never use CUDA RNGs in the parent. Don't create
    # a parent CUDA context just to snapshot them in an isolated GPU run.
    subprocess_only = request.node.get_closest_marker("hosting") or request.node.get_closest_marker("slow")
    initialize_cuda = not subprocess_only and genesis_device.startswith("cuda") and torch.cuda.is_available()
    with preserve_rng(initialize_cuda=initialize_cuda):
        yield
