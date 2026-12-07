"""Genesis headless drawing path setup, before Genesis imports PyOpenGL."""
from importlib.util import find_spec
import os

from unienv_sim.world.gl import gl_unavailable, configure_gl_loader
from unienv_sim.plugins.torch_cuda import cuda_unavailable
from unienv_sim.world.graphics import configure_graphics


from ._upstream import RASTER_GL_PROBE


def setup(backend, variants, options):
    def available(variant, api, device):
        if device == "nvidia:cuda":
            module, extra = {"batch": ("gs_madrona", "batch"), "nyx": ("gs_nyx_plugin", "nyx")}[variant]
            if find_spec(module) is None:
                return f"{module} is not installed (requires unienv-sim-genesis[{extra}])"
            return cuda_unavailable()
        # Genesis's EGL device index is independent of CUDA_VISIBLE_DEVICES.
        return gl_unavailable(api, RASTER_GL_PROBE, egl_device=os.environ.get("EGL_DEVICE_ID"),
                                  environment=(("MUJOCO_GL", api.removeprefix("opengl-")),))

    if "nyx_spp" in options and (type(options["nyx_spp"]) is not int or options["nyx_spp"] <= 0):
        raise ValueError("Genesis nyx_spp must be a positive integer")
    if "nyx_denoise" in options and type(options["nyx_denoise"]) is not bool:
        raise ValueError("Genesis nyx_denoise must be boolean")
    result = configure_graphics(backend, variants, options, available=available,
                                extra_options=("nyx_spp", "nyx_denoise"))
    if "raster" in result:
        configure_gl_loader(backend, result["raster"][0], environment=lambda platform: {"MUJOCO_GL": platform})
    return result
