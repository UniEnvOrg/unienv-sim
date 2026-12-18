"""The EGL ordinal is not the host's nvidia-smi index when CUDA is remapped."""
import numpy as np
import pytest
from unienv_sim_mujoco import gpu


def test_egl_ordinal_follows_cuda_visibility(monkeypatch, tmp_path):
    icd = tmp_path / "10_nvidia.json"
    icd.touch()
    monkeypatch.setattr(gpu, "_EGL", icd)
    monkeypatch.setattr(gpu, "_nvidia", lambda: {0: ("GPU zero", "10de:0000"), 1: ("GPU one", "10de:0001")})
    monkeypatch.delenv("MUJOCO_EGL_DEVICE_ID", raising=False)
    monkeypatch.delenv("__EGL_VENDOR_LIBRARY_FILENAMES", raising=False)
    monkeypatch.setenv("MUJOCO_GL", "egl")
    monkeypatch.setenv("CUDA_VISIBLE_DEVICES", "1,0")
    settings, selected = gpu._selection("auto", "gl")
    assert settings["MUJOCO_EGL_DEVICE_ID"] == "0"
    assert selected[0] == 1
    settings, selected = gpu._selection(0, "gl")
    assert settings["MUJOCO_EGL_DEVICE_ID"] == "1"
    assert selected[0] == 0
    monkeypatch.setenv("CUDA_VISIBLE_DEVICES", "1")
    with pytest.raises(ValueError, match="not in CUDA_VISIBLE_DEVICES"):
        gpu._selection(0, "gl")


def test_two_live_filament_worlds_render_independently():
    from unienv_sim import make_world
    from unienv_sim.conformance.scenes import initialize
    from unienv_sim.conformance.helpers import projection_scene
    from unienv_sim.world.graphics import GraphicsUnavailable

    # Do not require a particular NVIDIA card or a display in the package suite.
    if error := gpu.vulkan_unavailable("cpu", None):
        pytest.skip(error)
    scene = projection_scene("mujoco.filament", ["rgb", "depth", "seg_visual"])
    worlds = []
    try:
        for _ in range(2):
            world = make_world(scene, physics="mujoco", render_options={"mujoco": {"device": "cpu"}})
            worlds.append(world)
            initialize(world)
        first = worlds[0].render_pipeline.render(["camera"])["camera"]
        second = worlds[1].render_pipeline.render(["camera"])["camera"]
        again = worlds[0].render_pipeline.render(["camera"])["camera"]
        for key in first:
            np.testing.assert_array_equal(again[key], first[key])
            np.testing.assert_array_equal(second[key], first[key])
    except GraphicsUnavailable as exc:
        pytest.skip(str(exc))
    finally:
        for world in worlds:
            world.close()


def test_egl_render_holds_one_binding_across_cameras_and_rows(monkeypatch):
    from dataclasses import replace
    from contextlib import contextmanager

    from unienv_sim import make_world
    from unienv_sim.conformance.scenes import initialize
    from unienv_sim.conformance.helpers import projection_scene
    from unienv_sim.world.graphics import GraphicsUnavailable

    scene = projection_scene("mujoco.gl", ["rgb", "depth", "seg_visual"])
    scene.cameras.append(replace(scene.cameras[0], name="second"))
    world = make_world(scene, physics="mujoco", num_envs=3)
    try:
        initialize(world)
        renderer = world._composed_world
        if renderer.graphics_paths["gl"][0] != "opengl-egl":
            pytest.skip("requires classic EGL")
        pipeline = world.render_pipeline
        names = ["camera", "second"]
        try:
            expected = pipeline.render(names)
        except (ImportError, GraphicsUnavailable) as exc:
            pytest.skip(str(exc))
        surface = renderer._egl_surface
        original = surface.as_current
        binds = []

        @contextmanager
        def count_binding():
            binds.append(1)
            with original():
                yield

        monkeypatch.setattr(surface, "as_current", count_binding)
        actual = pipeline.render(names)
        assert len(binds) == 1
        for name in names:
            for field in actual[name]:
                np.testing.assert_array_equal(actual[name][field], expected[name][field])
    finally:
        world.close()


