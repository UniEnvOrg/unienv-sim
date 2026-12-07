"""MuJoCo Filament image light resources. Native image maps are RGB8 cubemaps."""
from io import BytesIO

import numpy as np
from PIL import Image

from unienv_sim.world.light_texture import linear_texture, linear_to_srgb

from .lighting import cube_rgb
from .model import mj


def add_environments(spec, rigs):
    """One compiled cubemap per distinct HDR map, rotation and tint in the batch."""
    textures, rows = {}, []
    assets = dict(spec.assets)
    for rig in rigs:
        dome = rig.dome
        dark = dome is None or not dome.intensity
        key = (None, "latlong", 0., (0., 0., 0.)) if dark else (dome.texture, dome.layout, dome.rotation, dome.color)
        if key not in textures:
            path, layout, rotation, color = key
            size = 16 if path is None else int(np.clip(linear_texture(path, layout).shape[0]//2, 16, 512))
            rgb = np.broadcast_to(color, (6, size, size, 3)) if path is None else (
                cube_rgb(path, layout, rotation, size, classic_axes=False) * color)
            scale = max(float(rgb.max()), 1e-12)
            image = np.rint(np.clip(linear_to_srgb(rgb / scale), 0., 1.) * 255.).astype(np.uint8)
            buffer = BytesIO()
            Image.fromarray(np.concatenate(image, axis=1)).save(buffer, format="PNG")
            name = f"__unienv_ibl_{len(textures)}"
            asset = name + ".png"
            assets[asset] = buffer.getvalue()
            spec.add_texture(name=name, type=mj.mjtTexture.mjTEXTURE_CUBE, colorspace=mj.mjtColorSpace.mjCOLORSPACE_SRGB,
                             file=asset, gridsize=(1, 6), gridlayout="RLUDFB......")
            spec.worldbody.add_light(name=name, type=mj.mjtLightType.mjLIGHT_IMAGE, texture=name, intensity=1.)
            textures[key] = name, scale
        name, scale = textures[key]
        rows.append((name, 0. if dark else dome.intensity * scale))
    spec.assets = assets
    return tuple(name for name, _ in textures.values()), rows
