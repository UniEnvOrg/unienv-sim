"""Local and hosted Blender test requirements."""

import os
import subprocess
import sys
from pathlib import Path

import pytest


def pytest_configure(config):
    config.addinivalue_line('markers', 'blender_gpu: requires bpy with a real EEVEE graphics device')
    config.addinivalue_line('markers', 'hosting: tests that start a real host subprocess or container')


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
    pytest.skip('set UNIENV_BLENDER_TEST_PYTHON to the Blender host interpreter')


@pytest.fixture
def blender_docker_host():
    from unienv_sim import HostConfig

    if not (image := os.environ.get('BLENDER_DOCKER_IMAGE')):
        pytest.skip('set BLENDER_DOCKER_IMAGE to a local bpy + UniEnv Sim Docker image')
    return HostConfig(docker=image, gpus=os.environ.get('BLENDER_DOCKER_GPUS', 'all'),
                      docker_args=('--pull=never',))


def _probe(script, *, timeout=45):
    return subprocess.run([sys.executable, '-c', script], capture_output=True, text=True, timeout=timeout)


def _require_gpu() -> bool:
    return os.environ.get('UNIENV_SIM_REQUIRE_GPU') == '1'


def _gpu_absent(reason):
    if _require_gpu():
        pytest.fail(reason, pytrace=False)
    pytest.skip(reason)


def _gpu_probe_failed(reason):
    if _require_gpu():
        pytest.fail(reason, pytrace=False)
    pytest.xfail(reason)


@pytest.fixture(scope='session')
def blender_gpu(bpy):
    if sys.platform.startswith('linux') and not (
        any(Path('/dev/dri').glob('renderD*')) or any(Path('/dev').glob('nvidia[0-9]*'))
    ):
        _gpu_absent('No Linux GPU render device is visible to Blender')
    # Detect a deliberately selected software Vulkan ICD without entering bpy's
    # native graphics bootstrap, which can crash before it reports the device.
    icds = os.getenv('VK_DRIVER_FILES') or os.getenv('VK_ICD_FILENAMES')
    if bpy.context.preferences.system.gpu_backend == 'VULKAN' and icds and all(
        Path(icd).name.startswith(('lvp_icd', 'swrast_icd')) for icd in icds.split(os.pathsep)
    ):
        _gpu_absent('Only software Vulkan ICDs are selected')
    try:
        result = _probe('''
import bpy
import gpu
scene = bpy.context.scene
scene.render.engine = 'BLENDER_EEVEE'
scene.render.resolution_x = scene.render.resolution_y = 16
scene.eevee.taa_render_samples = 1
if 'FINISHED' not in bpy.ops.render.render():
    raise RuntimeError('EEVEE did not finish a probe frame')
if gpu.platform.device_type_get().lower() == 'software':
    raise SystemExit(77)
''')
    except subprocess.TimeoutExpired:
        _gpu_probe_failed('Blender EEVEE graphics probe timed out')
    if result.returncode == 77:
        _gpu_absent('Blender EEVEE selected a software device')
    if result.returncode:
        detail = (result.stderr.strip() or result.stdout.strip()).splitlines()
        _gpu_probe_failed(f'Blender EEVEE probe failed (exit {result.returncode}): '
                          f'{detail[-1] if detail else "no process output"}')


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
