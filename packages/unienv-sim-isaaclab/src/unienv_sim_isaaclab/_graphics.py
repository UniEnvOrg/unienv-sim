"""Isaac camera-route options, validated before constructing a simulator."""
from unienv_sim.errors import UnsupportedError
from unienv_sim.plugins.torch_cuda import cuda_unavailable
from unienv_sim.world.graphics import configure_graphics

from ._lighting import DOME_STRATEGY, dome_strategy
from ._parity import RENDER_RULES


def check_split_cloth_shading(backend, options):
    if options.get("deformable_shading") == "flat":
        message = (f"{backend}.ovrtx: split cloth requires smooth vertex normals; "
                   "omit deformable_shading or select 'smooth'")
        item = RENDER_RULES.decide("output.isaac.deformable_ovrtx_flat", "deformable.surface",
                                   consumer=f"{backend}.ovrtx", role="render", detail=message)
        raise UnsupportedError(message, items=(item,))


def setup(backend, variants, options):
    shading = options.get("deformable_shading", "flat")
    if shading not in ("flat", "smooth"):
        raise ValueError(f"{backend}: deformable_shading must be smooth or flat")
    if shading == "smooth" and "warp" in variants:
        message = ("isaaclab-newton.warp: smooth deformable shading is unavailable; "
                   "use deformable_shading='flat' or select OVRTX or Kit RTX for smooth cloth and volume")
        item = RENDER_RULES.decide("output.isaac.deformable_warp_smooth", "deformable.surface",
                                   consumer="isaaclab-newton.warp", role="render", detail=message)
        raise UnsupportedError(message, items=(item,))
    def available(variant, *_):
        if variant == "ovrtx":
            from ._ovrtx import check_available

            return check_available(backend)
        return cuda_unavailable()

    extra = ("deformable_shading",)
    if "rtx" in variants:
        dome_strategy(options)
        extra += (DOME_STRATEGY,)
    return configure_graphics(backend, variants, options, available=available, extra_options=extra)
