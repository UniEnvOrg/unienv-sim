"""Genesis headless drawing path setup, before Genesis imports PyOpenGL."""
from importlib.util import find_spec
import os

from unienv_sim.world._gl_loader import gl_unavailable, set_gl_loader
from unienv_sim.world.graphics import configure_graphics, cuda_unavailable


_PROBE = """
import logging, os, sys
import genesis as gs
from OpenGL import GL

# Probe the same context as the rasterizer without initializing physics.
if gs.logger is None:
    gs.logger = logging.getLogger('genesis.graphics')
if os.environ['PYOPENGL_PLATFORM'] == 'egl':
    from genesis.ext.pyrender.platforms.egl import EGLPlatform
    context = EGLPlatform(int(sys.argv[1]) if sys.argv[1] else None)
else:
    from genesis.ext.pyrender.platforms.osmesa import OSMesaPlatform
    context = OSMesaPlatform()
context.init_context()
try:
    context.make_current()
    print(GL.glGetString(GL.GL_RENDERER).decode())
finally:
    context.delete_context()
"""


def setup(backend, variants, options):
    def available(variant, api, device):
        if device == "nvidia:cuda":
            module, extra = {"batch": ("gs_madrona", "batch"), "nyx": ("gs_nyx_plugin", "nyx")}[variant]
            if find_spec(module) is None:
                return f"{module} is not installed (requires unienv-sim-genesis[{extra}])"
            return cuda_unavailable()
        # Genesis's EGL device index is independent of CUDA_VISIBLE_DEVICES.
        return gl_unavailable(api, _PROBE, egl_device=os.environ.get("EGL_DEVICE_ID"))

    if "nyx_spp" in options and (type(options["nyx_spp"]) is not int or options["nyx_spp"] <= 0):
        raise ValueError("Genesis nyx_spp must be a positive integer")
    if "nyx_denoise" in options and type(options["nyx_denoise"]) is not bool:
        raise ValueError("Genesis nyx_denoise must be boolean")
    result = configure_graphics(backend, variants, options, available=available,
                                extra_options=("nyx_spp", "nyx_denoise"))
    if "raster" in result:
        set_gl_loader(backend, result["raster"][0])
    return result
