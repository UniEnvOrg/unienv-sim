"""Opt-in, host-local compositing contributions for the RGB pass only."""
from math import isfinite


def compositor(context, element):
    data = element.data
    if set(data) != {"output", "exposure_ev"} or data["output"] != "rgb":
        raise ValueError("compositor requires the explicit fields output='rgb' and exposure_ev")
    stops = data["exposure_ev"]
    if type(stops) not in (int, float) or not isfinite(stops):
        raise ValueError("compositor exposure_ev must be a finite number")
    return context.world.add_rgb_compositor(context.variant, element.name, stops)
