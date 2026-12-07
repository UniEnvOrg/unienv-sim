"""Opt-in, host-local compositing contributions for the RGB pass only."""
from math import isfinite


def check_stops(value, *, label="exposure_ev"):
    if type(value) not in (int, float) or not isfinite(value):
        raise ValueError(f"{label} must be a finite number")
    return value


def compositor(context, element):
    data = element.data
    if set(data) != {"output", "exposure_ev"} or data["output"] != "rgb":
        raise ValueError("compositor requires the explicit fields output='rgb' and exposure_ev")
    stops = check_stops(data["exposure_ev"], label="compositor exposure_ev")
    return context.world.add_rgb_compositor(context.variant, element.name, stops)
