"""MuJoCo drawing path declarations and lazy local selection."""
import os

from unienv_sim.plugins import Graphics

GL_PATHS = (Graphics("opengl-egl", ("gpu:opengl",), ("gpu:opengl",)),
            Graphics("opengl-osmesa", ("cpu",), ("cpu",)))
FILAMENT_PATHS = (Graphics("vulkan", ("gpu:vulkan", "cpu"), ("gpu:vulkan", "cpu")),)


def setup(backend, variants, options):
    from unienv_sim.world._gl_loader import gl_unavailable, set_gl_loader
    from unienv_sim.world.graphics import configure_graphics

    from ._gpu import lavapipe, vulkan_unavailable, validate_gpu

    validate_gpu(options.get("render_gpu"))
    # PyOpenGL and MuJoCo bind one loader per process. Honor an explicit
    # headless software selection even when a hardware EGL device also exists.
    if ("gl" in variants and "graphics" not in options and "device" not in options
            and os.environ.get("MUJOCO_GL", "").lower() == "osmesa"):
        options = {**options, "graphics": {"gl": "opengl-osmesa"}}

    def available(variant, api, device):
        if device == "cpu" and type(options.get("render_gpu")) is int:
            return "render_gpu cannot be combined with software rendering"
        if variant == "gl":
            platform = api.removeprefix("opengl-")
            probe = f"""
import os, sys
if sys.argv[1]:
    os.environ['MUJOCO_EGL_DEVICE_ID'] = sys.argv[1]
from mujoco.{platform} import GLContext
from OpenGL import GL
context = GLContext(16, 16)
try:
    context.make_current()
    print(GL.glGetString(GL.GL_RENDERER).decode())
finally:
    context.free()
"""
            return gl_unavailable(api, probe, egl_device=os.environ.get("MUJOCO_EGL_DEVICE_ID"))
        if device == "cpu" and not lavapipe():
            return "Mesa lavapipe ICD is not installed"
        return vulkan_unavailable(device, options.get("render_gpu"))

    paths = configure_graphics(backend, variants, options, available=available, extra_options=("render_gpu",))
    if "gl" in paths:
        set_gl_loader(backend, paths["gl"][0])
    return paths
