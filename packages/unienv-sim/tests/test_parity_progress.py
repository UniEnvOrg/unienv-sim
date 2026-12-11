"""The opt-in progress stream is live and orthogonal to the parity result."""
import json
import subprocess
import sys

import pytest

from unienv_sim.assets import _parity_runner as runner


def _events(stderr):
    prefix = 'Loaded parity progress '
    return [json.loads(line[len(prefix):]) for line in stderr.splitlines() if line.startswith(prefix)]


def test_progress_reaches_stderr_before_worker_exits_without_changing_log(tmp_path, monkeypatch):
    trace = tmp_path / 'progress.jsonl'
    ack = tmp_path / 'observed'
    script = '''
from pathlib import Path
import sys, time
trace, ack = map(Path, sys.argv[1:])
trace.write_text('{"stage":"blocked.begin"}\\n')
print('unrelated backend message', flush=True)
while not ack.exists():
    time.sleep(.01)
'''
    seen = []

    def on_event(line):
        seen.append(json.loads(line))
        ack.touch()

    monkeypatch.setattr(runner, '_emit_progress', on_event)
    with (tmp_path / 'private.log').open('w+b') as log:
        runner._run_process([sys.executable, '-c', script, str(trace), str(ack)], log, 5., trace=trace)
        log.seek(0)
        assert log.read() == b'unrelated backend message\n'
    assert seen == [{'stage': 'blocked.begin'}]


def test_progress_preserves_deadline_and_unfinished_stage(tmp_path, monkeypatch):
    trace = tmp_path / 'progress.jsonl'
    script = '''
from pathlib import Path
import sys, time
Path(sys.argv[1]).write_text('{"stage":"blocked.begin"}\\n')
time.sleep(20)
'''
    seen = []
    monkeypatch.setattr(runner, '_emit_progress', lambda line: seen.append(json.loads(line)))
    with (tmp_path / 'private.log').open('w+b') as log:
        with pytest.raises(subprocess.TimeoutExpired):
            runner._run_process([sys.executable, '-c', script, str(trace)], log, 1., trace=trace)
    assert seen == [{'stage': 'blocked.begin'}]


def test_stock_progress_is_opt_in_and_does_not_change_a_synthetic_result(tmp_path):
    pytest.importorskip('mujoco')
    shape = tmp_path / 'toy.xml'
    shape.write_text('<mujoco><worldbody><body name="obj"><geom type="box" size=".1 .2 .3"/>'
                     '</body></worldbody></mujoco>')
    command = [sys.executable, '-m', 'unienv_sim', 'assets', 'parity', '--source', str(shape),
               '--backends', 'mujoco', '--device', 'cpu', '--samples', '1']
    with_trace = tmp_path / 'trace.json'
    plain = tmp_path / 'plain.json'
    a = subprocess.run([*command, '--out', str(plain)], capture_output=True, text=True, timeout=25)
    b = subprocess.run([*command, '--out', str(with_trace), '--progress'], capture_output=True, text=True, timeout=25)
    assert a.returncode == b.returncode == 0, (a.stderr, b.stderr)
    assert plain.read_bytes() == with_trace.read_bytes()
    assert not _events(a.stderr) and not _events(b.stdout)
    events = _events(b.stderr)
    stages = [e['stage'] for e in events]
    milestones = ['discovery.begin', 'discovery.end', 'pair.begin', 'worker.launch', 'worker.entry',
                  'asset.load.begin', 'asset.load.end', 'world.create.begin', 'world.initialize.end',
                  'representation_evidence.begin', 'check.collision_geometry.begin',
                  'world.close.end', 'row.write.end', 'pair.end']
    assert [s for s in stages if s in milestones] == milestones
    assert str(tmp_path) not in '\n'.join(json.dumps(e) for e in events)
    assert all(e['schema'] == 1 and e['elapsed_s'] >= 0 for e in events)
    assert all(e['backend'] == 'mujoco' and e['pair'] == 1 for e in events[2:])
