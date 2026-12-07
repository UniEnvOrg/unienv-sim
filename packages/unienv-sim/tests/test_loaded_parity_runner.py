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

    def fake_process(command, log, timeout):
        assert timeout == 2
        from pathlib import Path

        request, result = map(Path, command[-2:])
        cfg = json.loads(request.read_text())
        assert 'paths' not in cfg and not result.exists()
        requests.append(cfg['path'])
        if cfg['path'] == 'timeout.xml':
            raise subprocess.TimeoutExpired(command, timeout)
        status = 'incomplete' if cfg['path'] == 'last.xml' else 'passed'
        result.write_text(json.dumps({'source': cfg['path'], 'backend': cfg['backend'], 'status': status, 'items': []}))

    monkeypatch.setattr(runner, '_run_process', fake_process)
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
    from unienv_sim.assets.ir import AssetIR, Link
    from unienv_sim.assets.loaded_parity import Audit, ParityTolerances

    monkeypatch.setattr(runner, '_files', lambda args: ['unavailable.xml'])
    limitation = 'docs/backends/upstream/isaaclab.yaml:asset_parity.cooked_collision_readback'
    missing = True

    def audit(_, config, __):
        a = Audit(config['backend'], AssetIR('box', 'box', (Link('box'),)), ParityTolerances())
        a.item('collision_geometry', 'box', 'unavailable', cause='upstream_observation_unavailable',
               limitation=limitation)
        if missing:
            a.item('unexpected', 'box', 'unavailable', cause='native_observation_unavailable')
        return dict(a.result(), source=config['path'])

    monkeypatch.setattr(runner, '_run_asset', audit)
    args = SimpleNamespace(samples=1, timeout=2, backends=['reference'], out=tmp_path / 'out.json',
                           host_env=[], backend_device=[], device='cpu', visuals=False, seed=0, require_coverage=False)
    assert runner.run(args) == 0
    args.require_coverage = True
    assert runner.run(args) == 1
    report = json.loads(args.out.read_text())
    assert report['incomplete_causes'] == {'native_observation_unavailable': 1}
    assert report['documented_unavailable'] == {limitation: 1}

    missing = False
    assert runner.run(args) == 0
    report = json.loads(args.out.read_text())
    row, = report['reports']
    item, = row['items']
    assert row['status'] == 'passed' and report['incomplete'] == 0
    assert item['status'] == 'unavailable' and item['coverage'] == 'documented_limitation'
    assert item['limitation'] == limitation

    from unienv_sim.assets._parity_triage import classify_build

    prefix = 'ValueError: mjx: cannot lower composed scene to the JAX implementation: '
    assert classify_build('mjx', prefix + '(mjtGeom.mjGEOM_CAPSULE, mjtGeom.mjGEOM_MESH) margin/gap not implemented.') == 'upstream'
    assert classify_build('mjx', prefix + '[<mjtTrn.mjTRN_BODY: 5>] not supported') == 'upstream'
    assert classify_build('mjx', prefix + 'undefined margin/gap not implemented') == 'unexplained'


@pytest.mark.skipif(__import__("sys").platform != "linux", reason="Linux SIGKILL parent-death integration")
def test_killing_supervisor_kills_active_worker(tmp_path):
    import os
    import signal
    import sys
    import time

    pid_file = tmp_path / "worker-pid"
    worker = """
import os, sys, time
from pathlib import Path
from unienv_sim._owned_process import arm_worker
arm_worker(os.getppid())
Path(sys.argv[1]).write_text(str(os.getpid()))
time.sleep(90)
"""
    supervisor = """
import sys
from unienv_sim.assets._parity_runner import _run_process
_run_process([sys.executable, '-c', sys.argv[1], sys.argv[2]], sys.stderr, 90)
"""
    with subprocess.Popen([sys.executable, "-c", supervisor, worker, str(pid_file)], start_new_session=True) as process:
        deadline = time.monotonic() + 10
        try:
            while not pid_file.exists() and time.monotonic() < deadline:
                time.sleep(.02)
            worker_pid = int(pid_file.read_text())
            os.killpg(process.pid, signal.SIGKILL)
            assert process.wait(timeout=3) == -signal.SIGKILL
            from pathlib import Path

            stat = Path(f"/proc/{worker_pid}/stat")
            deadline = time.monotonic() + 3
            while stat.exists() and time.monotonic() < deadline:
                try:
                    if stat.read_text().rsplit(")", 1)[1].lstrip().startswith("Z"):
                        break  # Reparented but exited, holding no resources.
                except FileNotFoundError:
                    break
                time.sleep(.02)
            else:
                assert not stat.exists(), "supervisor SIGKILL left the worker alive"
        finally:
            if process.poll() is None:
                process.kill()


@pytest.mark.skipif(__import__("os").name != "posix", reason="POSIX SIGTERM handler")
def test_sigterm_publishes_all_finished_pairs_since_last_snapshot(tmp_path):
    import signal
    import sys
    import time

    supervisor = """
import sys, time
from pathlib import Path
from types import SimpleNamespace
from unienv_sim.assets import _parity_runner as runner

root = Path(sys.argv[1])
runner.monotonic = lambda: 0  # force only the initial periodic snapshot
runner._files = lambda args: ['one', 'two', 'three', 'interrupted', 'unstarted']
def pair(tmp, config, env):
    path = config['path']
    if path == 'interrupted':
        (root / 'in-progress').touch()
        time.sleep(90)
    return dict(source=path, backend=config['backend'], status='passed', items=[])
runner._run_asset = pair
raise SystemExit(runner.run(SimpleNamespace(samples=1, timeout=2, backends=['reference'],
    out=root / 'report.json', host_env=[], backend_device=[], device='cpu',
    visuals=False, seed=0, require_coverage=True)))
"""
    out = tmp_path / "report.json"
    with subprocess.Popen([sys.executable, "-c", supervisor, str(tmp_path)]) as process:
        try:
            deadline = time.monotonic() + 10
            while not (tmp_path / "in-progress").exists():
                assert process.poll() is None and time.monotonic() < deadline
                time.sleep(.02)
            assert [r['source'] for r in json.loads(out.read_text())['reports']] == ['one']
            process.send_signal(signal.SIGTERM)
            assert process.wait(timeout=5) == 128 + signal.SIGTERM
        finally:
            if process.poll() is None:
                process.kill()
    report = json.loads(out.read_text())
    assert [r['source'] for r in report['reports']] == ['one', 'two', 'three']
    assert report['failed'] == report['incomplete'] == 0
