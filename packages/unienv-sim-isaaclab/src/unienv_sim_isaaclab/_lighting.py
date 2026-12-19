"""Kit RTX and OVRTX light combination rules; no simulator import or device access."""
from functools import lru_cache
from importlib.metadata import PackageNotFoundError, version

from unienv_sim.scene.spec import DistantLight
from unienv_sim.world.lighting import varying_light_fields

from ._parity import RENDER_RULES

DOME_STRATEGY = "dome_light_upper_lower_strategy"
_DIFFUSE_RULE = "output.isaac.rtx_dome_diffuse"
_PARTITION_MESSAGE = (
    "Kit RTX leaks analytic light between environments when a light-sampled dome is present, even at zero intensity. "
    "Use uniform distant lights, set Lighting(dome=None), or use "
    "render_options={'isaaclab': {'dome_light_upper_lower_strategy': 3}} (drops diffuse dome lighting)."
)


def dome_strategy(options):
    mode = options.get(DOME_STRATEGY, 0)
    if type(mode) is not int or mode not in (0, 3, 4):
        raise ValueError(f"isaaclab.rtx: {DOME_STRATEGY} must be 0, 3 or 4 (an integer)")
    return mode


@lru_cache(maxsize=1)
def ovrtx_light_partitions():
    """Enable only the verified SDK line, without importing the simulator."""
    try:
        return version("ovrtx").startswith("0.7.")
    except PackageNotFoundError:
        return False


def rules(rig, *, variant, num_envs, options, edited_light=None):
    """At build use authored semantics, not whether this seed's rows happen to agree."""
    if variant == "ovrtx" and num_envs > 1 and not ovrtx_light_partitions():
        lights = ((edited_light,) if edited_light is not None else
                  (light for light in rig.lights if not isinstance(light, DistantLight) or varying_light_fields(light)))
        for light in lights:
            yield RENDER_RULES.decide("output.isaac.ovrtx_shared_lighting", f"light/{light.name}", role="render",
                                      detail="Without OVRTX 0.7 only a shared distant light rig is supported; "
                                             "use uniform distant lights or one environment. Newton can select "
                                             "renderer='warp' for per-environment distant lights.")
        return
    if variant != "rtx" or rig.dome is None:
        return
    if dome_strategy(options) == 3:
        if edited_light is None:
            yield RENDER_RULES.decide(_DIFFUSE_RULE, "dome", consumer="isaaclab.rtx", role="render",
                                      accepted=(_DIFFUSE_RULE,), detail="dome_light_upper_lower_strategy=3 disables sampled diffuse dome lighting")
        return
    if num_envs <= 1:
        return
    lights = ((edited_light,) if edited_light is not None else
              (light for light in rig.lights if not isinstance(light, DistantLight) or varying_light_fields(light)))
    for light in lights:
        yield RENDER_RULES.decide("output.isaac.rtx_light_partition_with_dome", f"light/{light.name}",
                                  consumer="isaaclab.rtx", role="render", detail=_PARTITION_MESSAGE)
