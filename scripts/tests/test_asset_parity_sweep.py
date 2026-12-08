import json
from pathlib import Path

import pytest


with pytest.MonkeyPatch.context() as setup:
    setup.syspath_prepend(str(Path(__file__).resolve().parents[1]))
    import asset_parity_sweep as sweep


def test_resume_requires_the_same_plan(tmp_path):
    out = tmp_path / 'audit'
    plan = dict(commit='first', command=['sweep'], settings={'timeout': 900}, inputs=['a.xml'])
    sweep._start_plan(out, plan, False)
    sweep._start_plan(out, {**plan, 'command': ['sweep', '--resume']}, True)
    for change in ({'commit': 'second'}, {'settings': {'timeout': 901}}, {'inputs': ['b.xml']}):
        with pytest.raises(ValueError, match='Cannot resume'):
            sweep._start_plan(out, {**plan, **change}, True)


def test_only_a_single_revision_and_ordered_prefix_can_be_resumed(tmp_path):
    path = tmp_path / 'mujoco.json'
    inputs = ['a.xml', 'b.xml']
    rows = [dict(source=value, backend='mujoco', audit_commit='commit') for value in inputs]

    def save(reports, *, commit='commit', schema=1):
        path.write_text(json.dumps({'schema': schema, 'audit_commit': commit, 'reports': reports}))

    assert sweep._read_progress(path, 'commit', 'mujoco', inputs) == []
    save(rows[:1])
    assert sweep._read_progress(path, 'commit', 'mujoco', inputs) == rows[:1]
    save(rows)
    assert sweep._read_progress(path, 'commit', 'mujoco', inputs) == rows
    for broken in ([rows[1]], rows[::-1], rows[:1] * 2, rows + rows,
                   [rows[0], {**rows[1], 'backend': 'mjx'}],
                   [rows[0], {**rows[1], 'audit_commit': 'other'}]):
        save(broken)
        with pytest.raises(ValueError, match='refusing changed, mixed-revision'):
            sweep._read_progress(path, 'commit', 'mujoco', inputs)
    save(rows, commit='other')
    with pytest.raises(ValueError, match='refusing changed, mixed-revision'):
        sweep._read_progress(path, 'commit', 'mujoco', inputs)


def test_backend_worker_paths_are_checked_without_resolving_environment_links(tmp_path):
    import sys

    python = tmp_path / 'env' / 'python'
    python.parent.mkdir()
    python.symlink_to(sys.executable)
    assert sweep.python_paths([f'genesis={python}'], ['genesis', 'mjx']) == {'genesis': str(python)}
    for bad in (['genesis=python'], ['genesis=/not-an-interpreter'], [f'mujoco={python}'],
                [f'genesis={python}'] * 2):
        with pytest.raises(ValueError, match='Expected one BACKEND'):
            sweep.python_paths(bad, ['genesis', 'mjx'])
