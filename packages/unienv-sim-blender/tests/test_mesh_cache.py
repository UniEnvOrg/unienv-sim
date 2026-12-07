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


def test_mesh_cache_reaps_only_unowned_process_dirs(monkeypatch, tmp_path):
    from pathlib import Path
    from unienv_sim_blender import _mesh_cache

    monkeypatch.setenv('UNIENV_SIM_CACHE', str(tmp_path))
    monkeypatch.setattr(_mesh_cache, '_pid_is_live', lambda pid: pid == 3)
    root = tmp_path / 'blender-meshes'
    dirs = {name: root / name for name in ('process-1-orphan', 'process-2-locked', 'process-3-live', 'process-4-partial', 'process-other')}
    for directory in dirs.values():
        directory.mkdir(parents=True)
        if directory.name != 'process-4-partial':
            (directory / 'owner.lock').touch()
    bpy = SimpleNamespace(data=SimpleNamespace(libraries=SimpleNamespace(
        write=lambda filename, *args, **kwargs: Path(filename).write_bytes(b'mesh'))))
    cache = MeshCache()
    with _mesh_cache.lock(dirs['process-2-locked'] / 'owner.lock'):
        cache.remember(bpy, 'a', (), ())
        assert not dirs['process-1-orphan'].exists()
        assert not dirs['process-4-partial'].exists()
        assert all(dirs[key].is_dir() for key in ('process-2-locked', 'process-3-live', 'process-other'))
    # Remembering an already complete entry doesn't charge it a second time.
    cache.remember(bpy, 'a', (), ())
    assert cache._bytes == 4


def test_mesh_cache_explains_non_integer_budget(monkeypatch):
    import pytest

    monkeypatch.setenv('UNIENV_BLENDER_MESH_CACHE_MB', '1.5')
    with pytest.raises(ValueError, match='UNIENV_BLENDER_MESH_CACHE_MB must be a non-negative integer'):
        MeshCache()
