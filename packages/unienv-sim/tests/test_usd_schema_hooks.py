from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace


def test_world_preparation_precedes_once_only_schema_hooks(monkeypatch):
    from unienv_sim.assets import _usd_preimport as usd
    from unienv_sim.plugins import _metadata

    calls = []

    def hook(name):
        return SimpleNamespace(name=name, value=f"plugin:{name}", load=lambda: lambda: calls.append(name))

    def entries(group):
        assert group == "unienv_sim.usd_preimport"
        return [hook("a"), hook("b"), hook("a")]  # duplicate installation metadata

    def prepare(name):
        token = usd.world_preparation.set(lambda: calls.append(name))
        try:
            usd.prepare_usd_import()
        finally:
            usd.world_preparation.reset(token)

    monkeypatch.setattr(_metadata, "installed_entries", entries)
    monkeypatch.setattr(usd, "_ready", False)
    with ThreadPoolExecutor(max_workers=2) as pool:
        list(pool.map(prepare, ("first", "second")))
    assert calls[0] in {"first", "second"}
    assert sorted(calls) == ["a", "b", "first", "second"]
