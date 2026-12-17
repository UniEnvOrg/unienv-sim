import os
from pathlib import Path
import subprocess
import sys

import pytest

with pytest.MonkeyPatch.context() as setup:
    setup.syspath_prepend(str(Path(__file__).resolve().parents[1]))
    import backend_overlay as overlay


def test_launchers_keep_checkout_but_strip_candidate_from_anchor(tmp_path):
    site = tmp_path / 'private site'
    top, floor = tmp_path / 'top', tmp_path / 'floor'
    overlay._launcher(top, sys.executable, site, top=True)
    overlay._launcher(floor, sys.executable, site, top=False)
    env = {**os.environ, 'PYTHONPATH': 'checkout:other'}
    script = 'import os; print(os.environ["PYTHONPATH"])'
    env['PYTHONPATH'] = subprocess.check_output([top, '-c', script], env=env, text=True).strip()
    assert env['PYTHONPATH'] == f'{site}:checkout:other'
    assert subprocess.check_output([floor, '-c', script], env=env, text=True).strip() == 'checkout:other'


def test_only_install_hashed_wheels_into_private_overlay_and_reuse(tmp_path, monkeypatch):
    commands = []
    checks = []
    monkeypatch.setattr(overlay, '_verify', lambda *a: checks.append(a))
    monkeypatch.setattr(subprocess, 'run', lambda cmd, **kw: commands.append(cmd))
    profiles = overlay.wheel_sets()
    candidate, anchor = overlay.prepare(profiles['mjwarp'], tmp_path, 'python', 'anchor', env={})
    assert overlay.prepare(profiles['mjx'], tmp_path, 'python', 'anchor', env={}) == (candidate, anchor)
    create, install = commands
    assert checks[-1][0] == anchor
    assert checks[-1][1] == {'mujoco': profiles['mjwarp']['floor']['mujoco']}
    assert checks[-1][2]['PYTHONPATH'].startswith(str(candidate.parent / 'site'))
    assert '--system-site-packages' in create
    assert install[0] == create[-1] / 'bin/python'
    assert {'--require-hashes', '--only-binary=:all:', '--no-deps', '--isolated'} <= set(install)
    assert install[install.index('--target') + 1].is_relative_to(tmp_path)
    requirements = install[-1].read_text().splitlines()
    assert len(requirements) == len(profiles['mjwarp']['top'])
    assert all('==' in line and len(line.partition('--hash=sha256:')[2]) == 64 for line in requirements)
