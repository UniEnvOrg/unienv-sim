"""Convert an RGB latitude-longitude environment to MuJoCo's cube texture."""

from io import BytesIO
from pathlib import Path

import numpy as np

from .model import mj


# OpenGL cubemap face coordinates (+X, -X, +Y, -Y, +Z, -Z).
# MuJoCo is Z-up; the lat-long source samples yaw about +Z, north at the top.
def _directions(size):
    a = (np.arange(size, dtype=np.float64) + .5) * 2 / size - 1
    u, v = np.meshgrid(a, a)
    e = np.ones_like(u)
    return np.asarray(((e, -v, -u), (-e, -v, u), (u, e, v), (u, -e, -v), (u, -v, e), (-u, -v, -e)))


def _cube(path, rotation):
    from PIL import Image

    path = Path(path)
    if path.suffix.lower() not in {".png", ".jpg", ".jpeg", ".webp"}:
        raise ValueError(f"mujoco.filament: expected an LDR equirectangular PNG/JPEG/WebP, got {path}")
    with Image.open(path) as image:
        if image.width != 2 * image.height:
            raise ValueError(f"mujoco.filament: environment map must have a 2:1 lat-long aspect ratio: {path}")
        rgb = np.asarray(image.convert("RGB"))
    h, w = rgb.shape[:2]
    size = max(16, min(256, h // 2))
    x, y, z = _directions(size).transpose(1, 0, 2, 3)
    azimuth = np.arctan2(y, x) - rotation
    inclination = np.arccos(z / np.sqrt(x*x + y*y + z*z))
    sx = (azimuth / (2*np.pi) + .5) * w - .5
    sy = (inclination / np.pi) * h - .5
    y0_raw = np.floor(sy).astype(np.intp)
    x0_raw = np.floor(sx).astype(np.intp)
    wy, wx = (sy - y0_raw)[..., None], (sx - x0_raw)[..., None]
    x0, x1 = x0_raw % w, (x0_raw + 1) % w
    y0, y1 = np.clip(y0_raw, 0, h-1), np.clip(y0_raw+1, 0, h-1)
    # Bilinear filtering in linear light, then encode for the sRGB texture.
    s = np.arange(256, dtype=np.float64) / 255
    linear = np.where(s <= .04045, s/12.92, ((s+.055)/1.055)**2.4)
    sample = ((1-wy) * ((1-wx)*linear[rgb[y0, x0]] + wx*linear[rgb[y0, x1]]) +
              wy * ((1-wx)*linear[rgb[y1, x0]] + wx*linear[rgb[y1, x1]]))
    encoded = np.where(sample <= .0031308, sample*12.92, 1.055*sample**(1/2.4)-.055)
    faces = np.rint(np.clip(encoded, 0, 1)*255).astype(np.uint8)
    buffer = BytesIO()
    Image.fromarray(np.concatenate(list(faces), axis=1)).save(buffer, format="PNG")
    return buffer.getvalue()


def add_environment(spec, sample):
    """Return names and packed environment-local intensity for native image lights."""
    data = sample.values["_lighting"]
    textures, names = {}, []
    by_row = []
    assets = dict(spec.assets)
    for path, rotation, intensity in zip(data["env_map"], data["env_map_rotation"], data["env_map_intensity"]):
        if not np.isfinite(rotation) or not np.isfinite(intensity) or intensity < 0:
            raise ValueError("mujoco.filament: finite env-map rotation and nonnegative intensity required")
        if path is None:
            by_row.append((None, 0.))
            continue
        key = str(Path(path).resolve()), float(rotation)
        if key not in textures:
            tex = f"__unienv_ibl_{len(textures)}"
            asset = tex + ".png"
            assets[asset] = _cube(*key)
            spec.add_texture(name=tex, type=mj.mjtTexture.mjTEXTURE_CUBE, colorspace=mj.mjtColorSpace.mjCOLORSPACE_SRGB,
                             file=asset, gridsize=(1, 6), gridlayout="RLUDFB......")
            name = tex + "_light"
            # Actual intensity is set per image. Keep a nonzero authored value
            # so the renderer constructs an indirect light for this texture.
            spec.worldbody.add_light(name=name, type=mj.mjtLightType.mjLIGHT_IMAGE, texture=tex, intensity=10000.)
            textures[key] = name
            names.append(name)
        by_row.append((textures[key], float(intensity)))
    spec.assets = assets
    return names, by_row
