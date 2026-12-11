"""Only an isolated worker may update the opt-in milestone snapshot."""
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import time

import pytest

from unienv_sim.assets import _parity_progress as progress
from unienv_sim.assets import _parity_runner as runner

pytestmark = pytest.mark.skipif(os.name != 'posix' or not hasattr(os, 'O_NOFOLLOW'), reason='private POSIX snapshot')


def _wait(read, *, seconds=3):
    limit = time.monotonic() + seconds
    while time.monotonic() < limit:
        if result := read():
            return result
        time.sleep(.01)
    pytest.fail('synthetic worker did not reach its expected milestone')


def _read(path):
    if path.is_file():
        return json.loads(path.read_bytes())


def _path(cfg):
    return Path(cfg['base']) / f"parity-progress-{cfg['run']}" / 'latest.json'


def _cfg(base):
    base.mkdir(mode=0o700)
    return progress.new_run(base)(1)['progress']


def test_snapshot_exists_before_worker_exits_and_never_relays_raw_logs(tmp_path):
    cfg = _cfg(tmp_path / 'private')
    latest = _path(cfg)
    ack = tmp_path / 'release'
    script = '''
import json, sys, time
from pathlib import Path
from unienv_sim.assets._parity_progress import worker_notes
note = worker_notes(json.loads(sys.argv[1]))
note('world.initialize.begin')
print('unrelated backend message', flush=True)
while not Path(sys.argv[2]).exists():
    time.sleep(.01)
'''
    with (tmp_path / 'worker.log').open('w+b') as log:
        proc = subprocess.Popen([sys.executable, '-c', script, json.dumps(cfg), str(ack)], stdout=log, stderr=log)
        try:
            event = _wait(lambda: _read(latest))
            assert proc.poll() is None
            assert event == dict(schema=1, pair=1, phase='primary', sequence=1, stage='world.initialize.begin',
                                 worker_elapsed_s=event['worker_elapsed_s'])
            assert 0 <= event['worker_elapsed_s'] < 3
            assert str(tmp_path) not in latest.read_text()
            assert latest.stat().st_size < 256
            assert stat.S_IMODE(latest.stat().st_mode) == 0o600
            assert stat.S_IMODE(latest.parent.stat().st_mode) == 0o700
        finally:
            ack.touch()
            proc.wait(timeout=5)
        log.seek(0)
        assert log.read() == b'unrelated backend message\n'


def test_latest_is_bounded_and_distinguishes_phases_pairs_and_runs(tmp_path):
    cfg = _cfg(tmp_path / 'private')
    latest = _path(cfg)
    note = progress.worker_notes(cfg)
    note('worker.entry')
    _wait(lambda: _read(latest))
    for i in range(5_000):
        note('check.kinematics.begin')
    note('not-evidence:/private/path\n' * 5000)
    event = _wait(lambda: e if (e := _read(latest)) and e['sequence'] == progress._MAX_UPDATES else None)
    assert event['stage'] == 'check.kinematics.begin' and latest.stat().st_size < 256
    assert list(latest.parent.iterdir()) == [latest]
    assert progress.new_run(latest.parent.parent)(progress._MAX_PAIRS + 1) == {}
    # Model stock sequential phases using real disposable subprocesses (the old
    # worker is gone before the new phase can write, unlike parallel worlds).
    script = '''
import json, sys, time
from unienv_sim.assets._parity_progress import worker_notes
worker_notes(json.loads(sys.argv[1]), surrogate=sys.argv[2]=='surrogate')('worker.entry')
time.sleep(.12)
'''
    for number, phase in [(1, 'surrogate'), (2, 'primary')]:
        child = subprocess.run([sys.executable, '-c', script, json.dumps({**cfg, 'pair': number}), phase], timeout=5)
        assert child.returncode == 0
        event = _read(latest)
        assert (event['pair'], event['phase'], event['sequence']) == (number, phase, 1)
    new = progress.new_run(Path(cfg['base']))(1)['progress']
    assert new['run'] != cfg['run'] and not _path(new).exists()
    assert progress.worker_notes({**cfg, 'run': '../untrusted'}) is None
    assert progress.worker_notes({**cfg, 'pair': True}) is None


def test_interrupted_replace_keeps_complete_old_record_without_reading_corruption(tmp_path, monkeypatch):
    cfg = _cfg(tmp_path / 'private')
    latest = _path(cfg)
    fd = progress._open_run(cfg['base'], cfg['run'])
    try:
        progress._replace(fd, b'{"previous":true}\n')
        with monkeypatch.context() as patch:
            def stop(*args, **kwargs):
                raise OSError('simulated stop before rename')

            patch.setattr(progress.os, 'replace', stop)
            with pytest.raises(OSError):
                progress._replace(fd, b'{"not_installed":true}\n')
        assert latest.read_bytes() == b'{"previous":true}\n'
        (latest.parent / '.latest.tmp').write_bytes(b'\xff\n' + b'x' * 32768)
        latest.write_bytes(b'\xff\nprevious private corruption')
        # Neither stale file participates in emission, parsing, or verdicts.
        progress._replace(fd, b'{"next":true}\n')
        assert latest.read_bytes() == b'{"next":true}\n'
        assert list(latest.parent.iterdir()) == [latest]
    finally:
        os.close(fd)


