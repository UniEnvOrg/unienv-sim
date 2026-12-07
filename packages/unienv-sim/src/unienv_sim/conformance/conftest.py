import pytest

from unienv_sim.plugins import get_backend

from .pytest_plugin import graphics_cases, requested_backends


def pytest_generate_tests(metafunc):
    if "graphics_path" in metafunc.fixturenames:
        graphics_cases(metafunc)
        return
    if "sim_backend" in metafunc.fixturenames:
        names = requested_backends(metafunc.config)
        for name in names:
            try:
                get_backend(name)
            except (KeyError, ValueError) as exc:
                raise pytest.UsageError(str(exc)) from exc
        metafunc.parametrize("sim_backend", names)


@pytest.fixture(autouse=True)
def backend_metadata(request, record_property):
    if "sim_backend" in request.fixturenames:
        record_property("backend", request.getfixturevalue("sim_backend"))


@pytest.fixture
def create_world(sim_backend):
    from unienv_sim import make_world

    worlds = []

    def create(scene, **kwargs):
        world = make_world(scene, physics=sim_backend, **kwargs)
        worlds.append(world)
        return world

    yield create
    for world in worlds:
        world.close()


@pytest.fixture
def render_role(sim_backend):
    role = get_backend(sim_backend).render
    if role is None:
        pytest.skip("backend has no renderer")
    return role


@pytest.fixture
def physics(sim_backend):
    role = get_backend(sim_backend).physics
    if role is None:
        pytest.skip("backend has no physics role")
    return role


@pytest.fixture(autouse=True)
def asset_requests(monkeypatch, record_property):
    """Record which lazy asset targets a role actually materialized."""
    from unienv_sim.assets.asset import AssetHandle

    original = AssetHandle.file
    requests = []

    def file(handle, target):
        path = original(handle, target)
        entry = {"asset": handle.ir.name, "role": handle.role, "target": target, "source_key": handle.source_key}
        if handle.provenance is not None:
            entry["selection"] = handle.provenance.to_metadata()
        if entry not in requests:
            requests.append(entry)
        return path

    monkeypatch.setattr(AssetHandle, "file", file)
    yield
    if requests:
        record_property("assets", requests)
