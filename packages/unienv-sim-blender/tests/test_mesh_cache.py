from types import SimpleNamespace

from unienv_sim_blender._mesh_cache import MeshCache


def test_mesh_cache_zero_budget_does_not_open_a_source(monkeypatch, tmp_path):
    monkeypatch.setenv('UNIENV_SIM_CACHE', str(tmp_path))
    monkeypatch.setenv('UNIENV_BLENDER_MESH_CACHE_MB', '0')
    cache = MeshCache()
    assert cache.key(tmp_path / 'no-such-file.glb') is None
    assert not (tmp_path / 'blender-meshes').exists()


def test_mesh_cache_configured_limits_evict_lru(monkeypatch, tmp_path):
    monkeypatch.setenv('UNIENV_SIM_CACHE', str(tmp_path))
    monkeypatch.setenv('UNIENV_BLENDER_MESH_CACHE_MB', '1')
    monkeypatch.setenv('UNIENV_BLENDER_MESH_CACHE_ENTRIES', '2')
    from pathlib import Path

    bpy = SimpleNamespace(data=SimpleNamespace(libraries=SimpleNamespace(
        write=lambda filename, *args, **kwargs: Path(filename).write_bytes(b'mesh'))))
    cache = MeshCache()
    for key in ('a', 'b', 'c'):
        cache.remember(bpy, key, (), ())
    assert cache._limit == (2, 1024**2)
    assert sorted(p.stem for p in tmp_path.glob('blender-meshes/process-*/*.blend')) == ['b', 'c']