def test_gl_cubemap_and_pinhole_use_independent_sample_counts():
    """Even same-sized viewports need different buffers; alternate them on one GL world."""
    from dataclasses import replace

    from unienv_sim import Distortion, Intrinsics, make_world
    from unienv_sim.conformance.helpers import projection_scene
    from unienv_sim.conformance.scenes import initialize
    from unienv_sim.world.graphics import GraphicsUnavailable

    scene = projection_scene("mujoco.gl", ["rgb", "depth", "seg_visual"])
    camera = replace(scene.cameras[0], resolution=(112, 112))
    # f=54 gives a 108-pixel face plus two guard pixels on each side.
    lens = replace(camera, name="lens", intrinsics=Intrinsics(54, 54, 55.5, 55.5),
                   distortion=Distortion("equidistant", (0.,) * 4))
    scene.cameras = [lens, camera]
    world = make_world(scene, physics="mujoco")
    try:
        initialize(world)
        adapter = world.render_pipeline.renderer_for_route(("mujoco", "gl"))
        samples = adapter.host_model.vis.quality.offsamples
        draw = world.render_pipeline.render
        expected = {}
        for name in ("lens", "camera"):
            expected[name] = {k: v.copy() for k, v in draw([name])[name].items()}
            assert np.any(expected[name]["seg_visual"] > 0)
            assert adapter.host_model.vis.quality.offsamples == samples
            counts = {r.context.offSamples for r in adapter._gl.values()}
            assert counts == ({0} if name == "lens" else {0, samples})
        actual = draw(["lens", "camera"])
        for name, frame in expected.items():
            for output, image in frame.items():
                np.testing.assert_array_equal(actual[name][output], image)
    except GraphicsUnavailable as exc:
        pytest.skip(str(exc))
    finally:
        world.close()


def test_split_renderer_reads_grouped_gpu_option():
    from unienv_sim import PhysicsSpec, make_world
    from unienv_sim.conformance.helpers import projection_scene
    from unienv_sim.conformance.scenes import initialize
    from unienv_sim.world.graphics import GraphicsUnavailable

    scene = projection_scene("mujoco.gl", ["depth"])
    scene.physics = PhysicsSpec(backends={"mujoco": {"adapter": {"render_gpu": "system"}}})
    world = make_world(scene, physics="reference", render="mujoco")
    try:
        initialize(world)
        assert world.render_pipeline.renderers["mujoco"]._gpu == "system"
    except GraphicsUnavailable as exc:
        pytest.skip(str(exc))
    finally:
        world.close()


def test_vulkan_probe_subprocess_matches_lavapipe():
    if not gpu.lavapipe():
        pytest.skip("requires a software Vulkan ICD")
    _, _, devices, refusal = gpu._vulkan_probe("cpu", None)
    assert refusal is None and devices


def test_osmesa_projection_across_viewports_and_rebuilds():
    """OSMesa and EGL cannot share one process; test the public context in isolation."""
    from ctypes.util import find_library
    import os
    import subprocess
    import sys

    if not sys.platform.startswith("linux") or not find_library("OSMesa"):
        pytest.skip("requires libOSMesa on Linux")
    subprocess.run([sys.executable, "-c", """
from dataclasses import replace
import numpy as np
from unienv_sim import make_world
from unienv_sim.conformance.scenes import initialize
from unienv_sim.conformance.helpers import projection_scene

scene = projection_scene('mujoco.gl', ['rgb', 'depth', 'seg_visual'])
scene.cameras.append(replace(scene.cameras[0], name='smaller', resolution=(104, 72)))
world = make_world(scene, physics='mujoco', num_envs=2,
                   render_options={'mujoco': {'graphics': 'opengl-osmesa', 'device': 'cpu'}})
try:
    mask = [False, True]
    frames = []
    for _ in range(2):
        initialize(world)
        pipeline = world.render_pipeline
        frames.append(pipeline.render(['camera', 'smaller'], mask))
        assert pipeline.output_metadata('camera', 'rgb')['render_api'] == 'opengl-osmesa'
    for name, frame in frames[0].items():
        assert np.any(frame['seg_visual'] > 0)
        assert np.isfinite(frame['depth']).any()
        for key, value in frame.items():
            np.testing.assert_array_equal(value, frames[1][name][key])
finally:
    world.close()
"""], env=dict(os.environ, MUJOCO_GL="osmesa", PYOPENGL_PLATFORM="osmesa"), check=True, timeout=60)
