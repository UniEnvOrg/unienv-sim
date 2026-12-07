"""Genesis headless drawing path setup, before Genesis imports PyOpenGL."""
import os

from unienv_sim.world._gl_loader import gl_unavailable, set_gl_loader
from unienv_sim.world.graphics import configure_graphics, cuda_unavailable


def setup(backend, variants, options):
    def available(variant, api, device):
        if device == "nvidia:cuda":
            return cuda_unavailable()
        # Genesis's EGL device index is independent of CUDA_VISIBLE_DEVICES.
        return gl_unavailable(api, egl_device=os.environ.get("EGL_DEVICE_ID"))

    result = configure_graphics(backend, variants, options, available=available)
    if "raster" in result:
        set_gl_loader(backend, result["raster"][0])
    return result
