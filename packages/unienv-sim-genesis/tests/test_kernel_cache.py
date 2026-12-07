import logging
import os
from time import time
from types import SimpleNamespace

import pytest

from unienv_sim_genesis._kernel_cache import remove_stale_kernel_cache_lock


@pytest.fixture
def manager(tmp_path, monkeypatch):
    monkeypatch.setenv("QD_OFFLINE_CACHE_FILE_PATH", str(tmp_path))
    monkeypatch.delenv("UNIENV_GENESIS_KEEP_KERNEL_CACHE_LOCKS", raising=False)
    path = tmp_path / "kernel_compilation_manager"
    path.mkdir()
    return path


def _old(path, *, follow_symlinks=True):
    ts = time() - 3600
    os.utime(path, (ts, ts), follow_symlinks=follow_symlinks)


def test_remove_orphan_not_cache_files(manager, caplog):
    lock, artifact, other = [manager / name for name in ("qdcache.lock", "one.qdc", "other.lock")]
    for path in (lock, artifact, other):
        path.touch()
        _old(path)
    with caplog.at_level(logging.WARNING):
        remove_stale_kernel_cache_lock()
        remove_stale_kernel_cache_lock()  # no lock: no warning or exception
    assert not lock.exists()
    assert artifact.exists() and other.exists()
    assert len(caplog.records) == 1
    assert str(lock) in caplog.text


def test_keep_live_and_opted_out_lock(manager, monkeypatch):
    lock = manager / "qdcache.lock"
    lock.touch()
    remove_stale_kernel_cache_lock()
    assert lock.exists()
    _old(lock)
    monkeypatch.setenv("UNIENV_GENESIS_KEEP_KERNEL_CACHE_LOCKS", "1")
    remove_stale_kernel_cache_lock()
    assert lock.exists()


@pytest.mark.parametrize("kind", ["symlink", "directory", "populated"])
def test_keep_unknown_lock_layout(manager, kind):
    lock = manager / "qdcache.lock"
    if kind == "symlink":
        lock.symlink_to(manager / "other")
    elif kind == "directory":
        lock.mkdir()
    else:
        lock.write_text("pid 10")
    _old(lock, follow_symlinks=False)
    remove_stale_kernel_cache_lock()
    assert lock.is_symlink() if kind == "symlink" else lock.exists()


def test_use_quadrants_default_path_if_no_override(tmp_path, monkeypatch):
    pytest.importorskip("quadrants")
    from quadrants._lib import core
    monkeypatch.delenv("QD_OFFLINE_CACHE_FILE_PATH", raising=False)
    monkeypatch.delenv("UNIENV_GENESIS_KEEP_KERNEL_CACHE_LOCKS", raising=False)
    cache = tmp_path / "native-cache"
    monkeypatch.setattr(core, "CompileConfig", lambda: SimpleNamespace(offline_cache_file_path=str(cache)))
    lock = cache / "kernel_compilation_manager" / "qdcache.lock"
    lock.parent.mkdir(parents=True)
    lock.touch()
    _old(lock)
    remove_stale_kernel_cache_lock()
    assert not lock.exists()


def test_initialize_does_not_key_quadrants_cache_by_world_seed(monkeypatch):
    pytest.importorskip("genesis")
    from unienv_sim_genesis import _logging

    calls = []
    monkeypatch.setattr(_logging.gs, "_initialized", False)
    monkeypatch.setattr(_logging, "remove_stale_kernel_cache_lock", lambda: calls.append("recover"))
    monkeypatch.setattr(_logging.gs, "init", lambda **options: calls.append(options))
    monkeypatch.setattr(_logging, "_seed_scene", lambda seed, *, cuda: calls.append((seed, cuda)))
    _logging.initialize(seed=123, backend=_logging.gs.cpu)
    assert calls == ["recover", {"backend": _logging.gs.cpu, "theme": "raw"}, (123, False)]
