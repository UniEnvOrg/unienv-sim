"""MJCF may be the first MuJoCo import in a task process."""
import importlib.util
import os
import subprocess
import sys
from ctypes.util import find_library

import pytest


@pytest.mark.parametrize('platform', ['egl', 'glfw'])
def test_mjcf_first_respects_gl_platform(tmp_path, platform):
    if importlib.util.find_spec('mujoco') is None:
        pytest.skip('MJCF needs MuJoCo')
    if platform == 'egl' and not find_library('EGL'):
        pytest.skip('MJCF EGL import needs libEGL, but does not need a GPU context')
    path = tmp_path / 'shape.xml'
    path.write_text('<mujoco><worldbody><geom type="sphere" size=".1"/></worldbody></mujoco>')
    env = {name: value for name, value in os.environ.items() if name not in ('MUJOCO_GL', 'PYOPENGL_PLATFORM')}
    if platform == 'glfw':
        env['MUJOCO_GL'] = platform
    subprocess.run([sys.executable, '-c', '''
import os, sys
from pathlib import Path
from unienv_sim.assets.importers.mjcf import MJCFImporter
assert "mujoco" not in sys.modules
MJCFImporter().load(Path(sys.argv[1]))
assert os.environ["MUJOCO_GL"] == sys.argv[2]
''', str(path), platform], env=env, check=True, timeout=30)
