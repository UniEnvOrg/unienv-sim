"""Installed Blender node providers, called on the native scene's main thread."""
from math import isfinite


class StudioExposure:
    def __init__(self, renderer, name, *, variant, exposure_ev):
        if type(exposure_ev) not in (float, int) or not isfinite(exposure_ev):
            raise ValueError("exposure_ev must be a finite number")
        if variant not in renderer._lighting_plans:
            raise ValueError(f"Studio exposure needs a routed Blender variant, got {variant!r}")
        self.renderer, self.name, self.variant, self.stops = renderer, name, variant, exposure_ev

    def after_build(self):
        scene = self.renderer.native
        if not isinstance(scene, self.renderer._bpy.types.Scene) or scene.camera is None:
            raise RuntimeError("StudioExposure needs the built bpy scene")
        self.group = self.renderer.add_rgb_compositor(self.variant, self.name, self.stops)
