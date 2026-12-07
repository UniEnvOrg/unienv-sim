"""Local and hosted Blender test requirements."""

import os
from pathlib import Path
import subprocess
import sys

import pytest


def pytest_configure(config):
    config.addinivalue_line('markers', 'blender_gpu: requires bpy with a real EEVEE graphics device')


@pytest.fixture(scope='session')
def bpy():
    try:
        return pytest.importorskip('bpy', exc_type=ImportError)
    except OSError as exc:
        pytest.skip(f'bpy unavailable: {exc}')


@pytest.fixture
def blender_host():
    from unienv_sim import HostConfig

    if interpreter := os.environ.get('UNIENV_BLENDER_TEST_PYTHON'):
        return HostConfig(interpreter=interpreter)
    if env := os.environ.get('BLENDER_ENV'):
        return HostConfig(env=env)
    pytest.skip('set BLENDER_ENV or UNIENV_BLENDER_TEST_PYTHON to a bpy host')


@pytest.fixture
def blender_docker_host():
    from unienv_sim import HostConfig

    if not (image := os.environ.get('BLENDER_DOCKER_IMAGE')):
        pytest.skip('set BLENDER_DOCKER_IMAGE to a local bpy + UniEnv Sim Docker image')
    return HostConfig(docker=image, gpus=os.environ.get('BLENDER_DOCKER_GPUS', 'all'),
                      docker_args=('--pull=never',))


def _probe(script, *, timeout=45):
    return subprocess.run([sys.executable, '-c', script], capture_output=True, text=True, timeout=timeout)


@pytest.fixture(scope='session')
def blender_gpu(bpy):
    # bpy can hard-crash in its graphics bootstrap. Probe the actual device in
    # a fresh process rather than treating an installed driver as a usable GPU.
    try:
        result = _probe('''
import bpy
import gpu
scene = bpy.context.scene
scene.render.engine = 'BLENDER_EEVEE'
scene.render.resolution_x = scene.render.resolution_y = 16
scene.eevee.taa_render_samples = 1
bpy.ops.render.render()
assert gpu.platform.device_type_get().lower() != 'software'
''')
    except subprocess.TimeoutExpired:
        pytest.skip('Blender EEVEE graphics probe timed out')
    if result.returncode:
        pytest.skip('Blender EEVEE needs a working hardware GPU')


@pytest.fixture
def software_draw(request, bpy):
    """Run CPU render assertions in a disposable process with a known ICD."""
    if os.environ.get('_UNIENV_TEST_BLENDER_SOFTWARE') == request.node.name:
        return True
    directories = (Path('/usr/share/vulkan/icd.d'), Path(sys.prefix) / 'share/vulkan/icd.d')
    icd = next((path for d in directories for path in sorted(d.glob('lvp_icd*.json'))), None)
    if icd is None:
        pytest.skip('CPU Blender draw tests require the lavapipe Vulkan ICD')
    env = dict(os.environ, VK_DRIVER_FILES=str(icd), VK_ICD_FILENAMES=str(icd),
               _UNIENV_TEST_BLENDER_SOFTWARE=request.node.name)
    result = subprocess.run([sys.executable, '-m', 'pytest', '-q', f'{request.node.path}::{request.node.name}'], env=env,
                            capture_output=True, text=True, timeout=90)
    assert result.returncode == 0, result.stdout + result.stderr
    return False  # the child already ran the assertions
