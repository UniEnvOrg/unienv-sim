"""Resolve drawing hardware in the Blender host, not the task interpreter."""
import os
from collections.abc import Mapping

from unienv_sim.world.graphics import GraphicsUnavailable, configure_graphics

CYCLES_DEVICES = {"cpu": "CPU", "nvidia:cuda": "CUDA", "nvidia:optix": "OPTIX", "amd:hip": "HIP",
                  "intel:oneapi": "ONEAPI", "apple:metal": "METAL"}


def cycles_devices(bpy, family):
    kind = CYCLES_DEVICES[family]
    prefs = bpy.context.preferences.addons["cycles"].preferences
    prefs.compute_device_type = kind
    prefs.refresh_devices()
    return prefs, [device for device in prefs.devices if device.type == kind]


def setup(backend, variants, options):
    try:
        import bpy
    except (ImportError, OSError) as exc:
        raise GraphicsUnavailable("blender: no graphics paths in this interpreter; use a Python 3.13 render_host with bpy") from exc
    options = dict(options)
    selected = options.get("device")
    if "cycles" in variants and (selected is None or isinstance(selected, Mapping) and "cycles" not in selected):
        legacy = os.getenv("UNIENV_BLENDER_CYCLES_DEVICE", "AUTO").upper()
        if legacy != "AUTO":
            families = {kind: family for family, kind in CYCLES_DEVICES.items()}
            if legacy not in families:
                raise ValueError(f"Unknown UNIENV_BLENDER_CYCLES_DEVICE={legacy!r}; use {sorted(families)} or AUTO")
            options["device"] = {**(selected or {}), "cycles": families[legacy]}

    def available(variant, api, family):
        if variant == "cycles":
            if family == "cpu":
                return None
            try:
                _, devices = cycles_devices(bpy, family)
                return None if devices else f"Cycles found no {family} devices"
            except (TypeError, ValueError, RuntimeError) as exc:
                return f"Cycles {family}: {exc}"
        actual = bpy.context.preferences.system.gpu_backend.lower()
        if family != f"gpu:{actual}":
            return f"Blender's process graphics backend is {actual}; select it when starting the host"
        return None

    return configure_graphics(backend, variants, options, available=available, extra_options=('overview', 'deformable_shading'))
