"""Lower static repeat-wrapped USD texture samples to portable images."""
from __future__ import annotations

from dataclasses import replace

import numpy as np

IDENTITY = (1., 0., 0., 0., 1., 0.)
MAX_EDGE = 4096


def common_uv_chart(texcoords, transforms):
    """Choose one positive chart and express every sampler relative to it.

    Sampling-only rotations and reflections must not rotate the mesh tangent
    basis. Share a repeating chart where possible; otherwise use a bounded
    rectangular chart enclosing the actually used coordinates.
    """
    matrices = np.asarray(transforms).reshape(-1, 2, 3)
    linear, offsets = matrices[:, :, :2], matrices[:, :, 2]
    common = matrices[0]
    if np.all(matrices == common) and np.all(common[[0, 1], [1, 0]] == 0) and np.all(common.diagonal() > 0):
        scale, shift = common.diagonal(), common[:, 2]
    else:
        positive = np.abs(linear)
        # A unit output tile is exact if each source changes by a whole
        # number of repeats on both axes; zero off-diagonals are common.
        scale = np.where(positive > 1e-14, positive, np.inf).min(axis=(0, 1))
        shift = np.zeros(2)
        periods = linear / scale
        if not np.allclose(periods, np.rint(periods), rtol=0., atol=1e-12):
            uv = np.asarray(texcoords).reshape(-1, 2)
            lo, hi = uv.min(axis=0), uv.max(axis=0)
            span = np.maximum(hi - lo, 1e-6)
            pad = span / 100 + 1e-8
            scale = 1 / (span + 2*pad)
            shift = -(lo - pad) * scale
    relative = linear / scale
    translation = offsets - relative @ shift
    adjusted = np.concatenate((relative, translation[..., None]), axis=2).reshape(-1, 6)
    coords = np.asarray(texcoords, dtype=np.float64) * scale + shift
    return coords, [tuple(a) for a in adjusted.tolist()]


def _linear(values):
    return np.where(values <= .04045, values / 12.92, ((values + .055) / 1.055) ** 2.4)


def _srgb(values):
    return np.where(values <= .0031308, 12.92*values, 1.055*np.maximum(values, 0.)**(1/2.4) - .055)


def _encode(samples, spec, field):
    indices = (0, 1, 2) if spec.channel == 'rgb' else ('rgba'.index(spec.channel),)
    samples = samples * np.array(spec.scale)[list(indices)] + np.array(spec.bias)[list(indices)]
    if field == 'normal_texture':
        # A constant zero tangent vector has no direction. Use the neutral
        # tangent-space normal (the unperturbed surface) in that case.
        low, high = np.asarray(spec.bias[:3]), np.asarray(spec.bias[:3]) + spec.scale[:3]
        extent = max(1., np.abs(low).max(), np.abs(high).max(), np.abs(samples).max())
        samples = samples / extent
        if spec.fallback is not None and not np.any(samples):
            samples = np.array((0., 0., 1.))
        samples = .5 * (samples + 1.)
    elif field in ('base_color_texture', 'emissive_texture'):
        samples = _srgb(samples)
    return (255*np.clip(samples, 0., 1.)+.5).astype(np.uint8)


def _image(texture, spec, size):
    from PIL import Image

    field = spec.field
    indices = (0, 1, 2) if spec.channel == 'rgb' else ('rgba'.index(spec.channel),)
    if spec.fallback is not None:
        result = _encode(np.asarray(spec.fallback)[list(indices)], spec, field)
        return Image.new('RGB' if len(indices) == 3 else 'L', size,
                         tuple(map(int, result)) if len(indices) == 3 else int(result[0]))
    w, h = size
    pixels = np.asarray(texture.convert('RGBA'))[..., list(indices)]
    ih, iw = pixels.shape[:2]
    # Preserve the existing standard normal encoding, or an unchanged color
    # or scalar channel. This also avoids quantizing unaffected maps twice.
    if spec.uv == IDENTITY and (w, h) == (iw, ih):
        if (field == 'normal_texture' and spec.scale[:3] == (2.,)*3 and spec.bias[:3] == (-1.,)*3
                and not spec.srgb or field != 'normal_texture'
                and all(spec.scale[i] == 1 and spec.bias[i] == 0 for i in indices)
                and (spec.srgb == (field in ('base_color_texture', 'emissive_texture')) or indices == (3,))):
            return Image.fromarray(pixels if len(indices) == 3 else pixels[..., 0])
    result = np.empty((h, w, len(indices)), dtype=np.uint8)
    x = (np.arange(w) + .5) / w
    a, b, c, d, e, f = spec.uv
    # Filter across repeat seams, in linear space for sRGB components.
    for first in range(0, h, 64):
        stop = min(first+64, h)
        y = 1 - (np.arange(first, stop)[:, None] + .5) / h
        sx = (a*x+b*y+c)*iw - .5
        sy = (1 - (d*x+e*y+f))*ih - .5
        i, j = np.floor(sx).astype(np.int64), np.floor(sy).astype(np.int64)
        fx, fy = (sx-i)[..., None], (sy-j)[..., None]

        def sample(xx, yy):
            values = pixels[yy % ih, xx % iw] / 255.
            return _linear(values) if spec.srgb and indices != (3,) else values

        upper = (1-fx)*sample(i, j) + fx*sample(i+1, j)
        lower = (1-fx)*sample(i, j+1) + fx*sample(i+1, j+1)
        result[first:stop] = _encode((1-fy)*upper+fy*lower, spec, field)
    return Image.fromarray(result if len(indices) == 3 else result[..., 0])


def baked_samples(out, geom, load):
    """Return portable RGB/color or single-channel images keyed by IR field."""
    pbr = geom.material
    if pbr is None or not pbr.texture_samples:
        return None
    return sample_images(pbr, geom.name, lambda ref: load(out, ref), lambda _: out.loss(
        "texture_resolution", geom.name, "limited the UV bake to 4096 texels per axis", "approximated"))


def sample_images(pbr, name, load, limited):
    """Bake the descriptors to portable images and report groups limited in resolution."""
    by_field = {s.field: s for s in pbr.texture_samples}
    # Match the resolution of maps which will share an output image. Separate
    # glTF/PBR maps do not need to share dimensions.
    groups = (("base_color_texture", "opacity_texture"),
              ("occlusion_texture", "roughness_texture", "metallic_texture"),
              ("normal_texture",), ("emissive_texture",))
    images = {}
    for group in groups:
        maps = []
        desired = np.ones(2)
        for key in group:
            if key not in by_field:
                continue
            s = by_field[key]
            ref = getattr(pbr, key)
            texture = None
            if s.fallback is None:
                if ref is None or (texture := load(ref)) is None:
                    raise ValueError(f"Unavailable image for {key} on {name}")
                rate = np.abs(np.asarray(s.uv).reshape(2, 3)[:, :2]).T @ texture.size
                desired = np.maximum(desired, rate)
            maps.append((key, s, texture))
        if max(desired) > MAX_EDGE:
            limited(tuple(key for key, _, _ in maps))
        size = tuple(map(int, np.clip(np.ceil(desired), 1, MAX_EDGE)))
        for key, s, texture in maps:
            images[key] = _image(texture, s, size)
            if (pbr.transmission > 0. and key == 'base_color_texture' and texture is not None
                    and 'A' in texture.getbands()):
                # Glass keeps texture coverage even when a UV transform or
                # ORM swizzle requires lowering all the shader's samples.
                alpha = replace(s, field='opacity_texture', channel='a', srgb=False)
                images[key].putalpha(_image(texture, alpha, size))
    return images
