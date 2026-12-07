"""Encode normalized image-light resources for Filament's native cubemap."""
from functools import lru_cache
from io import BytesIO

import numpy as np
from PIL import Image

from unienv_sim.world.light_texture import linear_texture, linear_to_srgb

from ._lighting import cube_rgb
from ._model import mj


@lru_cache(maxsize=16)
def dome_pixels(key):
    if key is None:
        return np.zeros((6, 16, 16, 3), dtype=np.uint8), 0.
    path, layout, rotation, color = key
    size = 16 if path is None else int(np.clip(linear_texture(path, layout).shape[0]//2, 16, 512))
    rgb = np.broadcast_to(color, (6, size, size, 3)) if path is None else (
        cube_rgb(path, layout, rotation, size, classic_axes=True) * color)
    scale = max(float(rgb.max()), 1e-12)
    return np.rint(np.clip(linear_to_srgb(rgb / scale), 0., 1.) * 255.).astype(np.uint8), scale


def image_model(key):
    """Use ModelResources' cubemap orientation and prefiltered image-light path."""
    rgb, scale = dome_pixels(key)
    output = BytesIO()
    Image.fromarray(np.concatenate(rgb, axis=1)).save(output, format="PNG")
    spec = mj.MjSpec()
    spec.assets = {"dome.png": output.getvalue()}
    spec.add_texture(name="dome", type=mj.mjtTexture.mjTEXTURE_CUBE, colorspace=mj.mjtColorSpace.mjCOLORSPACE_SRGB,
                     file="dome.png", gridsize=(1, 6), gridlayout="RLUDFB......")
    spec.worldbody.add_light(name="dome", type=mj.mjtLightType.mjLIGHT_IMAGE, texture="dome", intensity=1.)
    return spec.compile(), scale
