import pytest


def pytest_generate_tests(metafunc):
    if "sim_backend" in metafunc.fixturenames:
        names = metafunc.config.getoption("--backend", default=None) or "reference"
        metafunc.parametrize("sim_backend", [name.strip() for name in names.split(",")])


@pytest.fixture
def asset_from_ir():
    from unienv_sim._reference.backend import MemoryAsset

    # The contract cases only need authored IR. Replace this fixture with one
    # supplying the backend's exported files when enabling file-based plugins.
    return MemoryAsset