@pytest.mark.parametrize('slow_write', [False, True])
def test_worker_timeout_preserves_snapshot_and_cleanup_even_with_full_stderr(tmp_path, slow_write):
    cfg = _cfg(tmp_path / 'private')
    latest = _path(cfg)
    script = '''
import json, pathlib, sys, time
from unienv_sim.assets import _parity_progress as p
old = p._replace
latest = pathlib.Path(sys.argv[2])
def slow(fd, body):
    if b'collision_geometry' in body:
        time.sleep(20)
    old(fd, body)
if sys.argv[3]=='True':
    p._replace = slow
note = p.worker_notes(json.loads(sys.argv[1]))
note('world.initialize.begin')
while not latest.exists():
    time.sleep(.005)
note('check.collision_geometry.begin')
time.sleep(20)
'''
    read_fd, write_fd = os.pipe()
    try:
        os.set_blocking(write_fd, False)
        with pytest.raises(BlockingIOError):
            while True:
                os.write(write_fd, b'z'*4096)
        os.set_blocking(write_fd, True)
        # The controller's real stderr is a full pipe that stays open. Any
        # attempt to synchronously report progress there would hang this test.
        controller = '''
import sys, subprocess
from unienv_sim.assets._parity_runner import _run_process
with open(sys.argv[1], 'w+b') as log:
    try:
        _run_process([sys.executable, '-c', *sys.argv[2:]], log, 1.0)
    except subprocess.TimeoutExpired:
        print('worker group cleaned up', flush=True)
    else:
        raise SystemExit(7)
'''
        proc = subprocess.Popen([sys.executable, '-c', controller, str(tmp_path / 'worker.log'), script,
                                 json.dumps(cfg), str(latest), str(slow_write)], stderr=write_fd,
                                stdout=subprocess.PIPE, text=True)
        try:
            output, _ = proc.communicate(timeout=4)
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait(timeout=2)
        assert proc.returncode == 0 and output == 'worker group cleaned up\n'
        event = _read(latest)
        assert event['stage'] == ('world.initialize.begin' if slow_write else 'check.collision_geometry.begin')
        assert not (tmp_path / 'worker.log').read_bytes()
    finally:
        os.close(write_fd)
        os.close(read_fd)


def test_slow_snapshot_sink_does_not_delay_successful_worker_exit(tmp_path):
    cfg = _cfg(tmp_path / 'private')
    started = tmp_path / 'writer-is-blocked'
    script = '''
import json, pathlib, sys, time
from unienv_sim.assets import _parity_progress as p
started = pathlib.Path(sys.argv[2])
def slow(fd, body):
    started.touch()
    time.sleep(20)
p._replace = slow
note = p.worker_notes(json.loads(sys.argv[1]))
note('worker.entry')
while not started.exists():
    time.sleep(.005)
note('row.write.end')
print('normal result', flush=True)
'''
    result = subprocess.run([sys.executable, '-c', script, json.dumps(cfg), str(started)],
                            capture_output=True, text=True, timeout=4)
    assert started.exists() and result.returncode == 0
    assert result.stdout == 'normal result\n' and result.stderr == '' and not _path(cfg).exists()


def test_stock_snapshot_does_not_change_synthetic_report_or_stderr(tmp_path):
    pytest.importorskip('mujoco')
    shape = tmp_path / 'toy.xml'
    shape.write_text('<mujoco><worldbody><body name="obj"><geom type="box" size=".1 .2 .3"/>'
                     '</body></worldbody></mujoco>')
    command = [sys.executable, '-m', 'unienv_sim', 'assets', 'parity', '--source', str(shape),
               '--backends', 'mujoco', '--device', 'cpu', '--samples', '1']
    root = tmp_path / 'private'
    root.mkdir(mode=0o700)
    public = tmp_path / 'public'
    public.mkdir()
    public.chmod(0o755)  # Test the policy regardless of the test runner's umask.
    redirected = tmp_path / 'redirected'
    redirected.mkdir(mode=0o700)
    symlink = tmp_path / 'symlink'
    symlink.symlink_to(redirected)
    base = tmp_path / 'default.json'
    for i, flags in enumerate([[], *(['--progress-dir', str(p)] for p in (root, public, symlink))]):
        out = base if not flags else tmp_path / f'with-{i}.json'
        result = subprocess.run([*command, '--out', str(out), *flags], capture_output=True, text=True, timeout=25)
        assert result.returncode == 0 and 'Loaded parity:' in result.stdout, result.stderr
        assert 'progress' not in result.stderr and out.read_bytes() == base.read_bytes()
        if not flags:
            assert not list(root.iterdir())
    assert not list(public.iterdir()) and not list(redirected.iterdir())
    (run,) = list(root.iterdir())
    event = _read(run / 'latest.json')
    assert event['schema'] == 1 and event['pair'] == 1 and event['stage'] in progress._STAGES
