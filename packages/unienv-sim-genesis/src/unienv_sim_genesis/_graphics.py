"""Genesis headless drawing path setup, before Genesis imports PyOpenGL."""
from collections.abc import Mapping
from importlib.util import find_spec
import os

from unienv_sim.plugins.torch_cuda import cuda_unavailable
from unienv_sim.world.gl import gl_unavailable, configure_gl_loader
from unienv_sim.world.graphics import configure_graphics

from ._upstream import RASTER_GL_PROBE, _require_nyx_layout, require_madrona_layout


def nyx_vendor(value):
    if value is None:
        return None
    if not isinstance(value, str) or value.lower() not in {"amd", "nvidia"}:
        raise ValueError("Genesis Nyx gpu_vendor must be 'amd', 'nvidia', or None (upstream default)")
    return value.lower()


def deformable_shading(options):
    mode = options.get("deformable_shading", "smooth")
    if mode not in ("smooth", "flat"):
        raise ValueError("genesis: deformable_shading must be smooth or flat")
    return mode


def _rocm():
    try:
        import torch
    except ImportError:
        return False
    return bool(torch.version.hip and torch.cuda.is_available())


def setup(backend, variants, options):
    deformable_shading(options)
    # Backend-wide options are shared by split instances (e.g. separate raster).
    vendor = nyx_vendor(options.get("gpu_vendor")) if "nyx" in variants else None
    family = {"amd": "amd:hip", "nvidia": "nvidia:cuda"}.get(vendor)

    # Normalize the former API spelling. On a ROCm build, the interop path
    # must be HIP, but that is not a GPU vendor request. The SDK still picks
    # the GPU with most VRAM unless the user explicitly supplies gpu_vendor.
    options = dict(options)
    graphics = options.get("graphics")
    if isinstance(graphics, Mapping) and graphics.get("nyx") == "nyx":
        options["graphics"] = {**graphics, "nyx": "vulkan"}
    elif graphics == "nyx" and "nyx" in variants:
        options["graphics"] = "vulkan"
    device = options.get("device")
    rocm = "nyx" in variants and _rocm()
    if rocm and (device is None or isinstance(device, Mapping) and device.get("nyx") is None):
        # Allow the one upstream-documented interop path available to this
        # torch build. Do not pin an ordinal or synthesize a vendor option.
        options["device"] = {**(device or {}), "nyx": "amd:hip"}

    def available(variant, api, device):
        if variant in {"batch", "nyx"}:
            module, extra = {"batch": ("gs_madrona", "batch"), "nyx": ("gs_nyx_plugin", "nyx")}[variant]
            if find_spec(module) is None:
                return f"{module} is not installed (requires unienv-sim-genesis[{extra}])"
            if variant == "nyx":
                _require_nyx_layout()
            else:
                require_madrona_layout()
            if variant == "nyx" and family is not None and device != family:
                return f"does not match Nyx gpu_vendor={vendor!r}"
            if device == "amd:hip":
                return None if rocm else "Nyx AMD needs a visible AMD GPU and a ROCm PyTorch build"
            return cuda_unavailable()
        # Genesis's EGL device index is independent of CUDA_VISIBLE_DEVICES.
        # This child imports all of Genesis (including torch) before trying GL.
        # Cold starts on shared hosts can exceed the lightweight GL probe budget.
        return gl_unavailable(api, RASTER_GL_PROBE, timeout=60, egl_device=os.environ.get("EGL_DEVICE_ID"),
                              environment=(("MUJOCO_GL", api.removeprefix("opengl-")),))

    if "nyx_spp" in options and (type(options["nyx_spp"]) is not int or options["nyx_spp"] <= 0):
        raise ValueError("Genesis nyx_spp must be a positive integer")
    if "nyx_denoise" in options and type(options["nyx_denoise"]) is not bool:
        raise ValueError("Genesis nyx_denoise must be boolean")
    result = configure_graphics(backend, variants, options, available=available,
                                extra_options=("nyx_spp", "nyx_denoise", "gpu_vendor", "deformable_shading"))
    if "raster" in result:
        configure_gl_loader(backend, result["raster"][0], environment=lambda platform: {"MUJOCO_GL": platform})
    return result
