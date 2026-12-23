"""OVRTX light combination rules; no simulator import or device access."""
from functools import lru_cache
from importlib.metadata import PackageNotFoundError, version

from unienv_sim.scene.spec import DistantLight
from unienv_sim.world.lighting import varying_light_fields

from ._parity import RENDER_RULES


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
