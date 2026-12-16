"""Offline checks with an instrumented native boundary."""
import numpy as np
import pytest

from unienv_sim.assets import _intake_coacd as cache


def test_intake_cache_exact_bytes_and_invalidation(tmp_path, monkeypatch):
    coacd = pytest.importorskip('coacd')
    vertices = np.array([[0., 0., 0.], [2., 0., 0.], [0., 1., 0.], [0., 0., 1.]])
    faces = np.array([[2, 1, 0], [0, 1, 3], [3, 2, 0], [1, 2, 3]], dtype='i4')
    calls, stats = [], {}

    def fit(mesh, **kwargs):
        calls.append(kwargs)
        return [[vertices, faces], [vertices + 1, faces[::-1].copy()]]

    monkeypatch.setattr(coacd, 'run_coacd', fit)
    monkeypatch.delenv('UNIENV_COACD_CACHE', raising=False)
    options = {'seed': 42, 'threshold': .055}

    def run(v=vertices, f=faces, **params):
        return cache.decompose(v, f, options | params, stats)

    expected = run()
    monkeypatch.setenv('UNIENV_COACD_CACHE', str(tmp_path))
    assert not stats and len(calls) == 1
    run()
    assert not stats and len(calls) == 2
    actual = run(vertices.copy(), faces.copy())
    assert stats == {'coacd_cache_hits': 1} and len(calls) == 2
    assert len(actual) == len(expected)
    for got, want in zip(actual, expected):
        for a, b in zip(got, want):
            assert (a.shape, a.dtype, a.tobytes()) == (b.shape, b.dtype, b.tobytes())
    next(tmp_path.glob('*.npz')).write_bytes(b'incomplete')
    run()  # invalid entries rebuilt under the same lock
    run(v=np.nextafter(vertices, 1.))
    run(f=faces[::-1])
    run(f=faces.astype('i8'))
    run(v=vertices.astype('f4'))
    run(threshold=.06)
    monkeypatch.setattr(cache, 'version', lambda _: 'test-change')
    run()
    monkeypatch.setattr(cache, '_RECIPE', 'test-change')
    run()
    assert len(calls) == 10 and stats == {'coacd_cache_hits': 1}


def test_intake_cache_not_under_git(tmp_path, monkeypatch):
    pytest.importorskip('coacd')
    monkeypatch.setenv('UNIENV_COACD_CACHE', str(tmp_path / 'package' / 'cache'))
    with pytest.raises(ValueError, match='outside'):
        cache.check_directory(tmp_path / 'package')
    (tmp_path / '.git').touch()  # worktree
    monkeypatch.setenv('UNIENV_COACD_CACHE', str(tmp_path / 'cache'))
    with pytest.raises(ValueError, match='outside'):
        cache.decompose(np.zeros((4, 3)), np.zeros((4, 3), dtype='i4'), {}, {})
    assert not (tmp_path / 'cache').exists()
