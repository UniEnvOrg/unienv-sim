"""Fresh CPU subprocesses exercise the allocator policy and real import orders."""

import os
import subprocess
import sys

import pytest


@pytest.mark.parametrize("settings,prepare,expected,log_count", [
    ({}, "", "false", 1),
    ({}, "import jax", "false", 1),
    ({}, "import jax\njax.devices('cpu')", "false", 1),
    ({"XLA_PYTHON_CLIENT_PREALLOCATE": "true"}, "", "true", 0),
    ({"XLA_PYTHON_CLIENT_PREALLOCATE": "true"}, "import jax", "true", 0),
    ({"XLA_PYTHON_CLIENT_PREALLOCATE": "false"}, "import jax", "false", 0),
    ({"XLA_PYTHON_CLIENT_ALLOCATOR": "platform"}, "", None, 0),
    ({"XLA_PYTHON_CLIENT_ALLOCATOR": "platform"}, "import jax", None, 0),
    ({"XLA_PYTHON_CLIENT_MEM_FRACTION": ".2"}, "import jax", None, 0),
    ({"XLA_CLIENT_MEM_FRACTION": ".2"}, "import jax", None, 0),
])
def test_jax_allocator_import_policy(settings, prepare, expected, log_count):
    out = _run_python(settings, f"""
{prepare}
from unienv_sim_mjx import functional
from unienv_sim_mjx import functional
assert os.environ.get('XLA_PYTHON_CLIENT_PREALLOCATE') == {expected!r}
""")
    assert len(out) == log_count
    assert all("DEBUG:" in line and "defaulted" in line for line in out)


def test_jax_allocator_default_survives_missing_initialization_probe():
    out = _run_python({}, """
from unittest.mock import patch
from jax._src import xla_bridge

if hasattr(xla_bridge, 'backends_are_initialized'):
    del xla_bridge.backends_are_initialized
with patch('jax.extend.backend.backends') as backends:
    from unienv_sim_mjx import functional
    backends.assert_not_called()
assert os.environ['XLA_PYTHON_CLIENT_PREALLOCATE'] == 'false'
""")
    assert len(out) == 1
    assert "DEBUG:" in out[0] and "defaulted" in out[0]


def test_make_world_mjx_defaults_before_gpu_client_creation():
    out = _run_python({}, """
from unienv_sim import SceneSpec, make_world
import jax  # Also cover core/third-party imports that load JAX before MJX.
world = make_world(SceneSpec(.02), physics='mjx', device='cpu')
try:
    world.freeze_scene()
    assert os.environ['XLA_PYTHON_CLIENT_PREALLOCATE'] == 'false'
finally:
    world.close()
""")
    assert len(out) == 1
    assert "DEBUG:" in out[0] and "defaulted" in out[0]


def _run_python(settings, script):
    env = {k: v for k, v in os.environ.items() if not k.startswith("XLA_PYTHON_CLIENT_")
           and k != "XLA_CLIENT_MEM_FRACTION"}
    env.update(settings, JAX_PLATFORMS="cpu")
    setup = """import logging, os, sys
logging.basicConfig(level=logging.DEBUG)
assert 'jax' not in sys.modules
"""
    out = subprocess.run([sys.executable, "-c", setup + script], env=env, text=True, capture_output=True, timeout=120)
    assert out.returncode == 0, out.stderr
    return [line for line in out.stderr.splitlines() if ":unienv_sim_mjx._jax:" in line]


@pytest.mark.parametrize("explicit,expected", [(None, "egl"), ("glfw", "glfw")])
def test_functional_sets_gl_before_mujoco_import(explicit, expected):
    _run_python({}, f"""
os.environ.pop('MUJOCO_GL', None)
os.environ.pop('PYOPENGL_PLATFORM', None)
if {explicit!r} is not None:
    os.environ['MUJOCO_GL'] = {explicit!r}
from unienv_sim_mjx import functional
from mujoco import GLContext
assert os.environ['MUJOCO_GL'] == {expected!r}
assert GLContext.__module__ == 'mujoco.' + {expected!r}
""")
