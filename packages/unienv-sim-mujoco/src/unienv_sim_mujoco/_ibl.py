"""Encode normalized image-light resources for Filament's native cubemap."""
from functools import lru_cache
from io import BytesIO
from typing import NamedTuple

import numpy as np
from PIL import Image
from unienv_sim.scene.spec import SpotLight
from unienv_sim.world.light_texture import cube_directions, linear_texture, linear_to_srgb
from unienv_sim.world.lighting import direction

from .lighting import cube_rgb
from .model import mj


def cosine_panel(light):
    return isinstance(light, SpotLight) and light.cone_angle == 90. and light.cone_softness == 1.


def _sphere(n=128):
    # Equal solid-angle samples in the local light frame, emitting hemisphere first.
    k = np.arange(n)
    a = k * np.pi * (3. - np.sqrt(5.))
    z = (2*k + 1.)/n - 1.
    r = np.sqrt(1. - z*z)
    return np.column_stack((r*np.cos(a), r*np.sin(a), z))


_RAYS = _sphere()
# Neutral mean diffuse albedo for the enclosure, not a material override.
_REFLECTANCE = .18


def _enclosure(model, data, groups, pose):
    """Estimate the area lit by a cosine panel and the fraction of open sky."""
    rot = np.empty(9)
    mj.mju_quat2Mat(rot, np.asarray(pose.quat))
    rays = _RAYS @ rot.reshape(3, 3).T
    n = len(rays)
    distances, ids, normals = np.empty(n), np.empty(n, np.int32), np.empty_like(rays)
    mj.mj_multiRay(model, data, np.asarray(pose.position), rays.ravel(), groups, True, -1,
                   ids, distances, normals.ravel(), n, mj.mjMAXVAL)
    hit = distances > 0.
    # Avoid adding a global fill in an open studio or over an isolated ground plane.
    if hit.mean() < .75:
        return None
    # dA = r² dΩ / cos(theta). Limit grazing samples' leverage on the mean.
    hit[n//2:] = False
    cosine = np.abs((normals[hit] * rays[hit]).sum(axis=1))
    area = 2*np.pi * np.mean(distances[hit]**2 / np.maximum(cosine, .1))
    # Moving props perturb the estimate slightly. Reuse prefiltered images
    # within 1/16 EV rather than upload a new cubemap for every camera draw.
    return np.exp2(np.rint(np.log2(area) * 16) / 16), np.mean(distances < 0.)


class _ImageKey(NamedTuple):
    texture: str | None
    layout: str
    rotation: float
    color: tuple
    bounce: tuple = ()


def image_light(model, data, groups, lights, dome):
    """Return an exposure-independent image cache key and its scale in nits."""
    bounce, openings = [], []
    for light in lights:
        if not cosine_panel(light):
            continue
        enclosure = _enclosure(model, data, groups, light.pose)
        if enclosure is None:
            continue
        area, opening = enclosure
        # Turning a panel off must not let the full exterior sky back in.
        openings.append(opening)
        if not light.power:
            continue
        # Mean irradiance (lm/m²) -> diffuse radiance (cd/m²). Approximate
        # subsequent reflections by a geometric series, losing light at openings.
        rho = _REFLECTANCE * (1. - opening)
        radiance = np.asarray(light.color) * (rho / (1. - rho) * light.power / (np.pi * area))
        bounce.append((tuple(direction(light.pose)), tuple(radiance)))
    if dome is None:
        if not bounce:
            return None, 0.
        return _ImageKey(None, "latlong", 0., (0., 0., 0.), tuple(bounce)), 1.
    if not openings:
        return _ImageKey(dome.texture, dome.layout, dome.rotation, dome.color), dome.intensity
    # Unlike the visible sky, the IBL only enters through openings. Respect
    # an explicit request for unoccluded dome lighting.
    sky = 1. if dome.cast_shadows is False else np.mean(openings)
    if not sky and not bounce:
        return None, 0.
    color = tuple(np.asarray(dome.color) * (sky * dome.intensity))
    return _ImageKey(dome.texture, dome.layout, dome.rotation, color, tuple(bounce)), 1.


def _spread_peaks(rgb):
    # A sun texel can be >100,000x the ambient sky. Normalizing by that
    # peak for the native sRGB8 input rounds the entire sky down to black.
    # Keep the mean at least ~4 sRGB bits above black. Pool only the excess
    # in progressively larger blocks, preserving each face's RGB sum.
    limit = 32 * rgb.mean()
    if rgb.max() <= limit:
        return rgb
    size = rgb.shape[1]
    result = np.minimum(rgb, limit)
    for i in np.flatnonzero(np.max(rgb, axis=(1, 2, 3)) > limit):
        excess = rgb[i] - result[i]
        step = 2
        while True:
            starts = np.arange(0, size, step)
            widths = np.diff(np.append(starts, size))
            pooled = np.add.reduceat(np.add.reduceat(excess, starts, axis=0), starts, axis=1)
            pooled /= (widths[:, None] * widths[None, :])[..., None]
            if pooled.max() <= limit or step >= size:
                result[i] += pooled.repeat(widths, axis=0).repeat(widths, axis=1)
                break
            step *= 2
    return result


@lru_cache(maxsize=16)
def dome_pixels(key):
    if key is None:
        return np.zeros((6, 16, 16, 3), dtype=np.uint8), 0.
    path, layout, rotation, color, bounce = key
    size = 16 if path is None else int(np.clip(linear_texture(path, layout).shape[0]//2, 16, 512))
    rgb = np.broadcast_to(color, (6, size, size, 3)) if path is None else (
        cube_rgb(path, layout, rotation, size, classic_axes=True) * color)
    if bounce:
        a = (np.arange(size) + .5) * (2 / size) - 1
        dirs = cube_directions(*np.meshgrid(a, a)).transpose(0, 2, 3, 1)
        dirs = dirs[..., (0, 2, 1)] * (1, -1, 1)
        dirs /= np.linalg.norm(dirs, axis=-1, keepdims=True)
        # Light returns from the illuminated hemisphere. The mean of
        # 2 cos(theta) over that hemisphere is one.
        for axis, radiance in bounce:
            rgb = rgb + 2 * np.maximum(dirs @ axis, 0.)[..., None] * radiance
    rgb = _spread_peaks(rgb)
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
