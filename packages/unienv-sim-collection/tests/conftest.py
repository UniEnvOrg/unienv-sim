"""Shared collection backend selection; each B7 runtime runs in its own process."""

import pytest

from unienv_sim_collection.testing import B7


def pytest_addoption(parser):
    parser.addoption("--collection-backend", default="mujoco", choices=B7)
    parser.addoption("--fr3", help="use a local Menagerie franka_fr3/fr3.xml in the P1 tracking test")


@pytest.fixture
def collection_backend(request):
    return request.config.getoption("--collection-backend")
