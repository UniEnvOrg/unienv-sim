"""HDR sky and prefiltered image-light resources for MuJoCo Filament."""
import struct
from functools import lru_cache
from typing import NamedTuple

import numpy as np
from PIL import Image
from unienv_sim.scene.spec import SpotLight
from unienv_sim.world.light_texture import cube_directions, linear_texture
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


def _directions(size):
    """Unit vectors and relative solid angles in Filament's Y-up cube space."""
    a = (np.arange(size) + .5) * (2 / size) - 1
    dirs = cube_directions(*np.meshgrid(a, a)).transpose(0, 2, 3, 1)
    inv = 1. / np.linalg.norm(dirs, axis=-1)
    return dirs * inv[..., None], inv**3


def _irradiance(rgb, dirs, weights):
    """Filament IndirectLight.Builder.irradiance: 3 bands, pre-scaled for evaluation."""
    x, y, z = np.moveaxis(dirs, -1, 0)
    # Approximate the clamped cosine with a positive, unit-mean kernel:
    # 3/4 (1 + N.L)^2 = 1 + 1.5 P1(N.L) + .5 P2(N.L). Simply truncating
    # the cosine SH rings and leaks light opposite a small, bright sun.
    # Expand in Filament's real SH order, including reconstruction factors.
    basis = (np.ones_like(x), 1.5*y, 1.5*z, 1.5*x, 1.5*x*y, 1.5*y*z,
             .125*(3*z*z-1), 1.5*z*x, .375*(x*x-y*y))
    weighted = rgb * (weights / weights.sum())[..., None]
    return np.array([np.einsum("ijk,ijkc->c", term, weighted) for term in basis])


def _resize(rgb, size):
    if rgb.shape[1] == size:
        return rgb
    # Pillow's float mode preserves HDR but operates on one channel at a time.
    resized = np.empty((6, size, size, 3), np.float32)
    for i, face in enumerate(rgb):
        for j, channel in enumerate(face.transpose(2, 0, 1)):
            image = Image.fromarray(channel.astype(np.float32))
            resized[i, :, :, j] = image.resize((size, size), Image.Resampling.BILINEAR)
    return resized


def _reflections(rgb):
    """Keep the mirror level intact. Integrate rougher GGX lobes over all six faces."""
    # Bound the CPU quadrature cost independently of the HDR image size.
    dirs, omega = _directions(16)
    dirs = dirs.reshape(-1, 3).astype(np.float32)
    samples = _resize(rgb, 16).reshape(-1, 3)
    cosine = np.einsum("ik,jk->ij", dirs, dirs)
    projected = np.maximum(cosine, 0.) * omega.ravel().astype(np.float32)
    # For V = N, (N.H)^2 = (1 + N.L)/2. Constant GGX factors cancel.
    nh2 = (1 + cosine) * .5
    levels = [rgb]
    for i in range(1, 5):
        roughness = i / 4
        kernel = projected / (1 + (roughness**4 - 1) * nh2)**2
        kernel /= kernel.sum(axis=1, keepdims=True)
        filtered = np.einsum("ij,jc->ic", kernel, samples).reshape(6, 16, 16, 3)
        levels.append(_resize(filtered, rgb.shape[1] >> i))
    return levels


def cube_ktx(levels, sh=None):
    """Linear RGBA16F KTX1, optionally with Filament's `sh` irradiance metadata."""
    meta = b""
    if sh is not None:
        # Ktx1Bundle.getSphericalHarmonics reads nine ASCII RGB triplets.
        value = b"sh\0" + "".join("%.9g %.9g %.9g\n" % tuple(row) for row in sh).encode("ascii")
        meta = struct.pack("<I", len(value)) + value + bytes(-len(value) % 4)
    size = levels[0].shape[1]
    header = bytes.fromhex("ab4b5458203131bb0d0a1a0a") + struct.pack(
        "<13I", 0x04030201, 0x140B, 2, 0x1908, 0x881A, 0x1908, size, size, 0, 0, 6, len(levels), len(meta))
    chunks = [header, meta]
    for rgb in levels:
        rgba = np.ones((*rgb.shape[:-1], 4), dtype="<f2")
        rgba[..., :3] = np.minimum(rgb, np.finfo(np.float16).max)
        chunks.extend([struct.pack("<I", rgba[0].nbytes), rgba.tobytes()])
    return b"".join(chunks)


@lru_cache(maxsize=8)
def image_ktx(key):
    if key is None:
        key = _ImageKey(None, "latlong", 0., (0., 0., 0.))
    path, layout, rotation, color, bounce = key
    size = 16 if path is None else int(np.clip(linear_texture(path, layout).shape[0]//2, 16, 512))
    rgb = np.broadcast_to(color, (6, size, size, 3)) if path is None else (
        cube_rgb(path, layout, rotation, size, classic_axes=True) * color)
    if path is None and not bounce:
        sh = np.zeros((9, 3))
        sh[0] = color
        return cube_ktx([rgb], sh), 1.
    dirs, weights = _directions(size)
    if bounce:
        world_dirs = dirs[..., (0, 2, 1)] * (1, -1, 1)
        # Light returns from the illuminated hemisphere. Normalize for a
        # receiver facing the lobe: integral of 1.5 cos²(theta) dΩ / pi = 1.
        for axis, radiance in bounce:
            rgb = rgb + 1.5 * np.maximum(world_dirs @ axis, 0.)[..., None] * radiance
    # Keep even very bright emitters finite in half precision. Return the
    # same factor to the light's linear intensity; no tone map or peak pooling.
    scale = max(1., float(rgb.max()) / 32768.)
    rgb = rgb / scale
    sh = _irradiance(rgb, dirs, weights)
    return cube_ktx(_reflections(rgb), sh), scale
