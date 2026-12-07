"""Fresh subprocesses exercise import order without initializing a GPU client."""

import os
import subprocess
import sys

import pytest


@pytest.mark.parametrize("settings,already_loaded,expected,message", [
    ({}, False, "false", "defaulted"),
    ({"XLA_PYTHON_CLIENT_PREALLOCATE": "true"}, False, "true", None),
    ({"XLA_PYTHON_CLIENT_ALLOCATOR": "platform"}, False, None, None),
    ({"XLA_PYTHON_CLIENT_MEM_FRACTION": ".2"}, False, None, None),
    ({"XLA_CLIENT_MEM_FRACTION": ".2"}, False, None, None),
    ({}, True, None, "already imported"),
    ({"XLA_PYTHON_CLIENT_PREALLOCATE": "false"}, True, "false", None),
    ({"XLA_PYTHON_CLIENT_PREALLOCATE": "true"}, True, "true", "already imported"),
    ({"XLA_PYTHON_CLIENT_ALLOCATOR": "platform"}, True, None, None),
])
def test_jax_allocator_import_policy(settings, already_loaded, expected, message):
    env = {k: v for k, v in os.environ.items() if not k.startswith("XLA_PYTHON_CLIENT_")
           and k != "XLA_CLIENT_MEM_FRACTION"}
    env.update(settings, JAX_PLATFORMS="cpu")
    script = """import logging, os, sys
logging.basicConfig(level=logging.DEBUG)
assert 'jax' not in sys.modules
"""
    if already_loaded:
        script += "import jax\n"
    script += f"""from unienv_sim_mjx import functional
from unienv_sim_mjx import functional
assert os.environ.get('XLA_PYTHON_CLIENT_PREALLOCATE') == {expected!r}
"""
    out = subprocess.run([sys.executable, "-c", script], check=True, env=env, text=True, capture_output=True)
    lines = [line for line in out.stderr.splitlines() if ":unienv_sim_mjx._jax:" in line]
    assert len(lines) == (1 if message else 0)
    if message:
        assert message in lines[0]
