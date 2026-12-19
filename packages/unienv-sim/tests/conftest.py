"""Pytest process defaults for portable core tests."""
from importlib.metadata import PackageNotFoundError, version
import os

import pytest

# Some tests import JAX directly, before a simulator can set its own policy.
os.environ.setdefault("XLA_PYTHON_CLIENT_PREALLOCATE", "false")


@pytest.fixture(scope="session")
def genesis_available():
    # Importing even an unsupported Genesis replaces Trimesh's OBJ loaders
    # process-wide, affecting unrelated asset tests later in the session.
    from unienv_sim.plugins.upstream import satisfies

    try:
        return satisfies(version("genesis-world"), ">=1.5.1,<1.8")
    except PackageNotFoundError:
        return False
