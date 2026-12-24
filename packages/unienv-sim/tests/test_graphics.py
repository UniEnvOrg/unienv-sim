from dataclasses import asdict

import pytest

from unienv_sim import Graphics, PhysicsCapabilities, RenderCapabilities
from unienv_sim.world.graphics import configure_graphics


def test_distinguishes_array_devices_from_graphics_hardware():
    caps = RenderCapabilities(output_devices=("cpu",), graphics=(Graphics("vulkan", ("gpu:vulkan", "cpu"), ("gpu:vulkan",)),))
    assert asdict(caps)["graphics"] == ({"api": "vulkan", "devices": ("gpu:vulkan", "cpu"), "verified": ("gpu:vulkan",)},)
    assert caps.output_devices == ("cpu",)
    assert PhysicsCapabilities().devices == ("cuda",)
    with pytest.raises(ValueError, match="subset"):
        Graphics("vulkan", ("gpu:vulkan",), ("cpu",))
    with pytest.raises(ValueError, match="devices"):
        Graphics("vulkan", ("cuda",))
    with pytest.raises(ValueError, match="only once"):
        RenderCapabilities(graphics=caps.graphics * 2)


def test_default_prefers_first_verified_available_path_and_does_not_silently_fallback():
    caps = RenderCapabilities(graphics=(Graphics("egl", ("gpu:opengl",), ("gpu:opengl",)),
                                       Graphics("osmesa", ("cpu",), ("cpu",)),
                                       Graphics("vulkan", ("cpu",))))
    variants = {"raster": caps}
    assert configure_graphics("example", variants, {}) == {"raster": ("egl", "gpu:opengl")}
    probe = lambda _v, api, _d: "EGL unavailable" if api == "egl" else None
    assert configure_graphics("example", variants, {}, available=probe) == {"raster": ("osmesa", "cpu")}
    with pytest.raises(ValueError, match=r"example.raster.*available here: osmesa/cpu.*EGL unavailable"):
        configure_graphics("example", variants, {"device": "gpu:opengl"}, available=probe)
    assert configure_graphics("example", variants, {"graphics": {"raster": "vulkan"}}) == {"raster": ("vulkan", "cpu")}
    with pytest.raises(ValueError, match="unknown render_options"):
        configure_graphics("example", variants, {"typo": True})
    with pytest.raises(ValueError, match="unrouted variants"):
        configure_graphics("example", variants, {"device": {"typo": "cpu"}})
    with pytest.raises(ValueError, match="unverified"):
        configure_graphics("example", {"raster": RenderCapabilities(graphics=caps.graphics[-1:])}, {})


def test_render_options_for_split_renderer_and_graphics_metadata():
    from unienv_sim import CameraSpec, Intrinsics, SceneSpec, make_world
    from unienv_sim.conformance.scenes import initialize

    scene = SceneSpec(.02, cameras=[CameraSpec("cam", (4, 4), Intrinsics(2, 2, 2, 2), outputs={"rgb": None})])
    with pytest.raises(ValueError, match="available here: numpy/cpu"):
        make_world(scene, physics="reference", render="reference-camera",
                   render_options={"reference-camera": {"device": "gpu:opengl"}}).freeze_scene()
    world = make_world(scene, physics="reference", render="reference-camera",
                       render_options={"reference-camera": {"device": "cpu"}})
    try:
        initialize(world)
        pipeline = world.render_pipeline
        assert pipeline.renderers["reference-camera"].graphics_paths == {"points": ("numpy", "cpu")}
        data = pipeline.output_metadata("cam", "rgb")
        assert (data["render_api"], data["render_device"], data["render_gpu"]) == ("numpy", "cpu", None)
    finally:
        world.close()


@pytest.mark.parametrize("name", ["egl", "linux"])  # PyOpenGL 3 and 4
def test_configure_gl_loader_checks_live_platform_then_sets_declared_environment(monkeypatch, name):
    import os
    import sys
    from types import SimpleNamespace

    from unienv_sim.world.gl import configure_gl_loader
    from unienv_sim.world.graphics import GraphicsUnavailable

    monkeypatch.delenv("PYOPENGL_PLATFORM", raising=False)
    monkeypatch.delenv("ADAPTER_GL", raising=False)
    monkeypatch.setitem(sys.modules, "OpenGL.platform", SimpleNamespace(
        PLATFORM=type("Platform", (), {"__module__": f"OpenGL.platform.{name}"})()))
    calls = []
    with pytest.raises(GraphicsUnavailable, match=f"already uses {name}"):
        configure_gl_loader("test", "opengl-osmesa", check_loaded=calls.append)
    assert calls == [] and "PYOPENGL_PLATFORM" not in os.environ
    configure_gl_loader("test", "opengl-egl", check_loaded=calls.append,
                        environment=lambda platform: {"ADAPTER_GL": platform})
    assert calls == ["egl"]
    assert os.environ["PYOPENGL_PLATFORM"] == os.environ["ADAPTER_GL"] == "egl"
