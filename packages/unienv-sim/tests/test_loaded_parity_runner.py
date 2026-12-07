import json
import subprocess
from types import SimpleNamespace

import numpy as np
import pytest

from unienv_sim.assets import _parity_runner as runner


def test_asset_interruption_does_not_leak_previous_result_or_stop_sweep(tmp_path, monkeypatch):
    paths = ['first.xml', 'timeout.xml', 'last.xml']
    monkeypatch.setattr(runner, '_files', lambda args: paths)
    requests = []

    def fake_process(command, *, stdout, stderr, check, timeout):
        assert timeout == 2 and check
        from pathlib import Path

        request, result = map(Path, command[-2:])
        cfg = json.loads(request.read_text())
        assert 'paths' not in cfg and not result.exists()
        requests.append(cfg['path'])
        if cfg['path'] == 'timeout.xml':
            raise subprocess.TimeoutExpired(command, timeout)
        status = 'incomplete' if cfg['path'] == 'last.xml' else 'passed'
        result.write_text(json.dumps({'source': cfg['path'], 'backend': cfg['backend'], 'status': status, 'items': []}))

    monkeypatch.setattr(runner.subprocess, 'run', fake_process)
    out = tmp_path / 'results.json'
    args = SimpleNamespace(samples=1, timeout=2, backends=['reference'], out=out, host_env=[], backend_device=[],
                           device='cpu', visuals=False, seed=0, require_coverage=True)
    assert runner.run(args) == 1
    assert requests == paths
    report = json.loads(out.read_text())
    assert report['failed'] == 0 and report['incomplete'] == 2
    assert [(r['source'], r['status']) for r in report['reports']] == list(zip(paths, ['passed', 'incomplete', 'incomplete']))


def test_hull_distance_has_same_interior_and_exterior_semantics():
    scipy = pytest.importorskip('scipy.spatial')
    pytest.importorskip('trimesh')
    from unienv_sim.assets.loaded_parity import _signed_hull_distance

    verts = np.array([[x, y, z] for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)])
    points = np.array([[0, 0, 0], [1, 0, 0], [1, 0, 1], [2, 2, 0], [.5, .1, .3], [2, 0, 0]])
    np.testing.assert_allclose(_signed_hull_distance(points, verts, scipy.ConvexHull(verts)),
                               [-1, 0, 0, np.sqrt(2), -.5, 1])


def test_missing_coverage_only_fails_in_strict_mode(tmp_path, monkeypatch):
    monkeypatch.setattr(runner, '_files', lambda args: ['unavailable.xml'])
    monkeypatch.setattr(runner, '_run_asset', lambda tmp, config, env: {
        'source': config['path'], 'backend': config['backend'], 'status': 'incomplete',
        'items': [{'status': 'unavailable', 'cause': 'observability'}],
    })
    args = SimpleNamespace(samples=1, timeout=2, backends=['reference'], out=tmp_path / 'out.json',
                           host_env=[], backend_device=[], device='cpu', visuals=False, seed=0, require_coverage=False)
    assert runner.run(args) == 0
    args.require_coverage = True
    assert runner.run(args) == 1
